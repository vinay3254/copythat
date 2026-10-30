import json
import threading
import urllib.error
import urllib.request
from datetime import date
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from cse.auth import (
    AuthStore,
    AuthUser,
    get_github_auth_url,
    get_google_auth_url,
    get_session_id_from_headers,
)
from cse.calibrate import Combiner
from cse.config import Settings
from cse.connectors.mock import MockConnector
from cse.heuristic import HeuristicDecider
from cse.jev import FakeJev, ResilientDecider
from cse.llm import FakeLLM
from cse.web import WebApp, make_handler
from tests.test_pipeline import cite_all, make_jev


class _Healthy(FakeJev):
    disabled = False
    last_failed = False


def test_auth_store_lifecycle(tmp_path):
    store = AuthStore(tmp_path / "auth.db")
    user = AuthUser(id="google:123", name="Alice", email="alice@example.com", provider="google")
    session_id = store.create_session(user, ttl_seconds=3600)
    assert session_id

    fetched = store.get_user_by_session(session_id)
    assert fetched is not None
    assert fetched.id == "google:123"
    assert fetched.name == "Alice"
    assert fetched.email == "alice@example.com"
    assert fetched.provider == "google"

    store.delete_session(session_id)
    assert store.get_user_by_session(session_id) is None


def test_auth_store_expiration(tmp_path):
    store = AuthStore(tmp_path / "auth.db")
    user = AuthUser(id="github:456", name="Bob", email="bob@example.com", provider="github")
    session_id = store.create_session(user, ttl_seconds=-10)  # already expired
    assert store.get_user_by_session(session_id) is None


def test_oauth_url_generation():
    google_url = get_google_auth_url("g-client-123", "http://localhost/callback", "st123")
    assert "https://accounts.google.com/o/oauth2/v2/auth" in google_url
    assert "client_id=g-client-123" in google_url
    assert "state=st123" in google_url

    github_url = get_github_auth_url("gh-client-456", "http://localhost/callback", "st456")
    assert "https://github.com/login/oauth/authorize" in github_url
    assert "client_id=gh-client-456" in github_url
    assert "state=st456" in github_url


def test_get_session_id_from_headers():
    assert get_session_id_from_headers({"Authorization": "Bearer my-token-123"}) == "my-token-123"
    assert get_session_id_from_headers({"X-CopyThat-Session": "hdr-token-456"}) == "hdr-token-456"
    assert get_session_id_from_headers({"Cookie": "foo=bar; cse_session=cookie-token-789; baz=qux"}) == "cookie-token-789"
    assert get_session_id_from_headers({}) is None


@pytest.fixture
def auth_server(tmp_path):
    s = Settings(
        google_client_id="mock-google-id",
        google_client_secret="mock-google-secret",
        github_client_id="mock-github-id",
        github_client_secret="mock-github-secret",
        auth_required=True,
    )
    s.trace_dir = tmp_path / "traces"
    s.report_dir = tmp_path
    app = WebApp(
        s,
        MockConnector(),
        Combiner(),
        make_decider=lambda: ResilientDecider(_Healthy(make_jev().rules), HeuristicDecider()),
        make_llm=lambda: FakeLLM(cite_all),
        today=date(2026, 10, 30),
    )
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app, tmp_path))
    (tmp_path / "index.html").write_text("<html>ok</html>")
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


def test_auth_http_gate_and_dev_login(auth_server):
    # 1. Config endpoint is public
    with urllib.request.urlopen(f"{auth_server}/api/auth/config") as r:
        config = json.loads(r.read())
        assert config["google_enabled"] is True
        assert config["github_enabled"] is True
        assert config["auth_required"] is True

    # 2. Check user returns not authenticated
    with urllib.request.urlopen(f"{auth_server}/api/auth/user") as r:
        user_state = json.loads(r.read())
        assert user_state["authenticated"] is False

    # 3. Protected endpoint returns 401
    with pytest.raises(urllib.error.HTTPError) as exc_info:
        urllib.request.urlopen(f"{auth_server}/api/meta")
    assert exc_info.value.code == 401

    # 4. Dev login creates session
    req = urllib.request.Request(
        f"{auth_server}/api/auth/dev-login",
        data=json.dumps({"name": "Test Tester", "email": "test@example.com"}).encode(),
        headers={"Content-Type": "application/json"},
    )
    cookie = None
    with urllib.request.urlopen(req) as r:
        res = json.loads(r.read())
        assert res["authenticated"] is True
        assert res["user"]["name"] == "Test Tester"
        cookie = r.headers.get("Set-Cookie")
        assert "cse_session=" in cookie

    session_cookie = cookie.split(";")[0]

    # 5. Protected endpoint now succeeds with session cookie
    auth_req = urllib.request.Request(
        f"{auth_server}/api/meta",
        headers={"Cookie": session_cookie},
    )
    with urllib.request.urlopen(auth_req) as r:
        assert r.status == 200

    # 6. /api/auth/user returns logged in user
    user_req = urllib.request.Request(
        f"{auth_server}/api/auth/user",
        headers={"Cookie": session_cookie},
    )
    with urllib.request.urlopen(user_req) as r:
        user_state = json.loads(r.read())
        assert user_state["authenticated"] is True
        assert user_state["user"]["email"] == "test@example.com"

    # 7. Logout clears session
    logout_req = urllib.request.Request(
        f"{auth_server}/api/auth/logout",
        data=b"{}",
        headers={"Content-Type": "application/json", "Cookie": session_cookie},
    )
    with urllib.request.urlopen(logout_req) as r:
        assert r.status == 200

    # 8. Protected endpoint returns 401 again
    with pytest.raises(urllib.error.HTTPError) as exc_info:
        urllib.request.urlopen(auth_req)
    assert exc_info.value.code == 401


def test_device_identity_bootstraps_login_without_exposing_workspace(auth_server):
    with urllib.request.urlopen(f'{auth_server}/api/remote/whoami') as response:
        identity = json.loads(response.read())
        assert identity['local'] is True
        assert identity['device'] == 'laptop'
    for endpoint in ('/api/meta', '/api/sessions', '/api/mcp/sources'):
        with pytest.raises(urllib.error.HTTPError) as error:
            urllib.request.urlopen(auth_server + endpoint)
        assert error.value.code == 401
    request = urllib.request.Request(auth_server + '/api/remote/whoami', headers={'X-Forwarded-For':'203.0.113.42'})
    with pytest.raises(urllib.error.HTTPError) as error:
        urllib.request.urlopen(request)
    assert error.value.code == 401
