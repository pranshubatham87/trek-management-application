# BS backend

## Setup

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
py app.py
```

The API runs on `http://localhost:8000`.

Run Redis before using caching, JWT revocation, or background tasks. In separate
terminals from the `backend` directory, start the Celery worker and scheduler:

```powershell
celery -A celery_.celery_config.celery worker --loglevel=info --pool=solo
celery -A celery_.celery_config.celery beat --loglevel=info
```

The worker sends password-reset and upcoming-trek reminder emails and generates
monthly HTML reports. Configure the `MAIL_*` settings in `.env` to enable email.
The demo payment flow updates booking status only; it does not charge a payment
method.

- `POST /api/register` validates the request and creates a user.
- `POST /api/login` validates credentials and sets HttpOnly access and refresh cookies.
- `POST /api/refresh` exchanges the refresh cookie for a new access cookie.
- `GET /api/me` reads the access cookie and returns the current user.
- `POST /api/logout` clears both JWT cookies.
- JWT IDs are stored in Redis when revoked; logout revokes the current access and refresh tokens, and refresh rotation revokes the previous refresh token.
- `GET /api/public/statistics` returns public aggregate metrics with no personal data.
- Trekker history CSV exports are queued as jobs and expose owner-checked status and download endpoints under `/user/bookings/export`.

The frontend must send requests with credentials. JWTs are deliberately not stored in
`localStorage`; JavaScript-readable token storage makes token theft through XSS much
easier. In production, set `JWT_COOKIE_SECURE=True`, use HTTPS, enable JWT cookie CSRF
protection, and restrict CORS to the real frontend origin.
