"""White-box tests for security.py (Phase 3).

Each test follows one independent path of the control flow graph
of a function. The path IDs (P1, P2, ...) match the report.
"""
import base64, os, sqlite3
import pytest

os.environ.setdefault("SIKKA_DATA_KEY", base64.urlsafe_b64encode(os.urandom(32)).decode())
os.environ.setdefault("SIKKA_INDEX_KEY", base64.urlsafe_b64encode(os.urandom(32)).decode())
import security


def new_key():
    return base64.urlsafe_b64encode(os.urandom(32)).decode()


# ---------- _load_key()  V(G) = 3 ----------

def test_load_key_P1_key_not_set(monkeypatch):
    monkeypatch.delenv("SIKKA_DATA_KEY", raising=False)
    with pytest.raises(RuntimeError, match="is not set"):
        security._load_key("SIKKA_DATA_KEY")


def test_load_key_P2_wrong_length(monkeypatch):
    short = base64.urlsafe_b64encode(os.urandom(16)).decode()
    monkeypatch.setenv("SIKKA_DATA_KEY", short)
    with pytest.raises(RuntimeError, match="32-byte"):
        security._load_key("SIKKA_DATA_KEY")


def test_load_key_P3_valid_key(monkeypatch):
    key = os.urandom(32)
    monkeypatch.setenv("SIKKA_DATA_KEY", base64.urlsafe_b64encode(key).decode())
    assert security._load_key("SIKKA_DATA_KEY") == key


# ---------- encrypt()  V(G) = 3 ----------

def test_encrypt_P1_empty_value():
    assert security.encrypt("") == ""
    assert security.encrypt(None) is None


def test_encrypt_P2_already_encrypted():
    once = security.encrypt("1023456781")
    assert security.encrypt(once) == once


def test_encrypt_P3_plain_value():
    result = security.encrypt("1023456781")
    assert result.startswith("enc:")
    assert "1023456781" not in result


# ---------- decrypt()  V(G) = 3 ----------

def test_decrypt_P1_empty_value():
    assert security.decrypt("") == ""
    assert security.decrypt(None) is None


def test_decrypt_P2_old_plain_value():
    assert security.decrypt("0512345601") == "0512345601"


def test_decrypt_P3_encrypted_value():
    stored = security.encrypt("mohammed.otaibi@sikka.sa")
    assert security.decrypt(stored) == "mohammed.otaibi@sikka.sa"


# ---------- encrypt_existing_rows()  V(G) = 4 ----------

@pytest.fixture
def db():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE passengers (id INTEGER PRIMARY KEY, national_id TEXT, "
                 "email TEXT, phone TEXT, nid_hash TEXT)")
    yield conn
    conn.close()


def test_migrate_P1_no_tables(db, monkeypatch):
    monkeypatch.setattr(security, "PROTECTED", {})
    security.encrypt_existing_rows(db)          # loop body never runs
    assert db.total_changes == 0


def test_migrate_P2_table_with_no_rows(db, monkeypatch):
    monkeypatch.setattr(security, "PROTECTED", {"passengers": ("national_id", "email", "phone")})
    security.encrypt_existing_rows(db)
    assert db.execute("SELECT COUNT(*) FROM passengers").fetchone()[0] == 0
    assert db.total_changes == 0


def test_migrate_P3_row_already_encrypted(db, monkeypatch):
    monkeypatch.setattr(security, "PROTECTED", {"passengers": ("national_id", "email", "phone")})
    enc = [security.encrypt(v) for v in ("1023456781", "a@sikka.sa", "0512345601")]
    db.execute("INSERT INTO passengers VALUES (1, ?, ?, ?, 'old')", enc)
    before = db.total_changes
    security.encrypt_existing_rows(db)
    row = db.execute("SELECT * FROM passengers WHERE id=1").fetchone()
    assert db.total_changes == before          # no UPDATE was run
    assert row["national_id"] == enc[0] and row["nid_hash"] == "old"


def test_migrate_P4_plain_row_is_encrypted(db, monkeypatch):
    monkeypatch.setattr(security, "PROTECTED", {"passengers": ("national_id", "email", "phone")})
    db.execute("INSERT INTO passengers VALUES (1, '1023456781', 'a@sikka.sa', '0512345601', NULL)")
    security.encrypt_existing_rows(db)
    row = db.execute("SELECT * FROM passengers WHERE id=1").fetchone()
    assert all(row[f].startswith("enc:") for f in ("national_id", "email", "phone"))
    assert security.decrypt(row["national_id"]) == "1023456781"
    assert row["nid_hash"] == security.blind_index("1023456781")
