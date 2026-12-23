# Fanalyzer — Valorant Tactical Match Analyzer

Fanalyzer is a local web-based tactical analysis tool built for Valorant coaches and analysts. By extracting round-by-round telemetry from **Tracker.gg**, it automatically identifies man-advantage throws, clutch comebacks, opening death discipline, and trade efficiency across Attack and Defense halves.

## Key Features

- **Man-Advantage & Disadvantage Tracking:** Automatically flags rounds lost with a man advantage (`5v4`, `5v3`, `4v2` throws) and rounds won from a deficit (`4v5`, `3v5`, `2v5`, `1v5` comebacks).
- **Trade Efficiency & Phase Breakdown:** Measures whether every death was traded within 5 seconds across Early (`0–25s`), Mid (`25–65s`), and Late/Post-Plant phases.
- **Untraded Opening Deaths:** Highlights isolated First Blood losses to pinpoint early-round spacing or timing issues.
- **Clutch Performance (`1vX`):** Tracks individual `1vX` clutch wins, losses, and win percentage (`%W`).
- **Attack vs. Defense Split:** Breaks down round win rates, trade ratios, and discipline errors by side.
- **BO3 Multi-Match Support & Local Cache:** Analyze single maps or paste multiple links at once for a BO3 series; analyzed matches are cached locally for instant reload.

## Installation

1. Clone the repository:
   ```bash
   git clone [https://github.com/F4LD3X/Fanalyzer.git](https://github.com/F4LD3X/Fanalyzer.git)
   cd Fanalyzer
