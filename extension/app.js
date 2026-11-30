/* Morning Brief — new-tab dashboard. Plain JS, Chart.js (vendored, no remote code). */
"use strict";

// ------------------------------------------------------------------ storage
const hasChrome = typeof chrome !== "undefined" && chrome.storage && chrome.storage.local;
const store = {
  async get(key) {
    if (hasChrome) return (await chrome.storage.local.get(key))[key];
    try { return JSON.parse(localStorage.getItem(key)); } catch { return undefined; }
  },
  async set(key, val) {
    if (hasChrome) return chrome.storage.local.set({ [key]: val });
    localStorage.setItem(key, JSON.stringify(val));
  },
};

// ------------------------------------------------------------------ helpers
const $ = (s, el = document) => el.querySelector(s);
const h = (tag, attrs = {}, ...kids) => {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const k of kids.flat()) if (k != null && k !== false) el.append(k.nodeType ? k : String(k));
  return el;
};
const css = (name) => getComputedStyle($(".viz-root")).getPropertyValue(name).trim();
const inr = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 });
const inr2 = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 });
const num = (v, d = 2) => v == null ? "—" : new Intl.NumberFormat("en-IN", { maximumFractionDigits: d }).format(v);
const rupee = (v) => v == null ? "—" : "₹" + (v >= 1000 ? inr.format(v) : inr2.format(v));
const istToday = () => new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" });
const parseD = (s) => new Date(s + "T00:00:00");
const fmtD = (s, o = { day: "numeric", month: "short" }) => parseD(s).toLocaleDateString("en-IN", o);
const addDays = (s, n) => { const d = parseD(s); d.setDate(d.getDate() + n); return d.toLocaleDateString("en-CA"); };
function ago(iso) {
  if (!iso) return "";
  const m = Math.round((Date.now() - new Date(iso)) / 60000);
  if (m < 60) return `${Math.max(m, 1)} min ago`;
  if (m < 1440) return `${Math.round(m / 60)} h ago`;
  return `${Math.round(m / 1440)} d ago`;
}
function deltaEl(cur, prev, { money = false, pct = true, unit = "" } = {}) {
  if (cur == null || prev == null) return h("span", { class: "flat" }, "no previous value");
  const d = cur - prev;
  const cls = d > 0 ? "up" : d < 0 ? "down" : "flat";
  const arrow = d > 0 ? "▲" : d < 0 ? "▼" : "■";
  const abs = money ? rupee(Math.abs(d)) : num(Math.abs(d)) + unit;
  const p = pct && prev ? ` (${num(Math.abs(d / prev * 100), 2)}%)` : "";
  return h("span", { class: cls }, `${arrow} ${abs}${p}`);
}

