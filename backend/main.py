import os
import re
import html
import json
import hmac
import hashlib
import secrets
import sqlite3
from pathlib import Path
from datetime import datetime, timedelta, timezone
from typing import List

import httpx
from fastapi import FastAPI, HTTPException, Response, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"
DB_PATH = ROOT / "f1_users.db"
SESSION_COOKIE = "f1_session"
SESSION_DAYS = 30

app = FastAPI(title="F1 Racing Selector")

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with db() as conn:
        conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            nickname TEXT NOT NULL UNIQUE COLLATE NOCASE,
            email TEXT NOT NULL UNIQUE COLLATE NOCASE,
            password_hash TEXT NOT NULL,
            favorite_driver TEXT DEFAULT '',
            favorite_team TEXT DEFAULT '',
            created_at TEXT NOT NULL
        )""")
        conn.execute("""
        CREATE TABLE IF NOT EXISTS sessions (
            token_hash TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            expires_at TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )""")
        conn.execute("""
        CREATE TABLE IF NOT EXISTS submissions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            pilot TEXT NOT NULL,
            tracks_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )""")

init_db()

def now_iso():
    return datetime.now(timezone.utc).isoformat()

def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    derived = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 310000)
    return salt.hex() + "$" + derived.hex()

def verify_password(password: str, stored: str) -> bool:
    try:
        salt_hex, hash_hex = stored.split("$", 1)
        derived = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), 310000)
        return hmac.compare_digest(derived.hex(), hash_hex)
    except Exception:
        return False

def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()

def public_user(row):
    return {
        "id": row["id"],
        "name": row["name"],
        "nickname": row["nickname"],
        "email": row["email"],
        "favorite_driver": row["favorite_driver"] or "",
        "favorite_team": row["favorite_team"] or "",
        "created_at": row["created_at"],
    }

def current_user(request: Request):
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    with db() as conn:
        row = conn.execute("""
            SELECT users.* FROM sessions
            JOIN users ON users.id = sessions.user_id
            WHERE sessions.token_hash = ? AND sessions.expires_at > ?
        """, (token_digest(token), now_iso())).fetchone()
    return row

def create_session(response: Response, user_id: int):
    token = secrets.token_urlsafe(40)
    expires = datetime.now(timezone.utc) + timedelta(days=SESSION_DAYS)
    with db() as conn:
        conn.execute(
            "INSERT INTO sessions(token_hash,user_id,expires_at) VALUES(?,?,?)",
            (token_digest(token), user_id, expires.isoformat())
        )
    response.set_cookie(
        SESSION_COOKIE, token, httponly=True, secure=os.getenv("COOKIE_SECURE", "false").lower() == "true",
        samesite="lax", max_age=SESSION_DAYS * 86400, path="/"
    )

class RegisterData(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    nickname: str = Field(min_length=3, max_length=24)
    email: str = Field(min_length=5, max_length=120)
    password: str = Field(min_length=8, max_length=128)

class LoginData(BaseModel):
    login: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=128)

class ProfileData(BaseModel):
    favorite_driver: str = Field(default="", max_length=80)
    favorite_team: str = Field(default="", max_length=80)

class Submission(BaseModel):
    name: str = Field(max_length=80)
    nickname: str = Field(max_length=40)
    pilot: str = Field(max_length=80)
    tracks: List[str]

@app.get("/health")
async def health():
    return {"status": "ok"}

@app.post("/api/register")
async def register(data: RegisterData, response: Response):
    name = data.name.strip()
    nickname = data.nickname.strip()
    email = data.email.strip().lower()
    if not name or not re.fullmatch(r"[A-Za-zА-Яа-яЁё0-9_-]{3,24}", nickname):
        raise HTTPException(400, "Ник: 3–24 символа, буквы, цифры, _ или -")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(400, "Проверь адрес электронной почты")
    with db() as conn:
        exists = conn.execute(
            "SELECT id FROM users WHERE nickname=? OR email=?", (nickname, email)
        ).fetchone()
        if exists:
            raise HTTPException(409, "Такой никнейм или email уже зарегистрирован")
        cur = conn.execute("""
            INSERT INTO users(name,nickname,email,password_hash,created_at)
            VALUES(?,?,?,?,?)
        """, (name, nickname, email, hash_password(data.password), now_iso()))
        user_id = cur.lastrowid
        row = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    create_session(response, user_id)
    return {"ok": True, "user": public_user(row)}

@app.post("/api/login")
async def login(data: LoginData, response: Response):
    login_value = data.login.strip()
    with db() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE email=? COLLATE NOCASE OR nickname=? COLLATE NOCASE",
            (login_value, login_value)
        ).fetchone()
    if not row or not verify_password(data.password, row["password_hash"]):
        raise HTTPException(401, "Неверный email/никнейм или пароль")
    create_session(response, row["id"])
    return {"ok": True, "user": public_user(row)}

@app.post("/api/logout")
async def logout(request: Request, response: Response):
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        with db() as conn:
            conn.execute("DELETE FROM sessions WHERE token_hash=?", (token_digest(token),))
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"ok": True}

@app.get("/api/me")
async def me(request: Request):
    row = current_user(request)
    if not row:
        raise HTTPException(401, "Требуется вход")
    return {"user": public_user(row)}

@app.put("/api/profile")
async def update_profile(data: ProfileData, request: Request):
    row = current_user(request)
    if not row:
        raise HTTPException(401, "Требуется вход")
    with db() as conn:
        conn.execute(
            "UPDATE users SET favorite_driver=?, favorite_team=? WHERE id=?",
            (data.favorite_driver.strip(), data.favorite_team.strip(), row["id"])
        )
        updated = conn.execute("SELECT * FROM users WHERE id=?", (row["id"],)).fetchone()
    return {"ok": True, "user": public_user(updated)}

@app.get("/api/history")
async def history(request: Request):
    row = current_user(request)
    if not row:
        raise HTTPException(401, "Требуется вход")
    with db() as conn:
        records = conn.execute(
            "SELECT pilot,tracks_json,created_at FROM submissions WHERE user_id=? ORDER BY id DESC LIMIT 10",
            (row["id"],)
        ).fetchall()
    return {"items": [
        {"pilot": r["pilot"], "tracks": json.loads(r["tracks_json"]), "created_at": r["created_at"]}
        for r in records
    ]}

@app.post("/api/submit")
async def submit(data: Submission, request: Request):
    user = current_user(request)
    if not user:
        raise HTTPException(401, "Сначала войди в аккаунт")
    if len(data.tracks) != 3 or len(set(data.tracks)) != 3:
        raise HTTPException(400, "Нужно выбрать ровно 3 разные трассы")

    with db() as conn:
        conn.execute(
            "INSERT INTO submissions(user_id,pilot,tracks_json,created_at) VALUES(?,?,?,?)",
            (user["id"], data.pilot, json.dumps(data.tracks, ensure_ascii=False), now_iso())
        )

    token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID")
    if token and chat_id:
        safe = lambda value: html.escape(str(value))
        tracks = "\n".join("• " + safe(track) for track in data.tracks)
        message = (
            "🏎️ <b>НОВАЯ ЗАЯВКА F1</b>\n\n"
            f"👤 Имя: {safe(data.name)}\n"
            f"🎮 Ник: {safe(data.nickname)}\n"
            f"🏁 Пилот: {safe(data.pilot)}\n\n"
            f"🗺️ <b>Трассы:</b>\n{tracks}"
        )
        url = f"https://api.telegram.org/bot{token}/sendMessage"
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                result = await client.post(url, json={"chat_id": chat_id, "text": message, "parse_mode": "HTML"})
                result.raise_for_status()
                if not result.json().get("ok"):
                    raise RuntimeError("Telegram rejected message")
        except Exception:
            # Submission remains saved in the account history even if Telegram is unavailable.
            raise HTTPException(502, "Заявка сохранена в истории, но Telegram не принял сообщение")
    return {"ok": True}

@app.get("/")
async def home():
    return FileResponse(FRONTEND / "index.html")

app.mount("/images", StaticFiles(directory=FRONTEND / "images", check_dir=False), name="images")
