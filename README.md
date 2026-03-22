# Project101 – Minimal Django App

A minimal Django web application with a base template and basic navigation.

## Project structure

```
Project101 app/
├── manage.py                 # Django CLI
├── requirements.txt          # Django dependency
├── README.md
├── project101/               # Project config
│   ├── __init__.py
│   ├── settings.py           # Django settings (SQLite, templates, apps)
│   ├── urls.py               # Root URL config
│   ├── wsgi.py
│   └── asgi.py
├── projects/                 # App: projects
│   ├── __init__.py
│   ├── apps.py
│   ├── models.py
│   ├── views.py              # index, project_list
│   ├── urls.py               # /, /projects/
│   ├── admin.py
│   └── templates/
│       └── projects/
│           └── project_list.html
├── templates/                # Global templates
│   ├── base.html             # Base layout (header + content, nav)
│   ├── home.html             # Home page
│   └── registration/
│       └── login.html        # Login form (Django auth)
└── db.sqlite3                # Created after migrate
```

## Setup and run

1. **Create a virtual environment (recommended):**
   ```bash
   python -m venv venv
   venv\Scripts\activate
   ```

2. **Install Django:**
   ```bash
   pip install -r requirements.txt
   ```

3. **Apply migrations and run the server:**
   ```bash
   python manage.py migrate
   python manage.py runserver
   ```

4. Open **http://127.0.0.1:8000/** in your browser.

## Navigation

- **Projects** – `/projects/` (placeholder list page)
- **Login** – `/accounts/login/` (Django auth; create a user with `python manage.py createsuperuser`)
- **Logout** – visible when logged in; logs out and redirects home

## Tech

- **Django** (latest stable)
- **SQLite** (default database)
- **Templates**: `templates/` + app `templates/`; base layout in `base.html`.
