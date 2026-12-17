"""A supplied setup check. Write feature tests of your own for the final project."""
import sqlite3
from fastapi.testclient import TestClient
from app import create_app
from bs4 import BeautifulSoup

def posts(page):
    soup = BeautifulSoup(page.text, "html.parser")
    return [item.get_text() for item in soup.select("#post")]

def content(page):
    soup = BeautifulSoup(page.text, "html.parser")
    return [item.get_text() for item in soup.select("#post_content")]

def authors(page):
    soup = BeautifulSoup(page.text, "html.parser")
    return [item.get_text() for item in soup.select("#author")]


def test_separate_database(tmp_path):
    path = tmp_path / "test.db"
    app = create_app(path)
    with TestClient(app) as client:
        assert client.get("/health").json() == {"status": "ready"}
        with sqlite3.connect(path) as db:
            tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type = 'table';")}
            assert {"users", "messages"} <= tables


def test_create_login_post(tmp_path):
    path = tmp_path / "test.db"
    app = create_app(path)
    with TestClient(app) as client:
        client.post("/create_user", data={"username": 'Wirt', "password": "for_sara42", "confirm": "for_sara42"})
        token = client.cookies.get('session')
        assert token is None
        client.post("/login", data={"username": 'Wirt', "password": "for_sara42"})
        token = client.cookies.get('session')
        assert token is not None
        client.post("/create_message", data={"message": "Fear the beast."})
        print(posts(client.get("/")))
    assert "\nWirt\nFear the beast.\n" in posts(client.get("/"))
    assert "Fear the beast." in content(client.get("/"))
    assert "Wirt" in authors(client.get("/"))


def test_incorrect_password(tmp_path):
    path = tmp_path / "test.db"
    app = create_app(path)
    with TestClient(app) as client:
        client.post("/create_user", data={"username": 'Wirt', "password": "for_sara42", "confirm": "for_sara42"})
        client.post("/login", data={"username": 'Wirt', "password": "42for_sara"})
        token = client.cookies.get('session')
        assert token is None
        client.post("/create_message", data={"message": "Fear the beast."})
    assert "\nWirt\nFear the beast.\n" not in posts(client.get("/"))
    assert "Fear the beast." not in content(client.get("/"))
    assert "Wirt" not in authors(client.get("/"))


def test_SQL_injection(tmp_path):
    path = tmp_path / "test.db"
    app = create_app(path)
    with TestClient(app) as client:
        client.post("/create_user", data={"username": 'Wirt', "password": "for_sara42", "confirm": "for_sara42"})
        client.post("/login", data={"username": 'Wirt', "password": "' OR '1'='1"})
        token = client.cookies.get('session')
        assert token is None
        client.post("/create_message", data={"message": "Fear the beast."})
    assert ["\nWirt\nFear the beast.\n"] not in posts(client.get("/"))
    assert ["Fear the beast."] not in content(client.get("/"))
    assert ["Wirt"] not in authors(client.get("/"))
