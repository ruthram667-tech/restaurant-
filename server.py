"""Jyruka Restaurant Backend Server (Python stdlib: http.server + sqlite3)."""

from __future__ import annotations

import json
import mimetypes
import random
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT_DIR = Path(__file__).resolve().parent
STATIC_DIR = ROOT_DIR / "static"
DB_PATH = ROOT_DIR / "jyruka.db"
INDEX_PATH = ROOT_DIR / "index.html"

SEED_DISHES = [
    ("veg-biryani", "Veg Biryani", "Biryani & Rice", 2, "Mint Cucumber Raita", "Fragrant basmati rice slow-cooked with garden vegetables, saffron, and whole spices.", "/static/dishes/veg-biryani.jpg"),
    ("chicken-biryani", "Chicken Biryani", "Biryani & Rice", 3, "Chilled Rose Lassi", "Aromatic dum-cooked basmati layered with spiced chicken, caramelized onions, and mint.", "/static/dishes/chicken-biryani.jpg"),
    ("mutton-biryani", "Mutton Biryani", "Biryani & Rice", 4, "Spiced Buttermilk", "Tender slow-braised mutton folded into saffron basmati with roasted cashews.", "/static/dishes/mutton-biryani.jpg"),
    ("keerai-rice", "Keerai Rice", "Biryani & Rice", 2, "Roasted Jeera Chaas", "Wholesome spinach-infused rice tempered with garlic, mustard seeds, and crunchy cashews.", "/static/dishes/keerai-rice.jpg"),
    ("chicken-gravy", "Chicken Gravy", "Curries", 3, "Butter Naan & Lime Soda", "Rich, slow-simmered South Indian chicken curry finished with fresh coriander.", "/static/dishes/chicken-gravy.jpg"),
    ("mutton-gravy", "Mutton Gravy", "Curries", 4, "Iced Tamarind Cooler", "Deeply spiced bone-in mutton simmered in roasted shallot and peppercorn masala.", "/static/dishes/mutton-gravy.jpg"),
    ("veg-fried-rice", "Veg Fried Rice", "Biryani & Rice", 2, "Ginger Mint Fizz", "Wok-tossed basmati rice with crisp beans, carrots, sweet peas, and spring onions.", "/static/dishes/veg-fried-rice.jpg"),
    ("chicken-fried-rice", "Chicken Fried Rice", "Biryani & Rice", 2, "Chilled Lemon Iced Tea", "Smoky wok-tossed rice with seared chicken strips, garden veggies, and toasted garlic.", "/static/dishes/chicken-fried-rice.jpg"),
    ("plain-rice", "Plain Rice", "Biryani & Rice", 1, "Rasam Shot", "Steamed fluffy white rice, the classic companion to every curry and sambar.", "/static/dishes/plain-rice.jpg"),
    ("sambar-rice", "Sambar Rice", "Biryani & Rice", 2, "Spiced Moru", "Comforting lentil-and-tamarind rice finished with curry leaves and ghee.", "/static/dishes/sambar-rice.jpg"),
    ("curd-rice", "Curd Rice", "Biryani & Rice", 1, "Nannari Sharbat", "Cool, creamy yogurt rice tempered with mustard seeds and studded with pomegranate.", "/static/dishes/curd-rice.jpg"),
    ("tomato-rice", "Tomato Rice", "Biryani & Rice", 3, "Sweet Mango Lassi", "Tangy spiced tomato rice cooked with curry leaves, cloves, and roasted peanuts.", "/static/dishes/tomato-rice.jpg"),
    ("masala-dosa", "Masala Dosa", "Tiffin & Dosas", 2, "Madras Filter Coffee", "Golden crisp crepe filled with spiced potato masala, served with sambar and chutneys.", "/static/dishes/masala-dosa.jpg"),
    ("plain-dosa", "Plain Dosa", "Tiffin & Dosas", 1, "Madras Filter Coffee", "Paper-thin, ghee-roasted fermented rice crepe with coconut chutney and sambar.", "/static/dishes/plain-dosa.jpg"),
    ("uthappam", "Uthappam", "Tiffin & Dosas", 2, "Masala Chai", "Thick, pillowy rice-lentil pancake topped with sweet onions, tomatoes, and herbs.", "/static/dishes/uthappam.jpg"),
    ("idly", "Idly", "Tiffin & Dosas", 1, "Madras Filter Coffee", "Steamed cloud-soft rice cakes served hot with trio chutneys and piping sambar.", "/static/dishes/idly.jpg"),
    ("vada", "Vada", "Tiffin & Dosas", 2, "Ginger Tea", "Crispy golden lentil doughnuts with a fluffy center, paired with coconut chutney.", "/static/dishes/vada.jpg"),
    ("pongal", "Pongal", "Tiffin & Dosas", 1, "Madras Filter Coffee", "Velvety ghee-kissed rice and moong dal tempered with black pepper, cumin, and cashews.", "/static/dishes/pongal.jpg"),
    ("chappathi", "Chappathi", "Tiffin & Dosas", 1, "Sweet Lassi", "Soft, blistered whole-wheat flatbreads cooked fresh on the iron tawa.", "/static/dishes/chappathi.jpg"),
    ("parotta", "Parotta", "Tiffin & Dosas", 1, "Sulaimani Black Tea", "Flaky, multi-layered griddled flatbread with crisp golden edges.", "/static/dishes/parotta.jpg"),
    ("paneer-butter-masala", "Paneer Butter Masala", "Curries", 2, "Mango Lassi", "Pillowy cottage cheese cubes in a velvety tomato-cashew cream sauce.", "/static/dishes/paneer-butter-masala.jpg"),
    ("paneer-tikka-masala", "Paneer Tikka Masala", "Curries", 3, "Mint Chaas", "Char-grilled spiced paneer simmered with bell peppers in smoky masala gravy.", "/static/dishes/paneer-tikka-masala.jpg"),
    ("mixed-veg-curry", "Mixed Vegetable Curry", "Curries", 2, "Fresh Lime Soda", "Seasonal vegetables cooked in a fragrant coconut and roasted-spice gravy.", "/static/dishes/mixed-veg-curry.jpg"),
    ("dal-tadka", "Dal Tadka", "Curries", 2, "Jeera Buttermilk", "Slow-simmered yellow lentils finished with sizzling garlic, cumin, and mustard tempering.", "/static/dishes/dal-tadka.jpg"),
    ("gobi-manchurian", "Gobi Manchurian", "Starters", 3, "Chilled Lychee Cooler", "Crispy cauliflower florets tossed in a tangy garlic-soy chili glaze.", "/static/dishes/gobi-manchurian.jpg"),
    ("french-fries", "French Fries", "Starters", 1, "Classic Cold Brew", "Golden, crisp-cut potato fries served hot with house tomato dip.", "/static/dishes/french-fries.jpg"),
    ("chilli-chicken", "Chilli Chicken", "Starters", 4, "Pineapple Ginger Fizz", "Wok-seared crispy chicken tossed with green chilies, bell peppers, and scallions.", "/static/dishes/chilli-chicken.jpg"),
    ("fish-fry", "Fish Fry", "Starters", 4, "Kokum Soda", "Pan-seared masala-crusted fish steak served on banana leaf with onion rings and lemon.", "/static/dishes/fish-fry.jpg"),
]