// ------------------------------------------------------------------ charts
const charts = new Map();
function chartDefaults() {
  Chart.defaults.font.family = 'system-ui, -apple-system, "Segoe UI", sans-serif';
  Chart.defaults.font.size = 11;
  Chart.defaults.color = css("--text-secondary");
  Chart.defaults.borderColor = css("--grid");
  Chart.defaults.animation = false;
  Chart.defaults.maintainAspectRatio = false;
  Chart.defaults.plugins.legend.display = false; // we draw HTML legends
  Object.assign(Chart.defaults.plugins.tooltip, {
    backgroundColor: css("--surface-1"), titleColor: css("--text-primary"),
    bodyColor: css("--text-primary"), borderColor: css("--axis"), borderWidth: 1,
    padding: 8, boxPadding: 4, usePointStyle: true,
  });
}
// vertical crosshair for line charts
const crosshair = {
  id: "crosshair",
  afterDatasetsDraw(chart) {
    const a = chart.tooltip?.getActiveElements?.();
    if (chart.config.type !== "line" || !a?.length) return;
    const { ctx, chartArea } = chart; const x = a[0].element.x;
    ctx.save(); ctx.strokeStyle = css("--axis"); ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(x, chartArea.top); ctx.lineTo(x, chartArea.bottom); ctx.stroke(); ctx.restore();
  },
};
function drawChart(canvas, config) {
  const key = canvas.dataset.key;
  charts.get(key)?.destroy();
  config.plugins = [...(config.plugins || []), crosshair];
  charts.set(key, new Chart(canvas, config));
}
function lineConfig(labels, datasets, { yFmt = (v) => num(v), tipFmt = yFmt, small = false } = {}) {
  return {
    type: "line",
    data: { labels, datasets: datasets.map((d) => ({
      borderWidth: 2, pointRadius: 0, pointHoverRadius: 5, pointHoverBorderWidth: 2,
      pointHoverBorderColor: css("--surface-1"), tension: 0.25, spanGaps: true,
      backgroundColor: d.borderColor, ...d })) },
    options: {
      interaction: { mode: "index", intersect: false },
      layout: { padding: { top: 4, right: 4 } },
      scales: {
        x: { display: !small, grid: { display: false }, border: { color: css("--axis") },
             ticks: { maxTicksLimit: 6, maxRotation: 0, autoSkip: true } },
        y: { grid: { color: css("--grid") }, border: { display: false },
             ticks: { maxTicksLimit: small ? 3 : 5, callback: yFmt } },
      },
      plugins: { tooltip: { callbacks: { label: (c) => ` ${c.dataset.label}: ${tipFmt(c.parsed.y)}` } } },
    },
  };
}
function barConfig(labels, values, { onClick, fmt = (v) => num(v, 0), label = "" } = {}) {
  return {
    type: "bar",
    data: { labels, datasets: [{ label, data: values, backgroundColor: css("--series-1"),
      borderRadius: { topRight: 4, bottomRight: 4 }, borderSkipped: "start",
      barPercentage: 0.8, categoryPercentage: 0.9, maxBarThickness: 18 }] },
    options: {
      indexAxis: "y",
      scales: {
        x: { grid: { color: css("--grid") }, border: { display: false }, ticks: { maxTicksLimit: 5, precision: 0, callback: fmt } },
        y: { grid: { display: false }, border: { color: css("--axis") }, ticks: { color: css("--text-primary"), autoSkip: false } },
      },
      plugins: { tooltip: { callbacks: { label: (c) => ` ${label}: ${fmt(c.parsed.x)}` } } },
      onClick: (e, els, chart) => {
        const pts = chart.getElementsAtEventForMode(e, "y", { intersect: false }, false);
        if (pts.length && onClick) onClick(labels[pts[0].index]);
      },
      onHover: (e, els) => { e.native.target.style.cursor = onClick && els.length ? "pointer" : "default"; },
    },
  };
}
function legend(items) {
  return h("div", { class: "legend" }, items.map(([name, color]) =>
    h("span", {}, h("i", { style: `background:${color}` }), name)));
}
/** A card with a title, segmented controls, a chart and a "Table" view toggle. */
function chartCard(card, { title, sub, controls = [], render, height = "" }) {
  card.replaceChildren();
  const body = h("div");
  let asTable = false;
  const tblBtn = h("button", { "aria-pressed": "false", onclick: () => {
    asTable = !asTable; tblBtn.setAttribute("aria-pressed", String(asTable)); paint(); } }, "Table");
  card.append(h("div", { class: "card-head" },
    h("div", {}, h("h3", {}, title), sub ? h("div", { class: "muted small" }, sub) : null),
    h("div", { style: "display:flex;gap:6px;flex-wrap:wrap" }, ...controls, h("div", { class: "seg" }, tblBtn))), body);
  function paint() {
    const r = render();
    body.replaceChildren();
    if (r.legend) body.append(legend(r.legend));
    if (asTable) {
      body.append(h("div", { style: "max-height:300px;overflow:auto" }, h("table", {},
        h("thead", {}, h("tr", {}, r.table.cols.map((c) => h("th", {}, c)))),
        h("tbody", {}, r.table.rows.map((row) => h("tr", {}, row.map((c) => h("td", {}, c))))))));
    } else {
      const cv = h("canvas", { "data-key": title, role: "img", "aria-label": title });
      body.append(h("div", { class: "chart-wrap " + height }, cv));
      drawChart(cv, r.config);
    }
  }
  paint();
  return paint;
}
function seg(options, initial, onChange) {
  let cur = initial;
  const el = h("div", { class: "seg" });
  const paint = () => el.replaceChildren(...options.map(([v, label]) =>
    h("button", { "aria-pressed": String(v === cur), onclick: () => { cur = v; paint(); onChange(v); } }, label)));
  paint();
  return el;
}

