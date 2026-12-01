import os
import html
from pathlib import Path
from typing import Optional

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"
app = FastAPI(title="F1 Racing Club")

class Submission(BaseModel):
    nickname: str = Field(default="", max_length=40)
    pilot: str = Field(min_length=1, max_length=80)
    team: str = Field(min_length=1, max_length=80)
    car: str = Field(min_length=1, max_length=80)
    gps: str = Field(min_length=1, max_length=4000)

@app.get("/health")
async def health():
    return {"status": "ok"}

@app.post("/api/submit")
async def submit(data: Submission):
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        return {"ok": True, "telegram": False}
    safe = lambda value: html.escape(str(value))
    message = (
        "🏎️ <b>НОВЫЙ ГОНОЧНЫЙ УИК-ЭНД</b>\n\n"
        f"👤 Ник: {safe(data.nickname)}\n"
        f"🏁 Пилот: {safe(data.pilot)}\n"
        f"🏢 Команда: {safe(data.team)}\n"
        f"🚗 Болид: {safe(data.car)}\n\n"
        f"🗓️ <b>ГРАН-ПРИ:</b>\n{safe(data.gps)}"
    )
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(url, json={"chat_id": chat_id, "text": message, "parse_mode": "HTML"})
            response.raise_for_status()
            if not response.json().get("ok"):
                raise RuntimeError("Telegram rejected message")
    except Exception:
        raise HTTPException(502, "Не удалось отправить запись в Telegram")
    return {"ok": True, "telegram": True}

@app.get("/")
async def home():
    return FileResponse(FRONTEND / "index.html")

app.mount("/images", StaticFiles(directory=FRONTEND / "images", check_dir=False), name="images")
