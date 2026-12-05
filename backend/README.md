# Backend – PAYROLL-DZ

## Local setup (Windows PowerShell)

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Set a unique `SECRET_KEY` in `.env` before use. For production, use a randomly generated secret of at least 32 characters and set `APP_ENV=production`.

## Database

SQLite is the default for local development. Apply schema migrations from this directory:

```powershell
alembic upgrade head
```

## First administrator

Create the first superuser interactively; the password is entered through a hidden prompt and is stored only as an Argon2 hash:

```powershell
python scripts/bootstrap_admin.py
```

The bootstrap command seeds standard permissions and the `hr_admin` / `hr_reader` roles. It refuses to overwrite an existing username. Do not expose the bootstrap script as a public API endpoint.

## Run

```powershell
uvicorn app.main:app --reload
```

API documentation: `http://127.0.0.1:8000/docs`.

## Authentication and authorization

- `POST /api/v1/auth/token`: OAuth2 password flow; send form fields `username` and `password`.
- `GET /api/v1/auth/me`: current account and effective permissions.
- `GET /api/v1/hr/employees`: list employees in the caller's organization.
- `POST /api/v1/hr/employees`: create an employee (requires `hr:write`).
- `PATCH /api/v1/hr/employees/{id}`: update an employee (requires `hr:write`).
- `POST /api/v1/admin/users`: create a user (requires `users:manage`).
- `GET /api/v1/admin/roles`: list roles (requires `users:manage`).
- `PUT /api/v1/admin/users/{id}/roles`: replace a user's role assignments (requires `users:manage`).

HR read endpoints require `hr:read`; write endpoints require both `hr:read` and `hr:write`. HR requests are restricted to the authenticated user's organization. Superusers bypass role and organization restrictions.

The initial administrator is a superuser. Standard HR roles do not receive user-administration privileges. Keep the administrator account credentials private and rotate them through a controlled administrative procedure.

## Security status

Passwords use Argon2 hashing. Access tokens are signed JWTs with a configurable expiry. The default development secret is not suitable for production; application startup rejects it when `APP_ENV=production`. Configure HTTPS, secure deployment secrets, backups, rate limiting, audit logging and operational monitoring before internet exposure. This is an early security foundation, not a completed security certification.
