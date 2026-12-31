# VITaminX (Nivaran)

AI-assisted grievance redressal built with Django. Full documentation: [02_Documentation/README.md](02_Documentation/README.md).

## Deploy on Vercel with Neon

### 1. Environment variables (Vercel → Settings → Environment Variables, Production)

| Variable | Value |
| --- | --- |
| `DATABASE_URL` | Neon **pooled** string (host contains `-pooler`). Required: the app will not start on Vercel without it |
| `DIRECT_URL` | Neon **direct** string |
| `DJANGO_SECRET_KEY` | `python -c "import secrets; print(secrets.token_urlsafe(50))"` |
| `DJANGO_DEBUG` | `false` |
| `DJANGO_ALLOWED_HOSTS` | your host, e.g. `your-app.vercel.app` |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | `https://your-app.vercel.app` |
| `CRON_SECRET` | another random string |
| `NIVARAN_DEMO_MODE` | `false` for real users. While `true` and no SMS or SMTP is set, one-time codes are shown on screen |

Optional services (Gemini, Cloudinary, Twilio, SMTP, Langfuse) are listed in
[`.env.example`](01_Source_Code/Backend/.env.example).

### 2. Create the tables (once, and after every new migration)

Vercel does not run migrations, so run them from your computer:

```bash
cd 01_Source_Code/Backend
pip install -r requirements.txt
export DATABASE_URL="<pooled>" DIRECT_URL="<direct>"
python manage.py migrate                    # uses DIRECT_URL
python manage.py load_seed_data --if-empty  # reference data
python manage.py createsuperuser
```

### Keeping data from a local SQLite database

Do this **instead of** `load_seed_data`, into an empty Neon database. Back up `db.sqlite3` first.

```bash
cd 01_Source_Code/Backend
DATABASE_URL= DIRECT_URL= python manage.py migrate   # bring the SQLite schema up to date
DATABASE_URL= DIRECT_URL= python manage.py dumpdata --natural-foreign --natural-primary \
  -e contenttypes -e auth.permission -e sessions -o data.json
export DATABASE_URL="<direct>" DIRECT_URL="<direct>"
python manage.py migrate
python manage.py loaddata data.json
```

`data.json` holds personal data and password hashes: never commit it, and delete it afterwards.
An empty `DATABASE_URL` means SQLite, so these lines also override one set in `.env`.

### 3. Deploy and check

Import the repository in Vercel (framework: Other, Root Directory: repository root) and deploy.
Then open `/api/health/`: it should return `"status": "ok"` with non-zero `categories`.
Static files are served by WhiteNoise, so there is no build step. Officers sign in at `/officer/login/`,
administrators at `/accounts/admin-login/`.
