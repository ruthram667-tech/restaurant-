"""Jyruka Restaurant Backend Server (Python stdlib: http.server + sqlite3)."""

from __future__ import annotations

import json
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
DB_PATH = ROOT_DIR / "jyruka.db"
INDEX_PATH = ROOT_DIR / "index.html"

SEED_DISHES = [
    (
        "jollof",
        "Smoky Party Jollof",
        "Smoky",
        3,
        "Chilled Hibiscus & Ginger Zobo",
        "Cooked over high heat in a seasoned cast-iron pot so the bottom caramelizes into prized smoky grains, folded with roasted plum tomatoes and scotch bonnet.",
    ),
    (
        "suya",
        "Suya Chicken Tacos",
        "Spicy",
        4,
        "Tamarind Lime Fizz",
        "Char-grilled chicken dusted in house-ground kuli-kuli peanut spice, ginger, and cayenne, finished with warm flatbread and herb crema.",
    ),
    (
        "stew",
        "One-Pot Peanut Stew",
        "Comfort",
        2,
        "Spiced Pineapple Tepache",
        "Rich roasted peanut and tomato broth simmered with sweet potatoes, crispy spiced chicken fry, and fragrant curry leaves.",
    ),
    (
        "pancakes",
        "Mango Coconut Pancakes",
        "Sweet",
        1,
        "Iced Cardamom Cold Brew",
        "Griddle-crisped coconut milk pancakes stacked high with caramelized mango compote, toasted coconut flakes, and fresh lime zest.",
    ),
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
    """Initialize SQLite tables and seed menu dishes if empty."""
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
        for row in SEED_DISHES:
            conn.execute(
                """
                INSERT OR IGNORE INTO dishes (id, title, category, spice, pairing, notes)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                row,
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

        if path == "/api/health":
            self._send_json(HTTPStatus.OK, {"ok": True, "kitchen": "open"})
            return

        if path == "/api/dishes":
            with get_conn() as conn:
                rows = conn.execute(
                    "SELECT id, title, category, spice, pairing, notes, likes_count FROM dishes"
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
