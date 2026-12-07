import app as app_module

from conftest import TEST_PASSWORD


def test_unauthenticated_api_request_returns_401(raw_client):
    resp = raw_client.get("/api/invoices")
    assert resp.status_code == 401


def test_unauthenticated_page_request_redirects_to_login(raw_client):
    resp = raw_client.get("/")
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]


def test_login_page_itself_is_reachable_unauthenticated(raw_client):
    resp = raw_client.get("/login")
    assert resp.status_code == 200


def test_login_with_correct_credentials_grants_access(raw_client):
    resp = raw_client.post(
        "/login", data={"username": app_module.APP_USERNAME, "password": TEST_PASSWORD}
    )
    assert resp.status_code == 302

    resp = raw_client.get("/api/invoices")
    assert resp.status_code == 200


def test_login_with_wrong_password_shows_error_and_stays_unauthenticated(raw_client):
    resp = raw_client.post(
        "/login", data={"username": app_module.APP_USERNAME, "password": "wrong-password"}
    )
    assert resp.status_code == 200
    assert "Nesprávné" in resp.get_data(as_text=True)

    resp = raw_client.get("/api/invoices")
    assert resp.status_code == 401


def test_logout_revokes_access(client):
    assert client.get("/api/invoices").status_code == 200
    client.post("/logout")
    assert client.get("/api/invoices").status_code == 401
