# StudyFinder — Postgraduate Opportunities

A Flask and SQLite app for finding postgraduate programmes, scholarships, and funded research positions. This contribution covers opportunity discovery, search, listing details, and destination maps. Account/profile and application/document features are separate teammate modules.

## Run locally

```bash
python -m venv venv
```

Activate the environment, then install dependencies and start the app:

```powershell
venv\Scripts\activate            # Windows
```

```bash
source venv/bin/activate           # macOS / Linux
pip install -r requirements.txt
python seed.py
python app.py
```

Then open `http://127.0.0.1:5000`. `python seed.py` rebuilds the database tables and reloads `data/opportunities.csv`, clearing local account, application, and document records.

## Opportunity discovery module

- **Opportunity catalogue:** Manage programme, scholarship, and research listings in `data/opportunities.csv`; `seed.py` loads them into SQLite.
- **Search and filters:** Find opportunities by keyword, degree level, country, subject, funding type, and deadline.
- **Listing details:** Review institution, study destination, eligibility, funding, deadlines, and official application links.
- **Destination exploration:** Use the interactive globe and map to discover countries represented in the catalogue.

## Authentication and student login module

- **Account access:** Register, sign in, and sign out of a personal student account.
- **Academic profile:** Save current degree, field of study, marks, IELTS score, citizenship, and target study country.
- **Privacy:** Passwords are stored as hashes, and profile pages require an authenticated session.

## Application tracking and document upload

- **Saved opportunities:** Save a listing from search or its detail page and review it under “My applications”.
- **Application progress:** Set a status—Interested, Preparing, Submitted, Accepted, or Rejected—and add notes.
- **Deadline overview:** Filter applications by status and review upcoming deadlines in date order.
- **Document library:** Upload, download, and remove a resume, transcript, recommendation letter, or statement of purpose. PDF, DOC, DOCX, PNG, and JPG files up to 5 MB are supported.
- **Application attachments:** Attach or detach documents from an application; each student’s records remain private to their account.