@contextmanager
def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Initialize SQLite tables and ensure all 28 menu dishes are seeded."""
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS dishes (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                category TEXT NOT NULL,
                spice INTEGER NOT NULL,
                pairing TEXT NOT NULL,
                notes TEXT NOT NULL,
                image TEXT NOT NULL DEFAULT '',
                likes_count INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS reservations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                booking_code TEXT NOT NULL UNIQUE,
                guest_name TEXT NOT NULL,
                booking_date TEXT NOT NULL,
                guests TEXT NOT NULL,
                dish_note TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS newsletter_subscribers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL
            );
            """
        )
        # Migrate older dishes table if 'image' column wasn't present
        cols = [r["name"] for r in conn.execute("PRAGMA table_info(dishes)").fetchall()]
        if "image" not in cols:
            conn.execute("ALTER TABLE dishes ADD COLUMN image TEXT NOT NULL DEFAULT ''")

        # Refresh seed dishes to match the 28-dish menu while preserving existing likes
        seed_ids = {row[0] for row in SEED_DISHES}
        existing_likes = {
            r["id"]: r["likes_count"]
            for r in conn.execute("SELECT id, likes_count FROM dishes").fetchall()
        }
        conn.execute("DELETE FROM dishes")
        for dish_id, title, cat, spice, pairing, notes, image in SEED_DISHES:
            conn.execute(
                """
                INSERT INTO dishes (id, title, category, spice, pairing, notes, image, likes_count)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (dish_id, title, cat, spice, pairing, notes, image, existing_likes.get(dish_id, 0)),
            )


def generate_booking_code(conn: sqlite3.Connection) -> str:
    for _ in range(25):
        code = f"JYR-{random.randint(100, 999)}"
        exists = conn.execute(
            "SELECT 1 FROM reservations WHERE booking_code = ?", (code,)
        ).fetchone()
        if not exists:
            return code
    return f"JYR-{random.randint(1000, 9999)}"


class JyrukaHandler(BaseHTTPRequestHandler):
    server_version = "JyrukaHTTP/1.0"

    def _send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict | None:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0 or length > 65536:
            return None
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
            return data if isinstance(data, dict) else None
        except json.JSONDecodeError:
            return None

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path in ("/", "/index.html"):
            if not INDEX_PATH.exists():
                self.send_error(HTTPStatus.NOT_FOUND, "index.html not found")
                return
            data = INDEX_PATH.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        if path.startswith("/static/"):
            rel = path[len("/static/"):]
            target = (STATIC_DIR / rel).resolve()
            if not str(target).startswith(str(STATIC_DIR.resolve())) or not target.is_file():
                self.send_error(HTTPStatus.NOT_FOUND, "File not found")
                return
            mime, _ = mimetypes.guess_type(str(target))
            data = target.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", mime or "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "public, max-age=3600")
            self.end_headers()
            self.wfile.write(data)
            return

        if path == "/api/health":
            self._send_json(HTTPStatus.OK, {"ok": True, "kitchen": "open"})
            return

        if path == "/api/dishes":
            with get_conn() as conn:
                rows = conn.execute(
                    "SELECT id, title, category, spice, pairing, notes, image, likes_count FROM dishes"
                ).fetchall()
            self._send_json(HTTPStatus.OK, {"dishes": [dict(r) for r in rows]})
            return

        if path == "/api/reservations":
            qs = parse_qs(parsed.query)
            code = (qs.get("code") or [""])[0].strip().upper()
            with get_conn() as conn:
                if code:
                    row = conn.execute(
                        "SELECT booking_code, guest_name, booking_date, guests, dish_note, created_at "
                        "FROM reservations WHERE booking_code = ?",
                        (code,),
                    ).fetchone()
                    if not row:
                        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Reservation not found."})
                        return
                    self._send_json(HTTPStatus.OK, {"reservation": dict(row)})
                    return

                rows = conn.execute(
                    "SELECT booking_code, guest_name, booking_date, guests, dish_note, created_at "
                    "FROM reservations ORDER BY id DESC LIMIT 20"
                ).fetchall()
            self._send_json(HTTPStatus.OK, {"reservations": [dict(r) for r in rows]})
            return

        self.send_error(HTTPStatus.NOT_FOUND, "Not found")

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path.startswith("/api/dishes/") and path.endswith("/like"):
            dish_id = path[len("/api/dishes/") : -len("/like")].strip("/")
            data = self._read_json() or {}
            delta = -1 if data.get("action") == "unlike" else 1
            with get_conn() as conn:
                row = conn.execute(
                    "SELECT likes_count FROM dishes WHERE id = ?", (dish_id,)
                ).fetchone()
                if not row:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "Dish not found."})
                    return
                new_count = max(0, int(row["likes_count"]) + delta)
                conn.execute(
                    "UPDATE dishes SET likes_count = ? WHERE id = ?",
                    (new_count, dish_id),
                )
            self._send_json(HTTPStatus.OK, {"id": dish_id, "likes_count": new_count})
            return

        if path == "/api/reservations":
            data = self._read_json()
            if not data:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid JSON body."})
                return

            guest_name = str(data.get("guest_name", "")).strip()
            booking_date = str(data.get("booking_date", "")).strip()
            guests = str(data.get("guests", "2 guests")).strip() or "2 guests"
            dish_note = str(data.get("dish_note", "")).strip()[:200]

            if not guest_name or not booking_date:
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"error": "Please enter both your name and a reservation date."},
                )
                return

            now_iso = datetime.now(timezone.utc).isoformat()
            with get_conn() as conn:
                code = generate_booking_code(conn)
                conn.execute(
                    """
                    INSERT INTO reservations (booking_code, guest_name, booking_date, guests, dish_note, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (code, guest_name, booking_date, guests, dish_note, now_iso),
                )

            self._send_json(
                HTTPStatus.CREATED,
                {
                    "reservation": {
                        "booking_code": code,
                        "guest_name": guest_name,
                        "booking_date": booking_date,
                        "guests": guests,
                        "dish_note": dish_note,
                        "created_at": now_iso,
                    }
                },
            )
            return

        if path == "/api/newsletter":
            data = self._read_json()
            if not data:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid JSON body."})
                return

            name = str(data.get("name", "")).strip()
            email = str(data.get("email", "")).strip().lower()
            if not name or not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"error": "Please enter a valid first name and email address."},
                )
                return

            now_iso = datetime.now(timezone.utc).isoformat()
            with get_conn() as conn:
                existing = conn.execute(
                    "SELECT id FROM newsletter_subscribers WHERE email = ?", (email,)
                ).fetchone()
                if existing:
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            "status": "already_subscribed",
                            "message": f"You’re already on the list, {name}! Watch {email} for our next supper club.",
                        },
                    )
                    return

                conn.execute(
                    "INSERT INTO newsletter_subscribers (name, email, created_at) VALUES (?, ?, ?)",
                    (name, email, now_iso),
                )

            self._send_json(
                HTTPStatus.CREATED,
                {
                    "status": "subscribed",
                    "message": f"You’re on the list, {name}! Watch {email} for our next supper club.",
                },
            )
            return

        self.send_error(HTTPStatus.NOT_FOUND, "Not found")


def run(host: str = "127.0.0.1", port: int = 8080) -> None:
    init_db()
    server = ThreadingHTTPServer((host, port), JyrukaHandler)
    print(f"Jyruka server running at http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down Jyruka server.")
        server.server_close()


if __name__ == "__main__":
    run()
