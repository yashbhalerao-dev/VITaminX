# Installation guide

Needs Python 3.11 or newer and Git. No API key is needed: without one the app uses its offline rules engine.

## Local run (SQLite)

```bash
git clone https://github.com/yashbhalerao-dev/VITaminX.git
cd VITaminX
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
cd 01_Source_Code/Backend
pip install -r requirements.txt      # reads 06_Setup_Instructions/Requirements.txt
cp .env.example .env                 # optional
python manage.py migrate
python manage.py load_seed_data
python manage.py runserver
```

Open <http://localhost:8000/>. Health check: <http://localhost:8000/api/health/>.

## Demo accounts (never on a real system)

```bash
python manage.py create_demo_users --password 'choose-a-password'
python manage.py create_demo_cases
```

Citizens sign in at `/accounts/login/` (`citizen@nivaran.demo`), staff at `/officer/login/` (`officer.works@nivaran.demo`, `supervisor@nivaran.demo`).

## Docker (app and PostgreSQL)

From the repository root, copy `01_Source_Code/Backend/.env.example` to `01_Source_Code/Backend/.env`, set `DJANGO_SECRET_KEY`, then:

```bash
docker compose --env-file 01_Source_Code/Backend/.env -f 01_Source_Code/Other_Files/docker-compose.yml up --build
```

The image has not been built or run; test it before relying on it.

## Vercel

`vercel.json` stays at the repository root and points to `01_Source_Code/Backend/config/wsgi.py`. Leave the project's Root Directory as the repository root. Settings are listed in [Environment_Configuration.md](Environment_Configuration.md). This layout has not been deployed yet, so check a preview deployment first.

## Moving an existing local copy

If you ran the app before the folders moved, move your `.env` and `db.sqlite3` from the repository root into `01_Source_Code/Backend/`.

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest
```
