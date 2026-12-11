"""Non-functional tests for Sikka (Phase 3): performance, reliability and security.

These run in GitHub Actions together with the functional tests.
"""
import base64, os, shutil, sqlite3, time
from statistics import mean
import pytest

os.environ.setdefault("SIKKA_DATA_KEY", base64.urlsafe_b64encode(os.urandom(32)).decode())
os.environ.setdefault("SIKKA_INDEX_KEY", base64.urlsafe_b64encode(os.urandom(32)).decode())
import main

PAGES = ["/home", "/dashboard", "/search", "/api/dates?from=Riyadh&to=Jeddah", "/book?train_id=1",
         "/trains", "/passengers", "/reservations", "/reports", "/about", "/help"]


@pytest.fixture
def admin(tmp_path):
    db = tmp_path / "sikka.db"
    shutil.copy("sikka.db", db)
    main.DB = str(db)
    main.init_db()
    main.app.config["TESTING"] = True
    c = main.app.test_client()
    c.post("/login", data={"username": "addmin", "password": "admin123"})
    c.db = str(db)
    return c


def timed_get(c, url):
    start = time.perf_counter()
    reply = c.get(url)
    return reply.status_code, (time.perf_counter() - start) * 1000


# ---------- Performance ----------

def test_NF_01_average_response_time_under_500ms(admin):
    """Every page should answer in less than 500 ms on average (10 calls each)."""
    slow = {}
    for url in PAGES:
        times = [timed_get(admin, url)[1] for _ in range(10)]
        if mean(times) >= 500:
            slow[url] = round(mean(times), 1)
    assert slow == {}, f"slow pages: {slow}"


def test_NF_02_no_single_request_over_2_seconds(admin):
    worst = max(timed_get(admin, url)[1] for url in PAGES for _ in range(3))
    assert worst < 2000


# ---------- Reliability (same idea as Phase 2) ----------

def test_NF_03_200_requests_without_failure(admin):
    """200 requests over the main pages: POFOD must be 0."""
    failed = sum(1 for i in range(200) if timed_get(admin, PAGES[i % len(PAGES)])[0] != 200)
    pofod = failed / 200
    assert pofod == 0


# ---------- Security ----------

def test_NF_04_session_cookie_is_protected(tmp_path):
    db = tmp_path / "sikka.db"
    shutil.copy("sikka.db", db)
    main.DB = str(db)
    main.init_db()
    c = main.app.test_client()
    reply = c.post("/login", data={"username": "addmin", "password": "admin123"})
    cookie = reply.headers.get("Set-Cookie", "")
    assert "HttpOnly" in cookie and "SameSite=Lax" in cookie


def test_NF_05_passwords_are_not_stored_as_plain_text(admin):
    rows = sqlite3.connect(admin.db).execute("SELECT password FROM users").fetchall()
    assert all(len(p) == 64 for (p,) in rows)          # SHA-256 hex, not the real password
    assert ("admin123",) not in rows


def test_NF_06_private_pages_need_login():
    """About and Help are public on purpose; every other page must ask for login."""
    c = main.app.test_client()
    for url in [p for p in PAGES if p not in ("/about", "/help")]:
        reply = c.get(url)
        assert reply.status_code == 302 and "/login" in reply.headers["Location"], url
