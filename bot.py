import os
import asyncio
import sqlite3
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.types import Message, ReplyKeyboardMarkup, KeyboardButton
from openai import AsyncOpenAI

# ================= НАСТРОЙКИ =================
BOT_TOKEN = os.getenv("BOT_TOKEN")
AI_API_KEY = os.getenv("AI_API_KEY")

AI_BASE_URL = "https://openrouter.ai"
AI_MODEL = "meta-llama/llama-3.3-70b-instruct:free"
# =============================================

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
client = AsyncOpenAI(api_key=AI_API_KEY, base_url=AI_BASE_URL)

user_modes = {}


def init_db():
    conn = sqlite3.connect("study_helper.db")
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            content TEXT
        )
    """)
    conn.commit()
    conn.close()


def save_note(user_id: int, content: str):
    conn = sqlite3.connect("study_helper.db")
    cursor = conn.cursor()
    cursor.execute("INSERT INTO notes (user_id, content) VALUES (?, ?)", (user_id, content))
    conn.commit()
    conn.close()


def get_last_notes(user_id: int, limit: int = 3):
    conn = sqlite3.connect("study_helper.db")
    cursor = conn.cursor()
    cursor.execute(
        "SELECT content FROM notes WHERE user_id = ? ORDER BY id DESC LIMIT ?",
        (user_id, limit),
    )
    rows = cursor.fetchall()
    conn.close()
    return [row[0] for row in rows]


main_kb = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="📝 Сделать конспект"), KeyboardButton(text="🧠 Создать карточки")],
        [KeyboardButton(text="📚 Мои последние конспекты")],
    ],
    resize_keyboard=True,
)


@dp.message(CommandStart())
async def cmd_start(message: Message):
    user_modes[message.from_user.id] = "summary"
    await message.answer(
        "Привет! Я **StudyHelper Bot** 🎓\n\n"
        "Выбери режим на клавиатуре ниже и отправь мне любой текст лекции или параграфа:\n"
        "• **Сделать конспект** — выделю главные тезисы.\n"
        "• **Создать карточки** — составлю 5 вопросов с ответами для проверки знаний.",
        reply_markup=main_kb,
        parse_mode="Markdown",
    )


@dp.message(F.text == "📝 Сделать конспект")
async def mode_summary(message: Message):
    user_modes[message.from_user.id] = "summary"
    await message.answer("Режим **Конспект** включён. Отправь мне текст, который нужно сократить!", parse_mode="Markdown")


@dp.message(F.text == "🧠 Создать карточки")
async def mode_cards(message: Message):
    user_modes[message.from_user.id] = "cards"
    await message.answer("Режим **Карточки** включён. Отправь текст, и я сделаю по нему вопросы для теста!", parse_mode="Markdown")


@dp.message(F.text == "📚 Мои последние конспекты")
async def show_notes(message: Message):
    notes = get_last_notes(message.from_user.id)
    if not notes:
        await message.answer("У тебя пока нет сохранённых конспектов. Отправь любой текст!")
        return

    response = "🗂 **Твои последние материалы:**\n\n"
    for idx, note in enumerate(notes, 1):
        response += f"--- Запись #{idx} ---\n{note[:800]}\n\n"
    await message.answer(response, parse_mode="Markdown")


@dp.message(F.text)
async def process_text(message: Message):
    user_id = message.from_user.id
    text = message.text

    if len(text) < 50:
        await message.answer("Текст слишком короткий. Пришли хотя бы один абзац (от 50 символов).")
        return

    mode = user_modes.get(user_id, "summary")
    wait_msg = await message.answer("⏳ Обрабатываю текст, подожди несколько секунд...")

    if mode == "summary":
        system_prompt = (
            "Ты — помощник для учёбы. Сделай структурированный, понятный краткий конспект "
            "по тексту пользователя. Выдели главные термины и тезисы маркированным списком на русском языке."
        )
    else:
        system_prompt = (
            "Ты — репетитор. Составь 5 проверочных карточек (Вопрос — Ответ) по тексту пользователя "
            "для подготовки к экзамену. Пиши чётко и на русском языке."
        )

    try:
        completion = await client.chat.completions.create(
            model=AI_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": text[:4000]},
            ],
            temperature=0.5,
        )
        result = completion.choices[0].message.content
        save_note(user_id, result)

        await wait_msg.delete()
        await message.answer(result)
    except Exception as e:
        await wait_msg.edit_text(f"Произошла ошибка при обращении к нейросети: {e}")


async def main():
    init_db()
    print("Бот успешно запущен!")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())

