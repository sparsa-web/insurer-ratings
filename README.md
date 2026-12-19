# Insurer ratings watch

Static page of public insurer rating actions (AM Best, S&P, Fitch, Moody's), filings and catalysts.

- `data.json` holds the data; `build.py` renders `index.html` (no scripts, no external requests).
- Updated each weekday morning by a scheduled Claude run: it refreshes the source Sheet, rewrites `data.json`, runs `python3 build.py`, and pushes.
