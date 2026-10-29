# BS backend

## Setup

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install flask-jwt-extended flask-cors
py app.py
```

The API runs on `http://localhost:8000`.

- `POST /api/register` validates the request and creates a user.
- `POST /api/login` validates credentials and sets HttpOnly access and refresh cookies.
- `POST /api/refresh` exchanges the refresh cookie for a new access cookie.
- `GET /api/me` reads the access cookie and returns the current user.
- `POST /api/logout` clears both JWT cookies.
- JWT IDs are stored in Redis when revoked; logout revokes the current access and refresh tokens, and refresh rotation revokes the previous refresh token.

The frontend must send requests with credentials. JWTs are deliberately not stored in
`localStorage`; JavaScript-readable token storage makes token theft through XSS much
easier. In production, set `JWT_COOKIE_SECURE=True`, use HTTPS, enable JWT cookie CSRF
protection, and restrict CORS to the real frontend origin.
