# StudyFinder - Higher Studies and Scholarship Opportunity Finder

CSV-based postgraduate programme and scholarship finder built with Flask, SQLite, and Bootstrap 5. The interface includes responsive search, an interactive destination map, student profiles, saved application tracking, document uploads, and a browser-based opportunity comparison shortlist.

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
pytest -q
```

The `tests/` directory covers helpers, CSV seeding, browsing/search routes, authentication/profile validation, and application/document management using temporary SQLite databases and upload folders.

```text
$ pytest -q
163 passed, 1 warning in 17.14s
```

## Who edits what

| Person | Area |
|---|---|
| Haemanth | Login, profile, match score (`auth.py` and templates) |
| Atul | `data/opportunities.csv`, `seed.py`, home / search / detail pages |
| Kalai | Saved applications, documents (`applications.py`) |

The CSV rows marked SAMPLE DATA must be checked against the official websites before the final demo.

## Notes

- `python seed.py` deletes and recreates every table, so registered accounts are wiped. Back up `app.db` before reseeding. The app also applies small profile-column migrations when a student opens their profile.
- `static/app.js` handles live filters, the "/" search shortcut, password peek and submit spinners.
- The map needs internet (D3 and the world outline load from a CDN).
- Photos: drop files named like `university-of-edinburgh.jpg` into `static/img/universities/`, or paste an official-website photo URL into `data/university_images.json` (`"image"`). With neither, the site loads the Wikipedia lead photo, then a live preview of the official site, then shows the flag.
- The home globe uses the same D3 CDN as the map and falls back to hiding itself offline.
- Opportunity comparison stores up to three selections in this browser only; it does not add them to the student account.
- Replace the development `SECRET_KEY` with a private environment variable before deploying publicly.

## Compare opportunities

On the search results page, select **Compare** on two or three listings. The shortlist stays in the current browser while you browse other result pages. Choose **Compare now** to review each opportunity side by side, or **Clear** to start over. Comparison selections are stored in browser local storage and are not synced to an account or another device.
