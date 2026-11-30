#!/usr/bin/env python3
"""Morning Brief data collector.

Runs on GitHub Actions (see .github/workflows/collect.yml). Standard library only.
Fetches Chennai gold/silver rates, USD/INR, US & India market indicators, and
news headlines; writes data/latest.json for the Chrome new-tab dashboard and
keeps day-by-day history in data/history/ so missed days are never lost.

Every source is wrapped so one failure never stops the rest; failures are
listed in latest.json["errors"] and shown in the dashboard.
"""
from __future__ import annotations

import csv
import datetime as dt
import email.utils
import html
import io
import json
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
HIST = DATA / "history"
IST = ZoneInfo("Asia/Kolkata")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/130.0 Safari/537.36")
TROY_OZ_G = 31.1034768
ERRORS: list[str] = []


# --------------------------------------------------------------------------- utils
def now_ist() -> dt.datetime:
    return dt.datetime.now(IST)


def fetch(url: str, timeout: int = 30, retries: int = 2, accept: str = "*/*") -> str:
    last = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": UA, "Accept": accept, "Accept-Language": "en-IN,en;q=0.9"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read()
                charset = r.headers.get_content_charset() or "utf-8"
                return raw.decode(charset, errors="replace")
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"{url.split('?')[0]}: {last}")


def fetch_json(url: str, **kw):
    return json.loads(fetch(url, accept="application/json", **kw))


def safe(label: str, fn, default=None):
    try:
        return fn()
    except Exception as e:  # noqa: BLE001
        msg = f"{label}: {e}"
        print("WARN", msg, file=sys.stderr)
        ERRORS.append(msg[:300])
        return default


def load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return default


def save_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


def html_to_text(src: str) -> str:
    src = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", src)
    src = re.sub(r"(?s)<[^>]+>", " ", src)
    src = html.unescape(src)
    return re.sub(r"\s+", " ", src)


# ------------------------------------------------------------------ spot metals
def spot_usd_oz(symbol: str) -> float:
    """International spot price in USD per troy ounce (XAU = gold, XAG = silver)."""
    try:
        j = fetch_json(f"https://api.gold-api.com/price/{symbol}")
        return float(j["price"])
    except Exception:  # noqa: BLE001
        fut = {"XAU": "GC=F", "XAG": "SI=F"}[symbol]
        return yahoo_series(fut, "5d")[-1]["value"]


# --------------------------------------------------- Chennai retail gold/silver
AMOUNT = r"(?:₹|Rs\.?|INR)\s*([0-9][0-9,]*(?:\.[0-9]+)?)"


def _amounts_after(text: str, pattern: str, window: int = 500) -> list[float]:
    out = []
    for m in re.finditer(pattern, text, flags=re.I):
        chunk = text[m.end(): m.end() + window]
        for a in re.findall(AMOUNT, chunk):
            try:
                out.append(float(a.replace(",", "")))
            except ValueError:
                pass
    return out


def parse_gold(text: str, expected_24k: float | None) -> tuple[float, float] | None:
    """Find today's 1-gram 22K and 24K retail prices in page text.

    Heuristic: collect ₹ amounts that follow "22 carat"/"24 carat" mentions, keep
    those in a plausible per-gram band (anchored on international spot when
    available), take the most common value, and require 24K/22K ≈ 1.09.
    """
    if expected_24k:
        lo, hi = expected_24k * 0.85, expected_24k * 1.35
    else:
        lo, hi = 3000, 60000

    def cands(k: str, lo_k: float, hi_k: float) -> list[float]:
        pat = rf"\b{k}\s*(?:K|KT|Ct|Carat|Karat)s?\b"
        return [a for a in _amounts_after(text, pat) if lo_k <= a <= hi_k]

    c22 = cands("22", lo * 0.88, hi)
    c24 = cands("24", lo, hi * 1.1)
    if not c22 or not c24:
        return None
    for v22, _ in Counter(c22).most_common(5):
        for v24, _ in Counter(c24).most_common(5):
            if 1.06 <= v24 / v22 <= 1.12:
                return v22, v24
    return None


def parse_silver(text: str, expected_g: float | None) -> float | None:
    """Silver price per gram. Accepts per-gram or per-kg figures."""
    lo, hi = (expected_g * 0.8, expected_g * 1.6) if expected_g else (40, 2000)
    vals = []
    for a in _amounts_after(text, r"\bsilver\b", 600):
        if lo <= a <= hi:
            vals.append(a)
        elif lo * 1000 <= a <= hi * 1000:
            vals.append(round(a / 1000, 2))
    if not vals:
        return None
    return Counter(vals).most_common(1)[0][0]


