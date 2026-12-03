def login(client, email, password='password123'):
    return client.post('/api/login', json={
        'email': email,
        'password': password,
    })


def test_login_sets_http_only_cookies_without_returning_tokens(client, users):
    response = login(client, 'trekker@example.com')

    assert response.status_code == 200
    assert 'access_token' not in response.get_json()
    set_cookies = response.headers.getlist('Set-Cookie')
    assert any('access_token=' in cookie for cookie in set_cookies)
    assert any('refresh_token=' in cookie for cookie in set_cookies)
    assert all('HttpOnly' in cookie for cookie in set_cookies)


def test_invalid_login_does_not_authenticate(client, users):
    response = login(client, 'trekker@example.com', 'wrong-password')

    assert response.status_code == 401
    assert 'access_token' not in response.get_json()


def test_admin_route_rejects_trekker(client, users):
    login(client, 'trekker@example.com')

    response = client.get('/admin/get-admin-dash-data')

    assert response.status_code == 403


def test_admin_route_accepts_admin(client, users):
    login(client, 'admin@example.com')

    response = client.get('/admin/get-admin-dash-data')

    assert response.status_code == 200


def test_duplicate_registration_is_rejected(client):
    registration = {
        'username': 'new-user',
        'fullname': 'New User',
        'email': 'new-user@example.com',
        'password': 'password123',
        'contact_no': '4444444444',
        'role': 'trekker',
    }

    assert client.post('/api/register', json=registration).status_code == 201
    duplicate = client.post('/api/register', json=registration)

    assert duplicate.status_code == 409
    assert duplicate.get_json()['message'] == 'User already exists.'


def test_logout_does_not_claim_success_when_revocation_store_fails(client, users, monkeypatch):
    assert login(client, 'trekker@example.com').status_code == 200
    monkeypatch.setattr('routes.auth_routes.revoke_token', lambda _claims: False)

    response = client.post('/api/logout')

    assert response.status_code == 503
    assert response.get_json()['error'] == 'dependency_unavailable'


def test_refresh_reports_state_store_unavailable(client, users, monkeypatch):
    assert login(client, 'trekker@example.com').status_code == 200
    monkeypatch.setattr('routes.auth_routes.consume_refresh_token', lambda _claims: None)

    response = client.post('/api/refresh')

    assert response.status_code == 503
    assert response.get_json()['error'] == 'dependency_unavailable'
