# Smart College Management System

## Run locally on Windows

Open the extracted project folder in VS Code. In its terminal run:

```powershell
python -m pip install -r requirements.txt
python backend/app.py
```

Open http://127.0.0.1:5000 in your browser (not Live Server or a direct HTML file).

- `frontend/index.html`: original user interface with API-backed forms; only theme preference is stored in localStorage.
- `backend/app.py`: Flask REST API.
- `database/schema.sql`: SQLite tables, views, indexes and sample records.
- `database/college.db`: prebuilt SQLite database; recreated from the schema if missing when Flask starts.

All edits go through Flask to SQLite. Reset DB replaces all existing records with the sample data. Back up college.db before resetting. This ZIP contains fresh sample records, not an existing database from your computer. Internet access is needed for the original CDN assets (Tailwind, Chart.js, icons and fonts).

Local educational demo only: the original backend has no authentication/authorization and enables debug mode. Do not expose it publicly or use real student records without appropriate security and privacy safeguards.