GOLD_SOURCES = [
    ("GoodReturns", "https://www.goodreturns.in/gold-rates/chennai.html"),
    ("LiveChennai", "https://www.livechennai.com/gold_silverrate.asp"),
    ("BankBazaar", "https://www.bankbazaar.com/gold-rate-chennai.html"),
]
SILVER_SOURCES = [
    ("GoodReturns", "https://www.goodreturns.in/silver-rates/chennai.html"),
    ("LiveChennai", "https://www.livechennai.com/gold_silverrate.asp"),
    ("BankBazaar", "https://www.bankbazaar.com/silver-rate-chennai.html"),
]


def collect_metals(usdinr: float | None) -> dict:
    today = now_ist().date().isoformat()
    hist = load_json(HIST / "metals.json", {"days": {}})
    day = hist["days"].get(today, {})

    xau = safe("Spot gold", lambda: spot_usd_oz("XAU"))
    xag = safe("Spot silver", lambda: spot_usd_oz("XAG"))
    spot24 = round(xau * usdinr / TROY_OZ_G, 2) if xau and usdinr else None
    spotag = round(xag * usdinr / TROY_OZ_G, 2) if xag and usdinr else None
    if spot24:
        day["spot_24k_inr_g"] = spot24
        day["spot_gold_usd_oz"] = round(xau, 2)
    if spotag:
        day["spot_silver_inr_g"] = spotag

    pages: dict[str, str] = {}

    def page(url):
        if url not in pages:
            pages[url] = html_to_text(fetch(url))
        return pages[url]

    gold_err = []
    for name, url in GOLD_SOURCES:
        try:
            got = parse_gold(page(url), spot24)
            if got:
                day["k22"], day["k24"], day["gold_source"] = got[0], got[1], name
                break
            gold_err.append(f"{name}: no matching rates on page")
        except Exception as e:  # noqa: BLE001
            gold_err.append(f"{name}: {e}")
    else:
        ERRORS.append("Chennai gold: " + "; ".join(gold_err)[:300])

    silver_err = []
    for name, url in SILVER_SOURCES:
        try:
            got = parse_silver(page(url), spotag)
            if got:
                day["silver_g"], day["silver_source"] = got, name
                break
            silver_err.append(f"{name}: no matching rate on page")
        except Exception as e:  # noqa: BLE001
            silver_err.append(f"{name}: {e}")
    else:
        ERRORS.append("Chennai silver: " + "; ".join(silver_err)[:300])

    if day:
        day["updated"] = now_ist().isoformat(timespec="minutes")
        hist["days"][today] = day
    keep = sorted(hist["days"])[-730:]
    hist["days"] = {d: hist["days"][d] for d in keep}
    save_json(HIST / "metals.json", hist)

    rows = [{"date": d, **hist["days"][d]} for d in keep[-180:]]
    return {
        "city": "Chennai",
        "unit": "INR per gram",
        "note": "Retail board rates (excl. GST & making charges). Spot = international price converted to INR, excl. import duty.",
        "sources": {n: u for n, u in GOLD_SOURCES + SILVER_SOURCES},
        "history": rows,
    }


# ----------------------------------------------------------- FX & indicators
def frankfurter_usdinr(days: int = 200) -> list[dict]:
    start = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    for base in ("https://api.frankfurter.dev/v1", "https://api.frankfurter.app"):
        try:
            j = fetch_json(f"{base}/{start}..?from=USD&to=INR")
            return [{"date": d, "value": round(v["INR"], 4)} for d, v in sorted(j["rates"].items())]
        except Exception:  # noqa: BLE001
            continue
    raise RuntimeError("Frankfurter unavailable")


def fred_series(series_id: str, start: str) -> list[dict]:
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}&cosd={start}"
    rows = list(csv.reader(io.StringIO(fetch(url))))
    out = []
    for r in rows[1:]:
        if len(r) >= 2 and r[1] not in ("", "."):
            try:
                out.append({"date": r[0], "value": float(r[1])})
            except ValueError:
                pass
    if not out:
        raise RuntimeError(f"FRED {series_id}: empty")
    return out


