# Fanalyzer — Valorant Tactical Match Analyzer

**Fanalyzer** is a local web-based tactical analytics tool built for Valorant coaches, analysts, and competitive teams. By extracting round-by-round telemetry from **Tracker.gg** and **vlr.gg**, it automatically evaluates trade discipline, man-advantage throws, clutch conversions, and side-by-side performance across Attack and Defense halves.

---

## Key Features

- **Tracker.gg & vlr.gg Support (v2.1):** Paste Tracker.gg match links/UUIDs or `vlr.gg` match URLs. For `vlr.gg`, Fanalyzer fetches kill timings from the 2D Replay (`tab=logs`) view and combines them with overview stats (`K/D/A`, `ACS`, `ADR`, `KAST`), storing each map separately while grouping series in the local archive.
- **Flexible Team Selection:** Analyze from the perspective of a player name, team name, team tag (e.g., `FUT`), or explicitly select either team after loading a match.
- **Attack vs. Defense Half Breakdown:** Compares round win rates, man-advantage throws, disadvantage comebacks, and untraded opening deaths separately for Attack and Defense sides.
- **Man-Advantage & Disadvantage Tracking:** Automatically flags rounds lost from a numerical advantage (`5v4`, `5v3`, `4v2` throws) and rounds won from a deficit (`4v5`, `3v5`, `2v5`, `1v5` comebacks).
- **5-Second Trade Efficiency & Phase Analysis:** Evaluates whether every death was traded within 5 seconds across Early (`0–25s`), Mid (`25–65s`), and Late/Post-Plant phases, excluding post-round deaths after spike detonation or defusal (`Bomb`/`Spike` weapons and 45s spike timer).
- **Untraded Opening Deaths:** Pinpoints isolated First Blood losses to highlight early-round spacing and timing errors.
- **Individual Clutch Metrics (`1vX`):** Tracks `1vX` clutch wins, losses, and win percentages (`%W`) per player.
- **Interactive Dashboard & VOD Filtering:** Includes Chart.js visual breakdowns, sticky player table columns, local match archiving, multi-link / BO3 series navigation, and one-click round filtering (*All*, *Mistakes Only*, *Throw & Clutch*).

---

## Tech Stack

- **Backend:** Python 3, FastAPI, Uvicorn, Jinja2, python-multipart
- **Data Extraction:** Playwright (persistent Chromium context for Tracker.gg API interception) & httpx (`vlr.gg` HTML/log parsing)
- **Frontend:** Tailwind CSS, Chart.js, Vanilla JavaScript
- **Testing:** Python `unittest`

---

## Project Structure

```text
Fanalyzer/
├── app/
│   ├── main.py             # FastAPI routes, series navigation & local cache orchestration
│   ├── scraper.py          # Playwright browser session & Tracker.gg API interceptor
│   ├── vlr.py              # vlr.gg scraper & Tracker-compatible data converter
│   ├── analyzer.py         # Core tactical metrics, trade window, spike & side logic
│   └── templates/
│       └── index.html      # Dark-mode dashboard UI & Chart.js visualizations
├── tests/
│   └── test_analyzer.py    # Unit tests for tactical analysis edge cases
├── cached_matches/         # Local JSON archive of analyzed matches (gitignored)
├── browser_session/        # Persistent Playwright session cookies (gitignored)
├── requirements.txt        # Python dependencies
└── README.md
```

---

## Setup & Usage

1. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   playwright install chromium
   ```

2. **Run the server:**
   ```bash
   uvicorn app.main:app --reload
   ```

3. **Open the dashboard:**
   Navigate to `http://127.0.0.1:8000`, enter a target player or team tag, paste one or more **Tracker.gg** or **vlr.gg** match links (one per line), and click analyze.

4. **Run tests:**
   ```bash
   python -m unittest discover tests
   ```
