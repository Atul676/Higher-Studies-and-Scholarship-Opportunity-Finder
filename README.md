# StudyFinder - Higher Studies and Scholarship Opportunity Finder

Static, CSV-based postgraduate programme and scholarship finder (Flask + SQLite + Bootstrap 5, custom rounded design system, see `DESIGN_SYSTEM.md`).

## Run it

```bash
python -m venv venv
venv\Scripts\activate            # Windows
source venv/bin/activate         # Mac/Linux
pip install -r requirements.txt
python seed.py                   # creates app.db from data/opportunities.csv
python app.py                    # open http://127.0.0.1:5000
```

## Testing

Install dependencies and run tests locally:

```bash
pip install -r requirements.txt
pytest
```

The `tests/` directory covers helpers, CSV seeding, browsing/search routes, authentication/profile validation, and application/document management using temporary SQLite databases and upload folders.

```text
$ pytest
151 passed, 1 warning in 12.27s
```

## Who edits what

| Person | Area |
|---|---|
| Haemanth | Login, profile, match score (`auth.py` and templates) |
| Atul | `data/opportunities.csv`, `seed.py`, home / search / detail pages |
| Kalai | Saved applications, documents (`applications.py`) |

The CSV rows marked SAMPLE DATA must be checked against the official websites before the final demo.

## Notes

- `python seed.py` deletes and recreates every table, so registered accounts are wiped. Run it after pulling a schema change (e.g. the new `target_country` column).
- `static/app.js` handles live filters, the "/" search shortcut, password peek and submit spinners.
- The map needs internet (D3 and the world outline load from a CDN).
- Photos: drop files named like `university-of-edinburgh.jpg` into `static/img/universities/`, or paste an official-website photo URL into `data/university_images.json` (`"image"`). With neither, the site loads the Wikipedia lead photo, then a live preview of the official site, then shows the flag.
- The home globe uses the same D3 CDN as the map and falls back to hiding itself offline.
