
import os
import html
import httpx

from pathlib import Path
from typing import List

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

app = FastAPI(title="F1 Racing Selector")

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"


class Submission(BaseModel):
    name: str
    nickname: str
    pilot: str
    tracks: List[str]


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/api/submit")
async def submit(data: Submission):
    if len(data.tracks) != 3 or len(set(data.tracks)) != 3:
        raise HTTPException(
            status_code=400,
            detail="Нужно выбрать ровно 3 разные трассы"
        )

    token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID")

    if not token or not chat_id:
        raise HTTPException(
            status_code=503,
            detail="Telegram пока не настроен"
        )

    name = html.escape(data.name)
    nickname = html.escape(data.nickname)
    pilot = html.escape(data.pilot)
    tracks = "\n".join(
        "• " + html.escape(track) for track in data.tracks
    )

    message = (
        "🏎️ <b>НОВАЯ ЗАЯВКА F1</b>\n\n"
        f"👤 Имя: {name}\n"
        f"🎮 Ник: {nickname}\n"
        f"🏁 Пилот: {pilot}\n\n"
        f"🗺️ <b>Трассы:</b>\n{tracks}"
    )

    url = f"https://api.telegram.org/bot{token}/sendMessage"

    async with httpx.AsyncClient(timeout=15) as client:
        try:
            response = await client.post(
                url,
                json={
                    "chat_id": chat_id,
                    "text": message,
                    "parse_mode": "HTML"
                }
            )
            response.raise_for_status()
        except httpx.HTTPError:
            raise HTTPException(
                status_code=502,
                detail="Ошибка отправки в Telegram"
            )

    if not response.json().get("ok"):
        raise HTTPException(
            status_code=502,
            detail="Telegram не принял сообщение"
        )

    return {"ok": True}


@app.get("/")
async def home():
    return FileResponse(FRONTEND / "index.html")


app.mount(
    "/images",
    StaticFiles(directory=FRONTEND / "images"),
    name="images"
)
