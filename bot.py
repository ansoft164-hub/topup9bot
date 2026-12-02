import asyncio
import logging
import os
import sqlite3
from datetime import date

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.types import FSInputFile, Message
from dotenv import load_dotenv

from provider import NotConfigured, generate_video

load_dotenv()
logging.basicConfig(level=logging.INFO)

BOT_TOKEN = os.getenv("BOT_TOKEN")
DAILY_LIMIT = int(os.getenv("DAILY_LIMIT", "2"))

bot = Bot(BOT_TOKEN)
dp = Dispatcher()
busy: set[int] = set()  # пользователи, у которых идёт генерация

db = sqlite3.connect("bot.db")
db.execute(
    "CREATE TABLE IF NOT EXISTS usage (user_id INTEGER, day TEXT, cnt INTEGER, "
    "PRIMARY KEY (user_id, day))"
)


def used_today(uid: int) -> int:
    row = db.execute(
        "SELECT cnt FROM usage WHERE user_id=? AND day=?", (uid, str(date.today()))
    ).fetchone()
    return row[0] if row else 0


def add_usage(uid: int) -> None:
    db.execute(
        "INSERT INTO usage VALUES (?, ?, 1) "
        "ON CONFLICT(user_id, day) DO UPDATE SET cnt = cnt + 1",
        (uid, str(date.today())),
    )
    db.commit()


@dp.message(CommandStart())
async def start(m: Message):
    await m.answer(
        "Привет! Напиши, какое видео хочешь, и я его сгенерирую.\n"
        f"Бесплатно: {DAILY_LIMIT} генерации в день."
    )


@dp.message(Command("help"))
async def help_cmd(m: Message):
    await m.answer("Просто отправь текстовое описание видео. Генерация занимает несколько минут.")


@dp.message(F.text & ~F.text.startswith("/"))
async def on_prompt(m: Message):
    uid = m.from_user.id
    if uid in busy:
        await m.answer("Предыдущее видео ещё генерируется, подожди.")
        return
    if used_today(uid) >= DAILY_LIMIT:
        await m.answer("Лимит на сегодня исчерпан. Приходи завтра!")
        return
    busy.add(uid)
    await m.answer("Генерирую видео, это может занять несколько минут…")
    asyncio.create_task(run_job(m, m.text))


async def run_job(m: Message, prompt: str):
    uid = m.from_user.id
    try:
        path = await generate_video(prompt)
        await m.answer_video(FSInputFile(path))
        add_usage(uid)
    except NotConfigured:
        await m.answer("Генерация пока не подключена.")
    except Exception:
        logging.exception("generation failed")
        await m.answer("Не получилось сгенерировать видео. Попробуй ещё раз позже.")
    finally:
        busy.discard(uid)


async def main():
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
