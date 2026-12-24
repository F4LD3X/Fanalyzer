# Fanalyzer — Valorant Tactical Match Analyzer

**Fanalyzer** is a local web-based tactical analytics tool built for Valorant coaches, analysts, and competitive teams. By extracting round-by-round telemetry from **Tracker.gg**, it automatically evaluates trade discipline, man-advantage throws, clutch conversions, and side-by-side performance across Attack and Defense halves.

---

## Key Features

- **Attack vs. Defense Half Breakdown:** Compares round win rates, man-advantage throws, disadvantage comebacks, and untraded opening deaths separately for Attack and Defense sides.
- **Man-Advantage & Disadvantage Tracking:** Automatically flags rounds lost from a numerical advantage (`5v4`, `5v3`, `4v2` throws) and rounds won from a deficit (`4v5`, `3v5`, `2v5`, `1v5` comebacks).
- **5-Second Trade Efficiency & Phase Analysis:** Evaluates whether every death was traded within 5 seconds across Early (`0–25s`), Mid (`25–65s`), and Late/Post-Plant phases.
- **Untraded Opening Deaths:** Pinpoints isolated First Blood losses to highlight early-round spacing and timing errors.
- **Individual Clutch Metrics (`1vX`):** Tracks `1vX` clutch wins, losses, and win percentages (`%W`) per player.
- **Interactive Dashboard & VOD Filtering (v2.1):** Includes Chart.js visual breakdowns, sticky player table columns, local match archiving, BO3 multi-link input, and one-click round filtering (*All*, *Mistakes Only*, *Throw & Clutch*).

---

## Tech Stack

- **Backend:** Python 3, FastAPI, Uvicorn, Jinja2
- **Data Extraction:** Playwright (Persistent Chromium context for Tracker.gg API interception)
- **Frontend:** Tailwind CSS, Chart.js, Vanilla JavaScript

---

## Project Structure

```text
Fanalyzer/
├── app/
│   ├── main.py             # FastAPI routes and local cache orchestration
│   ├── scraper.py          # Playwright browser session & Tracker API interceptor
│   ├── analyzer.py         # Core tactical metrics, trade window & side logic
│   └── templates/
│       └── index.html      # Dark-mode dashboard UI & Chart.js visualizations
├── cached_matches/         # Local JSON archive of analyzed matches (gitignored)
├── browser_session/        # Persistent Playwright session cookies (gitignored)
└── README.md
