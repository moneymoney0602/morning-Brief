"""Generate extension/sample-data.json — MADE-UP numbers for previewing the layout."""
import datetime as dt, json, math, random, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "collector"))
import collect as c

random.seed(7)
ROOT = Path(__file__).resolve().parents[1]
today = dt.date(2026, 11, 30)
days = [today - dt.timedelta(days=i) for i in range(179, -1, -1)]

def walk(start, vol, n, drift=0.0):
    v, out = start, []
    for _ in range(n):
        v *= 1 + drift + random.gauss(0, vol); out.append(v)
    return out

g22 = walk(10400, 0.007, len(days), 0.0008); ag = walk(150, 0.012, len(days), 0.0006)
metals = []
for d, k22, s in zip(days, g22, ag):
    if d.weekday() == 6 and random.random() < 0.5: continue  # some missing days
    k22 = round(k22 / 5) * 5
    metals.append({"date": d.isoformat(), "k22": k22, "k24": round(k22 * 1.091), "silver_g": round(s, 1),
                   "spot_24k_inr_g": round(k22 * 1.091 / 1.075, 2), "spot_gold_usd_oz": round(k22 * 1.091 / 1.075 * 31.1035 / 88.6, 1),
                   "spot_silver_inr_g": round(s / 1.08, 2), "gold_source": "GoodReturns", "silver_source": "GoodReturns"})

bd = [d for d in days if d.weekday() < 5]
def series(vals, ds=bd): return [{"date": d.isoformat(), "value": round(v, 2)} for d, v in zip(ds, vals)]
months = [dt.date(2025 + (m // 12), m % 12 + 1, 1) for m in range(10, 23)]
inds = []
spec = {"cpi_us": series([2.9, 2.8, 2.7, 2.8, 3.0, 2.9, 2.7, 2.6, 2.6, 2.5, 2.4, 2.5, 2.4], months),
        "fedrate": series([3.88] * 60 + [3.63] * 40 + [3.38] * (len(bd) - 100)),
        "us10y": series(walk(4.2, 0.01, len(bd))), "dxy": series(walk(121, 0.003, len(bd))),
        "sp500": series(walk(6400, 0.008, len(bd), 0.0006)), "nasdaq": series(walk(21000, 0.011, len(bd), 0.0008)),
        "unrate": series([4.2, 4.3, 4.3, 4.4, 4.3, 4.4, 4.5, 4.4, 4.5, 4.6, 4.5, 4.6, 4.6], months),
        "brent": series(walk(68, 0.015, len(bd))), "nifty": series(walk(24800, 0.007, len(bd), 0.0005)),
        "sensex": series(walk(81500, 0.007, len(bd), 0.0005)),
        "cpi_in": series([3.2, 2.9, 2.1, 1.8, 1.6, 2.1, 2.4, 2.9, 3.1, 3.3, 3.0, 2.8, 2.6], months)}
for iid, group, name, unit, freq, _l, src, explain in c.INDICATORS:
    inds.append({"id": iid, "group": group, "name": name, "unit": unit, "frequency": freq, "source": src, "explain": explain, "history": spec[iid]})

now = dt.datetime(2026, 11, 30, 7, 15, tzinfo=c.IST)
def item(t, src, h): return {"title": t, "source": src, "url": "https://news.google.com/", "published": (now - dt.timedelta(hours=h)).isoformat(timespec="minutes")}
S = "(sample)"
econ = [{"key": k, "label": lab, "items": [item(f"Sample headline {i+1} about {lab.lower()} {S}", "Sample Times", i * 3 + 1) for i in range(6)]} for k, lab, *_ in c.ECON_FEEDS]
dev_titles = [
 "CMRL Phase 2: Porur–Vadapalani metro stretch trial run next month", "New mall planned near Sholinganallur on OMR",
 "Multi-speciality hospital to come up in Tambaram", "Kilambakkam bus terminus gets new skywalk to suburban station",
 "Parandur airport land acquisition enters final phase", "Elevated corridor on GST Road from Tambaram to Chengalpattu approved",
 "IT park expansion at Siruseri SIPCOT to add 20,000 jobs", "Apartment launches rise in Porur and Poonamallee belt",
 "Velachery flyover second tier opens to traffic", "Madhavaram metro depot construction speeds up",
 "Avadi gets new government hospital block", "Land prices along OMR rise as metro nears Navalur",
 "Guindy industrial estate to get tech park redevelopment", "Storm water drain works in Velachery to finish before monsoon",
 "Mumbai metro line 3 fully opens", "Bengaluru housing sales up 12% in Q3", "Navi Mumbai airport begins full operations",
 "Delhi–Mumbai expressway new stretch opens", "Hyderabad sees record office leasing"]
devs = []
for i, t in enumerate(dev_titles):
    cats, areas = c.tag_development(t)
    devs.append({**item(t + " " + S, "Sample Times", i * 5 + 2), "scope": "Chennai" if i < 14 else "India", "categories": cats, "areas": areas})
hot = []
base = {"ru_ua": 1.9, "israel_gaza": 1.6, "iran": 0.9, "ind_pak": 0.5, "china_taiwan": 0.45, "ind_china": 0.2, "korea": 0.18, "africa": 0.3, "myanmar": 0.08}
for hid, name, region, *_ in c.HOTSPOTS:
    tl = [{"date": (today - dt.timedelta(days=29 - i)).isoformat(), "value": round(max(0.01, base[hid] * (1 + 0.25 * math.sin(i / 4 + len(hid)) + random.gauss(0, 0.08))), 4)} for i in range(30)]
    hot.append({"id": hid, "name": name, "region": region, "headlines_24h": int(base[hid] * 40), "timeline": tl, "timeline_source": "GDELT",
                "items": [item(f"Sample headline {j+1} on {name} {S}", "Sample Wire", j * 2 + 1) for j in range(5)]})
pol = [{"key": k, "label": lab, "items": [item(f"Sample headline {i+1}: {lab.lower()} {S}", "Sample Post", i * 2 + 1) for i in range(6)]} for k, lab, *_ in c.POLITICS_FEEDS]
out = {"sample": True, "generated_at": now.isoformat(timespec="minutes"),
       "metals": {"city": "Chennai", "unit": "INR per gram", "history": metals},
       "fx": {"pair": "USD/INR", "source": "Frankfurter (ECB reference rates)", "history": series(walk(87.2, 0.002, len(bd), 0.0001))},
       "indicators": inds, "econ": econ, "developments": devs, "hotspots": hot, "politics": pol, "errors": []}
(ROOT / "extension" / "sample-data.json").write_text(json.dumps(out, ensure_ascii=False))
print("wrote sample-data.json")