// ------------------------------------------------------------------ data
let DATA = null;
const UI = { metal: "gold", range: 30, week: 0, indGroup: "all", devScope: "all", devCat: null, devArea: null, hotSel: null, hotColor: {} };

async function loadData(force = false) {
  const url = (await store.get("dataUrl")) || "";
  const cached = await store.get("cache");
  if (cached && !force && cached.url === url) render(cached.data, cached.url);
  let src = url;
  if (!src) src = location.protocol.startsWith("http") ? "../data/latest.json" : "sample-data.json";
  try {
    const bust = src.startsWith("http") ? (src.includes("?") ? "&" : "?") + "t=" + Date.now() : "";
    const r = await fetch(src + bust, { cache: "no-store" });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    const data = await r.json();
    await store.set("cache", { url, data });
    render(data, url);
  } catch (e) {
    const b = $("#banner");
    b.hidden = false;
    b.textContent = cached ? `Couldn't refresh (${e.message}). Showing data from ${new Date(cached.data.generated_at).toLocaleString("en-IN")}.`
                           : `Couldn't load data from ${src} (${e.message}). Check the URL in ⚙ Settings.`;
  }
}

function render(data, url) {
  DATA = data;
  chartDefaults();
  const hr = +new Date().toLocaleString("en-US", { hour: "numeric", hour12: false, timeZone: "Asia/Kolkata" });
  $("#greeting").textContent = hr < 12 ? "Good morning" : hr < 17 ? "Good afternoon" : "Good evening";
  $("#today").textContent = new Date().toLocaleDateString("en-IN", { weekday: "long", day: "numeric", month: "long", year: "numeric", timeZone: "Asia/Kolkata" });
  $("#updated").textContent = data.generated_at ? `Data updated ${ago(data.generated_at)}` : "";
  const b = $("#banner");
  b.hidden = !data.sample;
  if (data.sample) b.innerHTML = "<b>Sample data.</b> These numbers are made up to show the layout. Open ⚙ Settings and paste your GitHub data URL to see live rates.";
  const errs = data.errors || [];
  const ed = $("#errors"); ed.hidden = !errs.length;
  $("summary", ed).textContent = `${errs.length} source(s) had trouble on the last update — click for details`;
  $("ul", ed).replaceChildren(...errs.map((e) => h("li", {}, e)));

  renderMetals(); renderIndicators(); renderEconNews(); renderDevelopments();
  renderHotspots(); renderPolitics();
  $("#footer").textContent = "Sources: Chennai board rates (GoodReturns / LiveChennai / BankBazaar), gold-api.com spot, Frankfurter (ECB), FRED (St. Louis Fed), Yahoo Finance, Google News, GDELT. Rates exclude GST & making charges. Not financial advice.";
}

