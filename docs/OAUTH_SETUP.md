# OAuth Setup (Google & GitHub)

Project101 uses **django-allauth** for authentication. Social login credentials are configured in **Django Admin**, not in environment variables.

## 1. Configure the default Site

1. Go to **Django Admin** → **Sites** → **Sites**.
2. Edit the site with domain `example.com` (ID=1).
3. Set **Domain name** to your real domain, e.g. `localhost:8000` for local development or `yourdomain.com` for production.
4. Set **Display name** to e.g. `Project101`.
5. Save.

## 2. Add Google OAuth

1. In [Google Cloud Console](https://console.cloud.google.com/), create a project (or use existing).
2. Go to **APIs & Services** → **Credentials** → **Create credentials** → **OAuth client ID**.
3. Application type: **Web application**.
4. Add **Authorized redirect URIs**:
   - Local: `http://localhost:8000/accounts/google/login/callback/`
   - Production: `https://yourdomain.com/accounts/google/login/callback/`
5. Copy **Client ID** and **Client secret**.

In Django Admin:

1. Go to **Django Admin** → **Social application** → **Social applications** → **Add**.
2. **Provider**: Google.
3. **Name**: e.g. `Google`.
4. **Client id**: paste your Google Client ID.
5. **Secret key**: paste your Google Client secret.
6. **Sites**: move your site from “Available sites” to “Chosen sites”.
7. Save.

## 3. Add GitHub OAuth

1. In [GitHub Developer Settings](https://github.com/settings/developers), create a **New OAuth App**.
2. **Authorization callback URL**:
   - Local: `http://localhost:8000/accounts/github/login/callback/`
   - Production: `https://yourdomain.com/accounts/github/login/callback/`
3. Copy **Client ID** and generate a **Client secret**.

In Django Admin:

1. Go to **Django Admin** → **Social application** → **Social applications** → **Add**.
2. **Provider**: GitHub.
3. **Name**: e.g. `GitHub`.
4. **Client id**: paste your GitHub Client ID.
5. **Secret key**: paste your GitHub Client secret.
6. **Sites**: move your site to “Chosen sites”.
7. Save.

## URLs

- Login: `/accounts/login/`
- Sign up: `/accounts/signup/`
- Logout: POST to `/accounts/logout/`
- Google OAuth: `/accounts/google/login/`
- Google callback: `/accounts/google/login/callback/`
- GitHub OAuth: `/accounts/github/login/`
- GitHub callback: `/accounts/github/login/callback/`

## Security

- CSRF protection is enabled for all forms.
- Logout uses POST only (`ACCOUNT_LOGOUT_ON_GET = False`).
- Sessions are handled by Django’s session framework.
- Do not commit Client IDs or secrets; configure them in Admin (or via env and create `SocialApplication` in code).