def yahoo_series(symbol: str, rng: str = "1y") -> list[dict]:
    url = (f"https://query1.finance.yahoo.com/v8/finance/chart/"
           f"{urllib.parse.quote(symbol)}?range={rng}&interval=1d")
    res = fetch_json(url)["chart"]["result"][0]
    ts, closes = res["timestamp"], res["indicators"]["quote"][0]["close"]
    out = []
    for t, c in zip(ts, closes):
        if c is not None:
            d = dt.datetime.fromtimestamp(t, IST).date().isoformat()
            out.append({"date": d, "value": round(c, 2)})
    if not out:
        raise RuntimeError(f"Yahoo {symbol}: empty")
    return out


def yoy(series: list[dict]) -> list[dict]:
    """Year-over-year % change for a monthly index (e.g. CPI)."""
    by = {s["date"][:7]: s["value"] for s in series}
    out = []
    for s in series:
        y, m = int(s["date"][:4]), s["date"][5:7]
        prev = by.get(f"{y - 1}-{m}")
        if prev:
            out.append({"date": s["date"], "value": round((s["value"] / prev - 1) * 100, 2)})
    return out


INDICATORS = [
    # id, group, name, unit, frequency, loader, source label/url, explainer
    ("cpi_us", "us", "US inflation (CPI, YoY)", "%", "Monthly",
     lambda s: yoy(fred_series("CPIAUCSL", s)), "FRED · CPIAUCSL",
     "How fast US prices are rising. High = Fed keeps rates high = strong dollar."),
    ("fedrate", "us", "US Fed funds rate", "%", "Daily",
     lambda s: fred_series("DFF", s), "FRED · DFF",
     "The Fed's policy rate. Cuts usually weaken the dollar and lift gold."),
    ("us10y", "us", "US 10-year bond yield", "%", "Daily",
     lambda s: fred_series("DGS10", s), "FRED · DGS10",
     "Global benchmark for borrowing costs, including home loans."),
    ("dxy", "us", "US dollar index (broad)", "index", "Daily",
     lambda s: fred_series("DTWEXBGS", s), "FRED · DTWEXBGS",
     "Dollar's strength vs major trading partners. Up = rupee usually weakens."),
    ("sp500", "us", "S&P 500", "pts", "Daily",
     lambda s: fred_series("SP500", s), "FRED · SP500",
     "Top 500 US companies — overall US market mood."),
    ("nasdaq", "us", "Nasdaq Composite (tech & AI)", "pts", "Daily",
     lambda s: fred_series("NASDAQCOM", s), "FRED · NASDAQCOM",
     "Tech-heavy index — reflects AI/tech investment sentiment."),
    ("unrate", "us", "US unemployment", "%", "Monthly",
     lambda s: fred_series("UNRATE", s), "FRED · UNRATE",
     "Jobs health. Rising unemployment = recession risk."),
    ("brent", "global", "Brent crude oil", "USD/bbl", "Daily",
     lambda s: fred_series("DCOILBRENTEU", s), "FRED · DCOILBRENTEU",
     "Oil drives Indian fuel prices & inflation. Spikes with Middle-East tension."),
    ("nifty", "india", "Nifty 50", "pts", "Daily",
     lambda s: yahoo_series("^NSEI"), "Yahoo Finance · ^NSEI",
     "India's top 50 companies — Indian market mood."),
    ("sensex", "india", "Sensex", "pts", "Daily",
     lambda s: yahoo_series("^BSESN"), "Yahoo Finance · ^BSESN",
     "BSE's top 30 companies."),
    ("cpi_in", "india", "India inflation (CPI, YoY)", "%", "Monthly",
     lambda s: yoy(fred_series("INDCPIALLMINMEI", s)), "FRED · OECD INDCPIALLMINMEI",
     "How fast prices rise in India. Check the 'as of' date — this series lags."),
]


def collect_indicators() -> list[dict]:
    start = (dt.date.today() - dt.timedelta(days=550)).isoformat()
    cutoff = (dt.date.today() - dt.timedelta(days=400)).isoformat()
    out = []
    for iid, group, name, unit, freq, loader, src, explain in INDICATORS:
        hist = safe(name, lambda: loader(start), []) or []
        hist = [h for h in hist if h["date"] >= cutoff]
        out.append({"id": iid, "group": group, "name": name, "unit": unit,
                    "frequency": freq, "source": src, "explain": explain,
                    "history": hist})
    return out


