# StudyFinder — Postgraduate Opportunities

A Flask and SQLite app for finding postgraduate programmes, scholarships, and funded research positions. This contribution covers opportunity discovery, search, listing details, and destination maps. Account/profile and application/document features are separate teammate modules.

## Run locally

```powershell
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python seed.py
python app.py
```

Then open `http://127.0.0.1:5000`. `python seed.py` rebuilds the opportunity table from `data/opportunities.csv`.

## Opportunity discovery module

- Catalogue and seed logic: `data/opportunities.csv`, `seed.py`, `schema.sql`
- Home, search, details, and destination pages: `app.py`, `templates/`
- Map, globe, listing covers, and styles: `static/`

Check sample listings against official sources before presenting them as verified.

## Application tracking and document upload

Students can keep track of the opportunities they plan to apply for.

- Save an opportunity from the search results or its detail page. Saved opportunities appear under "My applications".
- Give each application a status (Interested, Preparing, Submitted, Accepted or Rejected) and keep notes such as requirements and reminders.
- Filter applications by status and see deadlines, with the nearest deadline first.
- Upload documents such as a resume, transcript, recommendation letter or statement of purpose (PDF, DOC, DOCX, PNG or JPG, up to 5 MB), download them later, and attach them to the right applications.
- Each student can see and change only their own applications and documents.
