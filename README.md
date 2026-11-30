# Morning Brief — Chennai & World

A Chrome **new-tab dashboard**. Every time you open a new tab you see:

**Economy tab**
- **Chennai gold (22K, 24K) & silver**: today vs yesterday, a Mon–Sun table with daily changes, and trend charts (7D–6M) next to the international spot price
- **The dollar & markets**: USD→INR, US inflation, Fed rate, 10-year yield, dollar index, S&P 500, Nasdaq (tech/AI), US unemployment, Brent oil, Nifty, Sensex, India inflation. Each one has a chart and a one-line note on why it matters
- **Economy news**: the US economy and the dollar, AI & tech, India markets, gold & silver
- **Developments in Chennai & India**: metro, roads, malls, hospitals, IT parks, housing. Charts show developments by type and by Chennai area; click a bar to filter

**War & Politics tab**
- **Conflict hotspots**: how much of world news coverage each conflict gets (GDELT), a 30-day trend, and the latest headlines
- **Politics & diplomacy**: world, US and India

Every chart has a **Table** button. There's also a dark/light toggle.

## How it works

```
GitHub Actions (4× a day) ──► collector/collect.py ──► data/latest.json + data/history/*.json (committed to repo)
                                                              │
Chrome new tab (extension/) ◄── raw.githubusercontent.com ────┘
```
The collector runs on GitHub's servers, so **history keeps building even on days your laptop is off**.
Run times (IST): 05:45, 10:15, 14:45, 20:45. The 10:15 run captures the day's Chennai board rate.

## Setup (about 10 minutes, once)

1. **Create a public repo** on GitHub (e.g. `morning-brief`) and push this folder to it.
   It must be public so the extension can read `data/latest.json` without a token. It only contains public market data.
2. In the repo, open **Settings → Actions → General → Workflow permissions** and select **Read and write permissions**.
3. Open the **Actions** tab, select **Collect morning brief data**, then **Run workflow**. Wait about 3 minutes.
   Check that `data/latest.json` now exists in the repo.
4. **Install the extension in Chrome:** go to `chrome://extensions`, turn on **Developer mode**, click **Load unpacked**, and pick the `extension/` folder.
5. Open a new tab, click **⚙**, and paste:
   `https://raw.githubusercontent.com/<your-github-username>/morning-brief/main/data/latest.json`

Until step 5 is done, the dashboard shows clearly-labelled **sample data**.

## Good to know

- **Gold/silver rates are scraped** from GoodReturns, LiveChennai and BankBazaar, tried in that order. The scraper checks each value against the international spot price and the 24K/22K ratio, so it rejects wrong numbers instead of showing them. If a site changes its layout, the dashboard shows "1 source had trouble…" with the details.
- Rates **exclude GST (3%) and making charges**, as published on jewellers' boards.
- **Inflation figures are monthly.** Every card shows its "as of" date. India CPI (OECD series via FRED) can lag by a few months.
- **War coverage** is a measure of attention (share of global news), not casualties or territory.
- GitHub pauses scheduled workflows in repos with no activity for 60 days. The bot's own data commits normally keep it active. If it ever stops, click **Enable workflow** on the Actions tab.
- Not financial advice.

## Developing

```bash
python -m unittest discover -s collector/tests -v   # parser tests (offline)
python collector/collect.py                          # full run (needs internet)
python tools/make_sample.py                          # regenerate extension/sample-data.json
```
Feeds, Chennai areas, development categories and hotspots are plain lists near the top of `collector/collect.py`. Add your own (e.g. your locality) and push.
