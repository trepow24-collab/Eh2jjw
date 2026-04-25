import asyncio
import json
import os
from datetime import datetime

from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder

# ========== КОНФИГ ==========
TOKEN = "8797787506:AAHnO7kpQTTHffF41YLks6p3APZQLlLJtP4"
OWNER_ID = 8580974325
DATA_FILE = "bot_data.json"

# ========== ЗАГРУЗКА/СОХРАНЕНИЕ ДАННЫХ ==========
def load_data():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {
        "users": {},
        "stats": {"total_requests": 0, "requests_per_user": {}},
        "api_key": None,
        "banned_users": [],
        "admins": []
    }

def save_data(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

data = load_data()

def is_admin(user_id: int) -> bool:
    return user_id == OWNER_ID or user_id in data["admins"]

def is_approved(user_id: int) -> bool:
    if user_id == OWNER_ID:
        return True
    if str(user_id) in data["banned_users"]:
        return False
    user_info = data["users"].get(str(user_id))
    if not user_info:
        return False
    if not user_info.get("approved", False):
        return False
    sub_until = user_info.get("subscription_until")
    if sub_until and datetime.now().timestamp() > sub_until:
        return False
    return True

# ========== СОСТОЯНИЯ ==========
class AdminStates(StatesGroup):
    waiting_for_broadcast = State()
    waiting_for_ban_user = State()
    waiting_for_unban_user = State()
    waiting_for_give_subscription = State()
    waiting_for_make_admin = State()
    waiting_for_api_key = State()
    waiting_for_search_target = State()

# ========== КЛАВИАТУРЫ ==========
def main_menu_keyboard(user_id: int):
    builder = InlineKeyboardBuilder()
    builder.button(text="🔍 Пробить", callback_data="search")
    if is_admin(user_id):
        builder.button(text="⚙️ Админ-панель", callback_data="admin_panel")
    builder.adjust(2)
    return builder.as_markup()

def admin_panel_keyboard():
    builder = InlineKeyboardBuilder()
    buttons = [
        ("📊 Статистика", "admin_stats"),
        ("📢 Рассылка", "admin_broadcast"),
        ("🚫 Забанить", "admin_ban"),
        ("🔓 Разбанить", "admin_unban"),
        ("⭐ Выдать подписку", "admin_subscribe"),
        ("👑 Назначить админа", "admin_make_admin"),
        ("🔑 Установить API-ключ", "admin_set_api"),
        ("✅ Одобрить пользователя", "admin_approve_user"),
        ("◀️ Назад", "back_to_main")
    ]
    for text, callback in buttons:
        builder.button(text=text, callback_data=callback)
    builder.adjust(2)
    return builder.as_markup()

# ========== ЗАПУСК ==========
async def main():
    storage = MemoryStorage()
    bot = Bot(token=TOKEN)
    dp = Dispatcher(storage=storage)

    # ========== ОБРАБОТЧИКИ ==========
    @dp.message(Command("start"))
    async def cmd_start(message: types.Message):
        user_id = str(message.from_user.id)
        if user_id not in data["users"]:
            data["users"][user_id] = {
                "approved": False,
                "subscription_until": None
            }
            save_data(data)
            await message.answer(
                "❌ Ваш аккаунт еще не одобрен администратором.\n"
                "Дождитесь подтверждения. Владелец: @trepowgod"
            )
            for admin_id in [OWNER_ID] + data["admins"]:
                try:
                    await bot.send_message(admin_id, f"🆕 Новый пользователь: {message.from_user.id} (@{message.from_user.username})\nДля одобрения используй админ-панель.")
                except:
                    pass
            return

        if not is_approved(int(user_id)):
            await message.answer("⛔ Доступ запрещен. Подписка истекла, вы забанены или не одобрены.")
            return

        await message.answer(
            f"✅ Добро пожаловать, {message.from_user.full_name}!\n"
            f"Твой ID: {message.from_user.id}\n"
            f"Владелец бота: @trepowgod\n"
            f"Отправь /api чтобы установить API-ключ.\n"
            f"Затем используй кнопки.",
            reply_markup=main_menu_keyboard(message.from_user.id)
        )

    @dp.message(Command("api"))
    async def set_api_start(message: types.Message, state: FSMContext):
        if not is_approved(message.from_user.id):
            await message.answer("Нет доступа.")
            return
        await state.set_state(AdminStates.waiting_for_api_key)
        await message.answer("🔑 Введи API-ключ для пробива:")

    @dp.message(AdminStates.waiting_for_api_key)
    async def receive_api_key(message: types.Message, state: FSMContext):
        data["api_key"] = message.text.strip()
        save_data(data)
        await state.clear()
        await message.answer("✅ API-ключ сохранен.", reply_markup=main_menu_keyboard(message.from_user.id))

    @dp.callback_query(F.data == "search")
    async def search_start(callback: types.CallbackQuery, state: FSMContext):
        if not is_approved(callback.from_user.id):
            await callback.answer("Доступ запрещен", show_alert=True)
            return
        if not data.get("api_key"):
            await callback.message.answer("❌ Сначала установи API-ключ командой /api")
            await callback.answer()
            return
        await state.set_state(AdminStates.waiting_for_search_target)
        await callback.message.answer("Введи данные для пробива:")
        await callback.answer()

    @dp.message(AdminStates.waiting_for_search_target)
    async def perform_search(message: types.Message, state: FSMContext):
        target = message.text.strip()
        api_key = data.get("api_key")
        if not api_key:
            await message.answer("API-ключ не найден.")
            await state.clear()
            return
        
        data["stats"]["total_requests"] += 1
        uid = str(message.from_user.id)
        data["stats"]["requests_per_user"][uid] = data["stats"]["requests_per_user"].get(uid, 0) + 1
        save_data(data)

        await message.answer("⏳ Выполняется поиск...")
        await asyncio.sleep(1)
        result = (
            f"🔍 РЕЗУЛЬТАТ ПРОБИВА\n"
            f"Цель: {target}\n"
            f"Владелец данных: @trepowgod\n"
            f"⚠️ Тестовый ответ. Подключи реальное API."
        )
        await message.answer(f"📄 {result}")
        await state.clear()
        await message.answer("Что дальше?", reply_markup=main_menu_keyboard(message.from_user.id))

    @dp.callback_query(F.data == "admin_panel")
    async def admin_panel(callback: types.CallbackQuery):
        if not is_admin(callback.from_user.id):
            await callback.answer("Нет прав", show_alert=True)
            return
        await callback.message.edit_text("⚙️ Админ-панель:", reply_markup=admin_panel_keyboard())
        await callback.answer()

    @dp.callback_query(F.data == "admin_stats")
    async def admin_stats(callback: types.CallbackQuery):
        if not is_admin(callback.from_user.id):
            return
        total_users = len(data["users"])
        approved_users = sum(1 for u in data["users"].values() if u.get("approved", False))
        banned_count = len(data["banned_users"])
        total_requests = data["stats"]["total_requests"]
        stats_text = (
            f"📊 СТАТИСТИКА\n"
            f"👥 Всего пользователей: {total_users}\n"
            f"✅ Одобрено: {approved_users}\n"
            f"🚫 Забанено: {banned_count}\n"
            f"🔍 Запросов: {total_requests}\n"
            f"👑 Владелец: @trepowgod"
        )
        await callback.message.edit_text(stats_text, reply_markup=admin_panel_keyboard())
        await callback.answer()

    @dp.callback_query(F.data == "admin_broadcast")
    async def admin_broadcast(callback: types.CallbackQuery, state: FSMContext):
        if not is_admin(callback.from_user.id):
            return
        await state.set_state(AdminStates.waiting_for_broadcast)
        await callback.message.edit_text("Введи текст для рассылки:")
        await callback.answer()

    @dp.message(AdminStates.waiting_for_broadcast)
    async def send_broadcast(message: types.Message, state: FSMContext):
        text = message.text
        sent = 0
        for uid, info in data["users"].items():
            if info.get("approved", False) and int(uid) not in data["banned_users"]:
                try:
                    await bot.send_message(int(uid), f"📢 РАССЫЛКА:\n\n{text}")
                    sent += 1
                except:
                    pass
        await message.answer(f"✅ Рассылка завершена. Отправлено {sent} пользователям.")
        await state.clear()
        await message.answer("Админ-панель:", reply_markup=admin_panel_keyboard())

    @dp.callback_query(F.data == "admin_ban")
    async def admin_ban_start(callback: types.CallbackQuery, state: FSMContext):
        if not is_admin(callback.from_user.id):
            return
        await state.set_state(AdminStates.waiting_for_ban_user)
        await callback.message.edit_text("Введи ID пользователя для бана:")
        await callback.answer()

    @dp.message(AdminStates.waiting_for_ban_user)
    async def process_ban(message: types.Message, state: FSMContext):
        uid = message.text.strip()
        if uid not in data["banned_users"]:
            data["banned_users"].append(uid)
            save_data(data)
            await message.answer(f"🚫 Пользователь {uid} забанен.")
        else:
            await message.answer("Уже в бане.")
        await state.clear()

    @dp.callback_query(F.data == "admin_unban")
    async def admin_unban_start(callback: types.CallbackQuery, state: FSMContext):
        if not is_admin(callback.from_user.id):
            return
        await state.set_state(AdminStates.waiting_for_unban_user)
        await callback.message.edit_text("Введи ID для разбана:")
        await callback.answer()

    @dp.message(AdminStates.waiting_for_unban_user)
    async def process_unban(message: types.Message, state: FSMContext):
        uid = message.text.strip()
        if uid in data["banned_users"]:
            data["banned_users"].remove(uid)
            save_data(data)
            await message.answer(f"🔓 Пользователь {uid} разбанен.")
        else:
            await message.answer("Не в бане.")
        await state.clear()

    @dp.callback_query(F.data == "admin_approve_user")
    async def approve_user_start(callback: types.CallbackQuery, state: FSMContext):
        if not is_admin(callback.from_user.id):
            return
        unapproved = [uid for uid, inf in data["users"].items() if not inf.get("approved", False)]
        if not unapproved:
            await callback.message.edit_text("Нет неодобренных.", reply_markup=admin_panel_keyboard())
            await callback.answer()
            return
        await state.set_state(AdminStates.waiting_for_make_admin)
        await callback.message.edit_text("Введи ID для одобрения:")
        await callback.answer()

    @dp.callback_query(F.data == "back_to_main")
    async def back_to_main(callback: types.CallbackQuery):
        await callback.message.edit_text("Главное меню:", reply_markup=main_menu_keyboard(callback.from_user.id))
        await callback.answer()

    # Удаляем вебхук и запускаем
    await bot.delete_webhook(drop_pending_updates=True)
    print(f"Бот запущен. Владелец ID: {OWNER_ID}")
    print("Владелец @trepowgod")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())