// ------------------------------------------------------------------ metals
function metalRows() { return (DATA.metals?.history || []).slice().sort((a, b) => a.date.localeCompare(b.date)); }
function lastTwo(rows, key) {
  const have = rows.filter((r) => r[key] != null);
  return [have.at(-1), have.at(-2)];
}
function renderMetals() {
  const rows = metalRows();
  const tiles = $("#metal-tiles"); tiles.replaceChildren();
  const tile = (label, key, sub, fmt = rupee) => {
    const [cur, prev] = lastTwo(rows, key);
    tiles.append(h("div", { class: "card tile" },
      h("div", { class: "label" }, label),
      h("div", { class: "value" }, cur ? fmt(cur[key]) : "—"),
      h("div", { class: "delta" }, deltaEl(cur?.[key], prev?.[key], { money: true }),
        prev ? h("span", { class: "muted" }, ` vs ${fmtD(prev.date)}`) : null),
      h("div", { class: "sub" }, cur ? `${cur.date === istToday() ? "Today" : fmtD(cur.date)} · ${sub(cur)}` : "No data yet")));
  };
  tile("Gold 22K · 1 gram", "k22", (r) => `8 g (1 sovereign) ${rupee(r.k22 * 8)} · ${r.gold_source || ""}`);
  tile("Gold 24K · 1 gram", "k24", (r) => `10 g ${rupee(r.k24 * 10)} · ${r.gold_source || ""}`);
  tile("Silver · 1 gram", "silver_g", (r) => `1 kg ${rupee(r.silver_g * 1000)} · ${r.silver_source || ""}`);
  tile("International spot gold · 1 g (24K)", "spot_24k_inr_g", (r) => `$${num(r.spot_gold_usd_oz, 0)}/oz, before import duty`);

  renderWeek(rows);

  const controls = [
    seg([["gold", "Gold"], ["silver", "Silver"]], UI.metal, (v) => { UI.metal = v; repaint(); }),
    seg([[7, "7D"], [30, "30D"], [90, "90D"], [180, "6M"]], UI.range, (v) => { UI.range = v; repaint(); }),
  ];
  const repaint = chartCard($("#metal-chart-card"), {
    title: "Price trend", sub: "₹ per gram, Chennai board rate", controls,
    render: () => {
      const from = addDays(istToday(), -UI.range);
      const r = rows.filter((x) => x.date > from);
      const labels = r.map((x) => fmtD(x.date));
      const sets = UI.metal === "gold"
        ? [["Gold 22K", "k22", "--series-1"], ["Gold 24K", "k24", "--series-2"], ["Spot 24K (intl.)", "spot_24k_inr_g", "--series-3"]]
        : [["Silver", "silver_g", "--series-1"], ["Spot silver (intl.)", "spot_silver_inr_g", "--series-3"]];
      return {
        legend: sets.map(([n, , c]) => [n, css(c)]),
        config: lineConfig(labels, sets.map(([label, k, c]) => ({ label, data: r.map((x) => x[k] ?? null), borderColor: css(c) })),
          { yFmt: (v) => rupee(v) }),
        table: { cols: ["Date", ...sets.map((s) => s[0])], rows: r.slice().reverse().map((x) => [fmtD(x.date), ...sets.map(([, k]) => rupee(x[k]))]) },
      };
    },
  });
}
function renderWeek(rows) {
  const by = Object.fromEntries(rows.map((r) => [r.date, r]));
  const today = istToday();
  const dow = (parseD(today).getDay() + 6) % 7; // Monday = 0
  const monday = addDays(today, -dow - 7 * UI.week);
  const prevVal = (date, key) => { // previous available value before `date`
    const p = rows.filter((r) => r.date < date && r[key] != null).at(-1);
    return p?.[key];
  };
  const cell = (r, key) => {
    if (!r || r[key] == null) return [h("td", { class: "missing" }, "—"), h("td", { class: "missing" }, "")];
    return [h("td", {}, rupee(r[key])), h("td", {}, deltaEl(r[key], prevVal(r.date, key), { money: true, pct: false }))];
  };
  const body = [];
  for (let i = 0; i < 7; i++) {
    const d = addDays(monday, i);
    const r = by[d];
    const future = d > today;
    body.push(h("tr", { class: d === today ? "today" : "" },
      h("td", {}, parseD(d).toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short" })),
      ...(future ? [h("td", { class: "missing", colspan: 6 }, "upcoming")] : [...cell(r, "k22"), ...cell(r, "k24"), ...cell(r, "silver_g")])));
  }
  const wk = $("#week-table");
  wk.replaceChildren(
    h("div", { style: "margin-bottom:8px" }, seg([[1, "Last week"], [0, "This week"]], UI.week, (v) => { UI.week = v; renderWeek(rows); })),
    h("table", {}, h("thead", {}, h("tr", {}, ["Day", "22K", "Δ", "24K", "Δ", "Silver", "Δ"].map((c) => h("th", {}, c)))), h("tbody", {}, body)));
  // weekly summary
  const inWeek = rows.filter((r) => r.date >= monday && r.date <= addDays(monday, 6) && r.k22 != null);
  if (inWeek.length >= 2) {
    const first = inWeek[0], last = inWeek.at(-1);
    wk.append(h("p", { class: "small", style: "margin:10px 0 0" }, "22K over the week: ",
      deltaEl(last.k22, prevVal(first.date, "k22") ?? first.k22, { money: true }),
      h("span", { class: "muted" }, ` · high ${rupee(Math.max(...inWeek.map((r) => r.k22)))}, low ${rupee(Math.min(...inWeek.map((r) => r.k22)))}`)));
  }
}

// ------------------------------------------------------------------ indicators
function renderIndicators() {
  const fx = DATA.fx?.history?.length ? [{ id: "usdinr", group: "india us", name: "USD → INR (1 dollar in rupees)", unit: "₹",
    frequency: "Daily", source: DATA.fx.source, history: DATA.fx.history,
    explain: "Up = rupee weaker: imports, fuel, gold and foreign travel cost more; IT exporters gain." }] : [];
  const list = [...fx, ...(DATA.indicators || [])];
  $("#ind-filter").replaceChildren(seg([["all", "All"], ["us", "US & dollar"], ["india", "India"], ["global", "Global"]],
    UI.indGroup, (v) => { UI.indGroup = v; renderIndicators(); }));
  const wrap = $("#indicators"); wrap.replaceChildren();
  for (const ind of list) {
    if (UI.indGroup !== "all" && !ind.group.includes(UI.indGroup)) continue;
    const hs = (ind.history || []).slice(-130);
    const cur = hs.at(-1), prev = hs.at(-2);
    const monthAgo = hs.filter((x) => x.date <= addDays(cur?.date || istToday(), -30)).at(-1);
    const fmt = (v) => ind.unit === "₹" ? "₹" + num(v, 2) : ind.unit === "%" ? num(v, 2) + "%" : num(v, 2);
    const cv = h("canvas", { "data-key": "ind-" + ind.id, role: "img", "aria-label": ind.name + " trend" });
    wrap.append(h("div", { class: "card ind" },
      h("div", { class: "card-head" }, h("h3", {}, ind.name), h("span", { class: "muted small" }, ind.frequency)),
      h("div", { class: "value" }, cur ? fmt(cur.value) : "—"),
      h("div", { class: "meta" },
        h("span", {}, ind.unit === "%" ? deltaEl(cur?.value, prev?.value, { pct: false, unit: " pts" }) : deltaEl(cur?.value, prev?.value), " vs prev"),
        h("span", {}, "1M: ", ind.unit === "%" ? deltaEl(cur?.value, monthAgo?.value, { pct: false, unit: " pts" }) : deltaEl(cur?.value, monthAgo?.value))),
      h("div", { class: "chart-wrap sm" }, cv),
      h("div", { class: "meta" }, h("span", {}, cur ? `as of ${fmtD(cur.date, { day: "numeric", month: "short", year: "numeric" })}` : "no data"), h("span", {}, ind.source)),
      h("p", { class: "explain" }, ind.explain)));
    if (hs.length) drawChart(cv, lineConfig(hs.map((x) => fmtD(x.date, { day: "numeric", month: "short", year: "2-digit" })),
      [{ label: ind.name, data: hs.map((x) => x.value), borderColor: css("--series-1") }], { yFmt: fmt, small: true }));
  }
}

// ------------------------------------------------------------------ news
function newsList(items, { tags = false, limit = 8 } = {}) {
  if (!items?.length) return h("div", { class: "empty" }, "No headlines right now.");
  return h("ul", { class: "news" }, items.slice(0, limit).map((i) => h("li", {},
    h("a", { href: i.url, target: "_blank", rel: "noopener" }, i.title),
    h("div", { class: "meta" }, [i.source, ago(i.published)].filter(Boolean).join(" · ")),
    tags ? h("div", {}, ...(i.areas || []).map((a) => h("span", { class: "tag area" }, "📍 " + a)),
      ...(i.categories || []).map((c) => h("span", { class: "tag" }, c))) : null)));
}
function renderEconNews() {
  $("#econ-news").replaceChildren(...(DATA.econ || []).map((f) =>
    h("div", { class: "card" }, h("div", { class: "card-head" }, h("h3", {}, f.label)), newsList(f.items))));
}
function renderDevelopments() {
  const all = DATA.developments || [];
  const scoped = all.filter((d) => UI.devScope === "all" || d.scope === UI.devScope);
  const cats = {}; const areas = {};
  for (const d of scoped) {
    for (const c of d.categories) cats[c] = (cats[c] || 0) + 1;
    for (const a of d.areas) areas[a] = (areas[a] || 0) + 1;
  }
  const rank = (o, n) => Object.entries(o).sort((a, b) => b[1] - a[1]).slice(0, n);
  $("#dev-filters").replaceChildren(
    seg([["all", "All"], ["Chennai", "Chennai"], ["India", "Rest of India"]], UI.devScope,
      (v) => { UI.devScope = v; UI.devArea = null; renderDevelopments(); }),
    h("span", { class: "sep" }),
    h("button", { class: "chip", "aria-pressed": String(!UI.devCat), onclick: () => { UI.devCat = null; renderDevelopments(); } }, "All types"),
    ...rank(cats, 12).map(([c]) => h("button", { class: "chip", "aria-pressed": String(UI.devCat === c),
      onclick: () => { UI.devCat = UI.devCat === c ? null : c; renderDevelopments(); } }, c)),
    ...(UI.devArea ? [h("button", { class: "chip", "aria-pressed": "true", onclick: () => { UI.devArea = null; renderDevelopments(); } }, `📍 ${UI.devArea} ✕`)] : []));

  const catR = rank(cats, 9);
  chartCard($("#dev-cat-card"), { title: "What's being built", sub: "headlines by type · click a bar to filter",
    render: () => ({ config: barConfig(catR.map((x) => x[0]), catR.map((x) => x[1]), { label: "Headlines",
      onClick: (c) => { UI.devCat = UI.devCat === c ? null : c; renderDevelopments(); } }),
      table: { cols: ["Type", "Headlines"], rows: catR } }) });
  const areaR = rank(areas, 10);
  const areaCard = $("#dev-area-card");
  if (areaR.length) {
    chartCard(areaCard, { title: "Where in Chennai", sub: "areas named in headlines · click to filter",
      render: () => ({ config: barConfig(areaR.map((x) => x[0]), areaR.map((x) => x[1]), { label: "Headlines",
        onClick: (a) => { UI.devArea = UI.devArea === a ? null : a; renderDevelopments(); } }),
        table: { cols: ["Area", "Headlines"], rows: areaR } }) });
  } else {
    areaCard.replaceChildren(h("h3", {}, "Where in Chennai"), h("div", { class: "empty" }, "No Chennai localities named in the current headlines."));
  }
  const shown = scoped.filter((d) => (!UI.devCat || d.categories.includes(UI.devCat)) && (!UI.devArea || d.areas.includes(UI.devArea)));
  $("#dev-list").replaceWith(Object.assign(newsList(shown, { tags: true, limit: 40 }), { id: "dev-list" }));
  $("#dev-list").classList.add("dev");
}

// ------------------------------------------------------------------ war & politics
const avg = (a) => a.length ? a.reduce((s, x) => s + x, 0) / a.length : 0;
function hotStats(hs) {
  const tl = hs.timeline || [];
  const last7 = avg(tl.slice(-7).map((x) => x.value));
  const prev7 = avg(tl.slice(-14, -7).map((x) => x.value));
  return { last7, prev7, change: prev7 ? (last7 / prev7 - 1) * 100 : null };
}
function renderHotspots() {
  const hot = DATA.hotspots || [];
  const gdelt = hot.length && hot.every((x) => x.timeline_source === "GDELT");
  const metricLabel = gdelt ? "% of world news coverage (7-day avg)" : "headlines in last 24 h";
  const metric = (x) => gdelt ? hotStats(x).last7 : x.headlines_24h;
  const fmt = (v) => gdelt ? num(v, 3) + "%" : num(v, 0);
  const ranked = hot.slice().sort((a, b) => metric(b) - metric(a));

  chartCard($("#hot-rank-card"), { title: "Which conflicts dominate the news", sub: metricLabel + " · source: " + (gdelt ? "GDELT" : "Google News"),
    render: () => ({ config: barConfig(ranked.map((x) => x.name), ranked.map(metric), { label: "Coverage", fmt,
      onClick: (n) => toggleHot(hot.find((x) => x.name === n).id) }),
      table: { cols: ["Hotspot", metricLabel, "vs prior week"], rows: ranked.map((x) => {
        const c = hotStats(x).change; return [x.name, fmt(metric(x)), c == null ? "—" : (c > 0 ? "▲ " : "▼ ") + num(Math.abs(c), 0) + "%"]; }) } }) });

  // trend for up to 3 selected hotspots; colour follows the hotspot, not its rank
  if (!UI.hotSel) { UI.hotSel = ranked.slice(0, 3).map((x) => x.id); UI.hotSel.forEach((id, i) => UI.hotColor[id] = i + 1); }
  const sel = UI.hotSel.map((id) => hot.find((x) => x.id === id)).filter(Boolean);
  const dates = [...new Set(sel.flatMap((x) => (x.timeline || []).map((p) => p.date)))].sort();
  chartCard($("#hot-trend-card"), { title: "Coverage trend · last 30 days", sub: "pick up to 3 below or click a bar on the left",
    controls: [], render: () => ({
      legend: sel.map((x) => [x.name, css(`--series-${UI.hotColor[x.id]}`)]),
      config: lineConfig(dates.map((d) => fmtD(d)), sel.map((x) => {
        const m = Object.fromEntries((x.timeline || []).map((p) => [p.date, p.value]));
        return { label: x.name, data: dates.map((d) => m[d] ?? null), borderColor: css(`--series-${UI.hotColor[x.id]}`) };
      }), { yFmt: fmt }),
      table: { cols: ["Date", ...sel.map((x) => x.name)], rows: dates.slice().reverse().map((d) =>
        [fmtD(d), ...sel.map((x) => fmt((x.timeline || []).find((p) => p.date === d)?.value))]) } }) });

  $("#hotspots").replaceChildren(...ranked.map((x) => {
    const s = hotStats(x);
    const on = UI.hotSel.includes(x.id);
    return h("div", { class: "card" },
      h("div", { class: "card-head" }, h("div", {}, h("h3", {}, x.name), h("div", { class: "muted small" }, x.region)),
        h("button", { class: "chip", "aria-pressed": String(on), title: "Show in trend chart", onclick: () => toggleHot(x.id) }, on ? "In chart" : "+ Chart")),
      h("div", { class: "small" }, `${x.headlines_24h} headlines in 24 h`,
        s.change == null ? "" : h("span", { class: "muted" }, " · coverage "),
        s.change == null ? "" : h("span", { class: s.change > 0 ? "down" : "up", title: "Rising coverage usually means escalation" }, `${s.change > 0 ? "▲" : "▼"} ${num(Math.abs(s.change), 0)}% vs last week`)),
      newsList(x.items, { limit: 5 }));
  }));
}
function toggleHot(id) {
  const i = UI.hotSel.indexOf(id);
  if (i >= 0) { UI.hotSel.splice(i, 1); delete UI.hotColor[id]; }
  else {
    if (UI.hotSel.length >= 3) { delete UI.hotColor[UI.hotSel.shift()]; }
    const used = new Set(Object.values(UI.hotColor));
    UI.hotColor[id] = [1, 2, 3].find((c) => !used.has(c));
    UI.hotSel.push(id);
  }
  renderHotspots();
}
function renderPolitics() {
  $("#politics").replaceChildren(...(DATA.politics || []).map((f) =>
    h("div", { class: "card" }, h("div", { class: "card-head" }, h("h3", {}, f.label)), newsList(f.items))));
}

// ------------------------------------------------------------------ chrome
async function applyTheme(t) {
  if (t) document.documentElement.dataset.theme = t; else delete document.documentElement.dataset.theme;
  if (DATA) render(DATA);
}
document.addEventListener("DOMContentLoaded", async () => {
  applyTheme(await store.get("theme"));
  const tab = (await store.get("tab")) || "econ";
  const showTab = (t) => {
    document.querySelectorAll(".tab").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.tab === t)));
    $("#tab-econ").hidden = t !== "econ"; $("#tab-war").hidden = t !== "war";
    store.set("tab", t);
    if (DATA) render(DATA); // charts need visible canvases to size correctly
  };
  document.querySelectorAll(".tab").forEach((b) => b.addEventListener("click", () => showTab(b.dataset.tab)));
  showTab(tab);
  $("#theme").addEventListener("click", async () => {
    const dark = document.documentElement.dataset.theme === "dark" ||
      (!document.documentElement.dataset.theme && matchMedia("(prefers-color-scheme: dark)").matches);
    const t = dark ? "light" : "dark"; await store.set("theme", t); applyTheme(t);
  });
  $("#refresh").addEventListener("click", () => loadData(true));
  $("#settings-btn").addEventListener("click", async () => { $("#data-url").value = (await store.get("dataUrl")) || ""; $("#settings").showModal(); });
  $("#save-settings").addEventListener("click", async () => { await store.set("dataUrl", $("#data-url").value.trim()); loadData(true); });
  loadData();
});
