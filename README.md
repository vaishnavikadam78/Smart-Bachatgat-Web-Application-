# Smart Bachat Gat

Smart Bachat Gat is a group-savings and lending application. Its frontend is a
React single-page application, and its API and business logic run on Django
with Django REST Framework. PostgreSQL stores application data.

## Architecture

- **Frontend:** React, React Router, Axios, and Vite (`src/`, `public/`).
- **API:** Django REST Framework apps are split by domain:
  - `core/` contains shared models, authentication, API helpers, and health
    endpoints.
  - `accounts/` handles authentication, registration, and user profiles.
  - `groups/` handles groups, members, meetings, and schemes.
  - `finance/` handles deposits, loans, repayments, and payments.
  - `operations/` handles dashboards, notifications, reports, and admin tools.
- **Project configuration:** Django settings, URL routing, and WSGI/ASGI
  entrypoints in `config/`.
- **Database:** PostgreSQL, configured in `config/settings.py`; credentials
  are loaded from `.env`. Existing application tables are represented by
  unmanaged models (`managed = False`); migrations do not create or alter them.

## Prerequisites

- Python 3.12 or newer
- PostgreSQL
- Node.js 20 or newer and npm

## Local setup

### 1. Configure the environment

Create a local `.env` from the safe template and update the database password
and Django secret key:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

The default PostgreSQL database settings are database `django_bachatgat_db`,
user `postgres`, host `localhost`, and port `5432`. Create that database and
ensure the user has access to it before running migrations.

### 2. Install backend dependencies and migrate

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

The API is served at `http://localhost:8000`; the health endpoint is
`http://localhost:8000/health`.

### 3. Install and run the frontend

In a second terminal:

```powershell
npm install
npm run dev
```

Vite serves the frontend at `http://localhost:5173`. Set `VITE_API_URL` in
`.env` to the Django API URL if it differs from the default.

## Checks and tests

```powershell
python manage.py check
python manage.py test
npm run lint
npm run build
```

Keep `.env` and other local secrets out of version control. `.env.example`
contains placeholders only.

# 1. Create PostgreSQL database and load table schema

createdb -U postgres django_bachatgat_db
psql -U postgres -d django_bachatgat_db -f schema.sql

# 2. Record Django migrations and start server

python manage.py migrate --fake
python manage.py runserver
