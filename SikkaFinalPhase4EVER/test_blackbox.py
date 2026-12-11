"""Black-box tests for the Metro System (Sikka) requirements (Phase 3).

The tests only use the web pages of the system (no access to the code
inside). The test IDs (TC-R1-01, ...) match the tables in the report.
EP  = equivalence partitioning, BVA = boundary value analysis.
"""
import base64, os, shutil, sqlite3
from datetime import date, timedelta
import pytest

os.environ.setdefault("SIKKA_DATA_KEY", base64.urlsafe_b64encode(os.urandom(32)).decode())
os.environ.setdefault("SIKKA_INDEX_KEY", base64.urlsafe_b64encode(os.urandom(32)).decode())
import main

TOMORROW = (date.today() + timedelta(days=1)).isoformat()


@pytest.fixture
def client(tmp_path):
    db = tmp_path / "sikka.db"
    shutil.copy("sikka.db", db)
    main.DB = str(db)
    main.init_db()
    main.app.config["TESTING"] = True
    c = main.app.test_client()
    c.db = str(db)
    return c


def login(c, user="Costumer", pw="costumer123"):
    return c.post("/login", data={"username": user, "password": pw}, follow_redirects=True)


def signup(c, **over):
    form = {"full_name": "Sara Ahmed", "email": "sara@test.sa", "username": "sara",
            "password": "secret1", "confirm": "secret1",
            "national_id": "1098765432", "phone": "0551234567"}
    form.update(over)
    return c.post("/signup", data=form, follow_redirects=True).get_data(as_text=True)


def book(c, seat="E1A", seat_class="economy", ptype="adult", pid=None, train=1, day=TOMORROW):
    if pid is None:
        pid = sqlite3.connect(c.db).execute("SELECT id FROM passengers ORDER BY id LIMIT 1").fetchone()[0]
    return c.post("/book", data={"passenger_id": pid, "train_id": train, "seat_no": seat,
                                 "seat_class": seat_class, "passenger_type": ptype,
                                 "travel_date": day}, follow_redirects=True).get_data(as_text=True)


def last_reservation(c):
    con = sqlite3.connect(c.db); con.row_factory = sqlite3.Row
    return con.execute("SELECT * FROM reservations ORDER BY id DESC LIMIT 1").fetchone()


# ---------------- R1: Create user accounts ----------------

def test_TC_R1_01_valid_signup(client):                       # EP valid class
    assert "Account created successfully" in signup(client)


def test_TC_R1_02_password_5_chars(client):                    # BVA min - 1
    page = signup(client, password="abc12", confirm="abc12")
    assert "at least 6 characters" in page


def test_TC_R1_03_password_6_chars(client):                    # BVA min
    assert "Account created successfully" in signup(client, password="abc123", confirm="abc123")


def test_TC_R1_04_national_id_9_digits(client):                # BVA length - 1
    assert "National ID must be 10 digits" in signup(client, national_id="109876543")


def test_TC_R1_05_national_id_starts_with_3(client):           # EP invalid class
    assert "National ID must be 10 digits" in signup(client, national_id="3098765432")


def test_TC_R1_06_login_wrong_password(client):                # EP invalid class
    page = login(client, pw="wrongpass").get_data(as_text=True)
    assert "Invalid credentials" in page


# ---------------- R2: Request and manage trip reservations ----------------

def test_TC_R2_01_book_free_seat(client):                      # EP valid class
    login(client)
    assert "Booking confirmed" in book(client)
    assert last_reservation(client)["status"] == "confirmed"


def test_TC_R2_02_book_taken_seat(client):                     # EP invalid class
    login(client)
    book(client)
    assert "Seat already taken" in book(client)


def test_TC_R2_03_book_without_seat(client):                   # EP invalid (missing input)
    login(client)
    assert "Please complete all fields" in book(client, seat="")


def test_TC_R2_04_cancel_own_reservation(client):              # EP valid class
    login(client)
    book(client)
    rid = last_reservation(client)["id"]
    page = client.post(f"/cancel/{rid}", follow_redirects=True).get_data(as_text=True)
    assert "Reservation cancelled" in page
    assert "Booking confirmed" in book(client)        # the seat is free again


# ---------------- R3: Discover available trips and routes ----------------

def test_TC_R3_01_search_existing_route(client):               # EP valid class
    login(client)
    page = client.post("/search", data={"from_city": "Riyadh", "to_city": "Jeddah",
                                        "travel_date": TOMORROW}).get_data(as_text=True)
    assert "SKK-101" in page


def test_TC_R3_02_search_last_scheduled_day(client):           # BVA: day 29 (last day)
    login(client)
    last = (date.today() + timedelta(days=29)).isoformat()
    page = client.post("/search", data={"from_city": "Riyadh", "to_city": "Jeddah",
                                        "travel_date": last}).get_data(as_text=True)
    assert "SKK-101" in page


def test_TC_R3_03_search_day_after_schedule(client):           # BVA: day 30 (last + 1)
    login(client)
    late = (date.today() + timedelta(days=30)).isoformat()
    page = client.post("/search", data={"from_city": "Riyadh", "to_city": "Jeddah",
                                        "travel_date": late}).get_data(as_text=True)
    assert "SKK-101" not in page


def test_TC_R3_04_dates_api_missing_city(client):              # EP invalid (missing input)
    login(client)
    assert client.get("/api/dates?from=Riyadh").get_json() == []


def test_TC_R3_05_dates_api_valid_route(client):               # EP valid class
    login(client)
    dates = client.get("/api/dates?from=Riyadh&to=Jeddah").get_json()
    assert len(dates) == 30 and dates[0] == date.today().isoformat()


# ---------------- R4: Process ride payments ----------------

def test_TC_R4_01_adult_economy_fare(client):                  # EP: adult
    login(client)
    book(client)
    assert last_reservation(client)["price_paid"] == 200.0


def test_TC_R4_02_child_economy_fare(client):                  # EP: child (50% off)
    login(client)
    book(client, ptype="child")
    assert last_reservation(client)["price_paid"] == 100.0


def test_TC_R4_03_adult_business_fare(client):                 # EP: business class
    login(client)
    book(client, seat="B1A", seat_class="business")
    assert last_reservation(client)["price_paid"] == 380.0


def test_TC_R4_04_unknown_passenger_type(client):              # EP invalid class
    login(client)
    book(client, ptype="senior")
    assert last_reservation(client)["price_paid"] == 200.0    # treated as adult


# ---------------- R5: Track trips using the user account ----------------

def test_TC_R5_01_customer_sees_own_booking(client):           # EP valid class
    login(client)
    book(client, seat="E2C")
    page = client.get("/reservations").get_data(as_text=True)
    assert "E2C" in page and "SKK-101" in page


def test_TC_R5_02_other_customer_cannot_cancel(client):        # EP invalid class
    login(client)
    book(client)
    rid = last_reservation(client)["id"]
    client.get("/logout")
    signup(client)
    login(client, "sara", "secret1")
    page = client.post(f"/cancel/{rid}", follow_redirects=True).get_data(as_text=True)
    assert "Access denied" in page
    assert last_reservation(client)["status"] == "confirmed"


def test_TC_R5_03_not_logged_in(client):                       # EP invalid class
    reply = client.get("/reservations")
    assert reply.status_code == 302 and "/login" in reply.headers["Location"]