# ------------------------------------------------------------------------ news
def gnews(query: str, region: str = "IN") -> list[dict]:
    hl, gl, ceid = ("en-IN", "IN", "IN:en") if region == "IN" else ("en-US", "US", "US:en")
    url = ("https://news.google.com/rss/search?q=" + urllib.parse.quote(query)
           + f"&hl={hl}&gl={gl}&ceid={ceid}")
    root = ET.fromstring(fetch(url, accept="application/rss+xml"))
    items = []
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        src_el = it.find("source")
        source = (src_el.text or "").strip() if src_el is not None else ""
        if source and title.endswith(" - " + source):
            title = title[: -len(source) - 3]
        pub = it.findtext("pubDate")
        try:
            published = email.utils.parsedate_to_datetime(pub).astimezone(IST).isoformat(timespec="minutes")
        except Exception:  # noqa: BLE001
            published = None
        items.append({"title": html.unescape(title), "source": source,
                      "url": it.findtext("link"), "published": published})
    items.sort(key=lambda x: x["published"] or "", reverse=True)
    return items


def norm_title(t: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", t.lower())[:70]


def dedupe(items: list[dict], seen: set[str], limit: int) -> list[dict]:
    out = []
    for i in items:
        k = norm_title(i["title"])
        if k in seen:
            continue
        seen.add(k)
        out.append(i)
        if len(out) >= limit:
            break
    return out


ECON_FEEDS = [
    ("us_economy", "US economy & the dollar", "US",
     '(Fed OR "Federal Reserve" OR inflation OR tariffs OR "Wall Street" OR dollar OR Treasury) "US economy" when:2d'),
    ("ai_tech", "AI & tech shaping the economy", "US",
     '(AI OR "artificial intelligence" OR Nvidia OR OpenAI OR Anthropic OR chips OR semiconductor) (investment OR market OR stocks OR jobs OR economy) when:2d'),
    ("india_economy", "India economy & markets", "IN",
     '(RBI OR Sensex OR Nifty OR rupee OR "India GDP" OR "India inflation" OR FII) when:2d'),
    ("gold_news", "Gold & silver market", "IN",
     '(gold OR silver) price (India OR Chennai) when:2d'),
]

DEV_FEEDS = [
    ("Chennai", 'Chennai (metro OR "metro rail" OR CMRL OR flyover OR mall OR hospital OR "IT park" OR airport OR Parandur OR CMDA OR township OR "bus terminus" OR "real estate" OR "land price" OR apartment OR "elevated corridor" OR "ring road") when:7d'),
    ("Chennai", '(Tamil Nadu OR TIDCO OR SIPCOT OR "Chennai suburb") (project OR investment OR "foundation stone" OR inaugurated OR approval) when:7d'),
    ("India", 'India ("real estate" OR housing OR "metro rail" OR expressway OR airport OR "infrastructure project" OR "smart city") (launch OR approved OR investment OR sales) when:3d'),
]

DEV_CATEGORIES = {
    "Metro & rail": r"\bmetro\b|cmrl|\brail|railway|station|mrts|suburban train|vande",
    "Roads & flyovers": r"flyover|road|highway|expressway|corridor|bridge|bypass|underpass|interchange",
    "Airport": r"airport|parandur|aviation",
    "Malls & retail": r"\bmall\b|retail|shopping|lulu|phoenix|hypermarket|multiplex",
    "Hospitals & health": r"hospital|medical|health ?care|clinic|aiims",
    "IT parks & jobs": r"it park|tech park|tidel|sipcot|campus|office space|gcc|data cent(er|re)|semiconductor|factory|plant|manufactur",
    "Housing & real estate": r"real estate|housing|apartment|villa|plot|land price|property|realty|township|cmda|rera|launch",
    "Bus & transport": r"bus terminus|bus stand|\bmtc\b|kilambakkam|bus depot|electric bus",
    "Water & civic": r"water|sewage|storm ?water|desalination|lake|flood|civic|gcc corporation",
}

CHENNAI_AREAS = [
    "OMR", "ECR", "GST Road", "Sholinganallur", "Siruseri", "Kelambakkam", "Perungudi",
    "Thoraipakkam", "Navalur", "Velachery", "Guindy", "Porur", "Poonamallee", "Vadapalani",
    "Koyambedu", "Anna Nagar", "T Nagar", "T. Nagar", "Adyar", "Mylapore", "Egmore",
    "Tambaram", "Chromepet", "Pallavaram", "Medavakkam", "Pallikaranai", "Madipakkam",
    "Ambattur", "Avadi", "Madhavaram", "Perambur", "Kolathur", "Red Hills", "Tiruvottiyur",
    "Ennore", "Kilambakkam", "Vandalur", "Guduvanchery", "Urapakkam", "Maraimalai Nagar",
    "Sriperumbudur", "Oragadam", "Mahindra World City", "Chengalpattu", "Parandur",
    "Thiruvallur", "Kanchipuram", "Mogappair", "Valasaravakkam", "Saidapet", "Teynampet",
    "Nungambakkam", "Kodambakkam", "Ashok Nagar", "K K Nagar", "Alandur", "St Thomas Mount",
    "Meenambakkam", "Mamallapuram", "Mahabalipuram", "Thiruporur", "Padappai", "Minjur",
    "Ponneri", "Tirusulam", "Manali", "Royapuram", "Washermanpet", "Central", "Marina",
]
_AREA_RE = [(a.replace("T. Nagar", "T Nagar"), re.compile(r"\b" + re.escape(a) + r"\b", re.I))
            for a in CHENNAI_AREAS]


def tag_development(title: str) -> tuple[list[str], list[str]]:
    t = title.lower()
    cats = [c for c, rx in DEV_CATEGORIES.items() if re.search(rx, t)]
    areas = sorted({a for a, rx in _AREA_RE if rx.search(title)})
    return cats or ["Other"], areas


HOTSPOTS = [
    ("ru_ua", "Russia – Ukraine", "Europe",
     '(Russia Ukraine) (war OR attack OR ceasefire OR talks OR strike) when:2d',
     '(Russia OR Ukraine OR Kremlin OR Zelensky) (war OR attack OR ceasefire OR strike)'),
    ("israel_gaza", "Israel – Gaza / Lebanon", "Middle East",
     '(Israel OR Gaza OR Hamas OR Hezbollah OR Lebanon OR "West Bank") when:2d',
     '(Israel OR Gaza OR Hamas OR Hezbollah)'),
    ("iran", "Iran & the Gulf", "Middle East",
     '(Iran OR Houthi OR "Red Sea" OR "Strait of Hormuz") (attack OR sanctions OR nuclear OR strike OR tension) when:2d',
     '(Iran OR Houthi OR "Red Sea" OR Hormuz)'),
    ("ind_pak", "India – Pakistan / Kashmir", "South Asia",
     '(India Pakistan OR Kashmir OR LoC OR "Line of Control") (army OR attack OR terror OR tension OR border) when:3d',
     '(India Pakistan OR Kashmir OR "Line of Control")'),
    ("china_taiwan", "China – Taiwan / South China Sea", "Asia-Pacific",
     '(China Taiwan OR "South China Sea" OR "Taiwan Strait" OR Philippines China) (military OR drills OR tension) when:3d',
     '(Taiwan OR "South China Sea" OR "Taiwan Strait")'),
    ("ind_china", "India – China border", "South Asia",
     '(India China) (border OR LAC OR Ladakh OR Arunachal OR troops) when:7d',
     '(India China) (border OR LAC OR Ladakh)'),
    ("korea", "Korean peninsula", "Asia-Pacific",
     '("North Korea" OR Pyongyang OR "Kim Jong Un") (missile OR military OR tension) when:7d',
     '("North Korea" OR Pyongyang)'),
    ("africa", "Sudan & Africa conflicts", "Africa",
     '(Sudan OR RSF OR Sahel OR Congo OR "M23" OR Somalia OR Ethiopia) (war OR fighting OR attack OR conflict) when:3d',
     '(Sudan OR Sahel OR Congo OR Somalia) (war OR fighting OR conflict)'),
    ("myanmar", "Myanmar civil war", "Asia-Pacific",
     'Myanmar (junta OR fighting OR rebels OR war) when:7d',
     'Myanmar (junta OR fighting OR rebels)'),
]

POLITICS_FEEDS = [
    ("world_politics", "World politics & diplomacy", "US",
     '(summit OR sanctions OR "United Nations" OR NATO OR G20 OR "trade deal" OR election) world leaders when:1d'),
    ("us_politics", "US politics (global impact)", "US",
     '(White House OR Congress OR Trump OR "executive order" OR tariffs) when:1d'),
    ("india_politics", "India politics & foreign policy", "IN",
     '(Modi OR "Parliament" OR "External Affairs" OR Jaishankar OR "Tamil Nadu government" OR "Lok Sabha") when:1d'),
]


def gdelt_timeline(query: str) -> list[dict]:
    """Daily share of global online news coverage mentioning the query (GDELT)."""
    url = ("https://api.gdeltproject.org/api/v2/doc/doc?format=json&mode=timelinevol"
           "&timespan=30d&timelinesmooth=0&query=" + urllib.parse.quote(query))
    j = fetch_json(url, timeout=40, retries=1)
    data = j["timeline"][0]["data"]
    by_day: dict[str, list[float]] = {}
    for p in data:
        d = p["date"][:8]
        by_day.setdefault(f"{d[:4]}-{d[4:6]}-{d[6:]}", []).append(float(p["value"]))
    return [{"date": d, "value": round(sum(v) / len(v), 4)} for d, v in sorted(by_day.items())]


def collect_news() -> dict:
    seen: set[str] = set()
    econ = []
    for key, label, region, q in ECON_FEEDS:
        items = safe(f"News: {label}", lambda: gnews(q, region), []) or []
        econ.append({"key": key, "label": label, "items": dedupe(items, seen, 12)})

    devs = []
    for scope, q in DEV_FEEDS:
        items = safe(f"News: {scope} developments", lambda: gnews(q, "IN"), []) or []
        for i in dedupe(items, seen, 40):
            cats, areas = tag_development(i["title"])
            if scope == "India" and re.search(r"chennai|tamil nadu", i["title"], re.I):
                scope_i = "Chennai"
            else:
                scope_i = scope
            devs.append({**i, "scope": scope_i, "categories": cats, "areas": areas})
    devs.sort(key=lambda x: x["published"] or "", reverse=True)

    hist = load_json(HIST / "hotspots.json", {"days": {}})
    today = now_ist().date().isoformat()
    hotspots = []
    for hid, name, region, q, gq in HOTSPOTS:
        items = safe(f"News: {name}", lambda: gnews(q, "US"), []) or []
        tl = safe(f"GDELT: {name}", lambda: gdelt_timeline(gq), None)
        time.sleep(6)  # GDELT asks for ≤1 request / 5 s
        last24 = sum(1 for i in items if i["published"] and
                     dt.datetime.fromisoformat(i["published"]) > now_ist() - dt.timedelta(hours=24))
        hist["days"].setdefault(today, {})[hid] = last24
        hotspots.append({"id": hid, "name": name, "region": region,
                         "headlines_24h": last24,
                         "timeline": tl, "timeline_source": "GDELT" if tl else "headline count",
                         "items": dedupe(items, seen, 8)})
    keep = sorted(hist["days"])[-120:]
    hist["days"] = {d: hist["days"][d] for d in keep}
    save_json(HIST / "hotspots.json", hist)
    for h in hotspots:  # fallback trend from our own daily headline counts
        if not h["timeline"]:
            h["timeline"] = [{"date": d, "value": hist["days"][d].get(h["id"], 0)} for d in keep[-30:]]

    politics = []
    for key, label, region, q in POLITICS_FEEDS:
        items = safe(f"News: {label}", lambda: gnews(q, region), []) or []
        politics.append({"key": key, "label": label, "items": dedupe(items, seen, 10)})

    return {"econ": econ, "developments": devs, "hotspots": hotspots, "politics": politics}


# ------------------------------------------------------------------------ main
def main() -> int:
    t0 = time.time()
    fx_hist = safe("USD/INR (Frankfurter)", frankfurter_usdinr, None)
    fx_source = "Frankfurter (ECB reference rates)"
    if not fx_hist:
        fx_hist = safe("USD/INR (FRED)", lambda: fred_series(
            "DEXINUS", (dt.date.today() - dt.timedelta(days=200)).isoformat()), []) or []
        fx_source = "FRED · DEXINUS"
    usdinr = fx_hist[-1]["value"] if fx_hist else None

    out = {
        "generated_at": now_ist().isoformat(timespec="minutes"),
        "metals": collect_metals(usdinr),
        "fx": {"pair": "USD/INR", "source": fx_source, "history": fx_hist},
        "indicators": collect_indicators(),
        **collect_news(),
    }
    out["errors"] = ERRORS
    save_json(DATA / "latest.json", out)
    print(f"Done in {time.time() - t0:.0f}s with {len(ERRORS)} warning(s).")
    for e in ERRORS:
        print(" -", e)
    return 0


if __name__ == "__main__":
    sys.exit(main())
