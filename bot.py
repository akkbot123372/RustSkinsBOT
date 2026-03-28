import os
import logging
import asyncio
import random
import string
import re
from typing import Dict
from datetime import datetime

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters, ContextTypes
from telegram.constants import ParseMode

# ТОКЕН
TOKEN = "8783838454:AAHOQJ4XqFBKM76UXETMfpmn3ZudEHbYlog"

logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

user_data: Dict[int, Dict] = {}

# ЗАДАНИЯ ПО ПОРЯДКУ (БЕЗ ЯНДЕКС ПЛЮСА)
TASKS_ORDER = ["yandex", "sberprime", "tv24"]

# ИНФОРМАЦИЯ О ЗАДАНИЯХ
TASK_INFO = {
    "yandex": {
        "name": "📱 СКАЧАТЬ ЯНДЕКС БРАУЗЕР",
        "description": "Скачай Яндекс Браузер по ссылке и установи",
        "link": "https://vk.cc/cVUvvJ",
        "button": "🔽 СКАЧАТЬ ЯНДЕКС БРАУЗЕР"
    },
    "sberprime": {
        "name": "💳 СБЕРПРАЙМ ЗА 1 РУБЛЬ",
        "description": "Оформи подписку СберПрайм за 1 рубль\n(если ссылка не открывается, выключи VPN)",
        "link": "https://vk.cc/cVUvEb",
        "button": "💳 ОФОРМИТЬ СБЕРПРАЙМ"
    },
    "tv24": {
        "name": "🎬 АКТИВИРОВАТЬ ПРОМОКОД 24TV",
        "description": "Перейди по ссылке и активируй промокод",
        "link": "https://vk.cc/cVUwtW",
        "button": "🎬 АКТИВИРОВАТЬ ПРОМОКОД"
    }
}

# 20 СКИНОВ RUST СТОИМОСТЬЮ 1-2К РУБЛЕЙ
RUST_SKINS = [
    "🔪 Нож | Alien (Скрытый) - ~1800₽",
    "🔪 Нож | Alien (Скрытый) - ~1800₽",
    "🔫 AK-47 | Feral (Скрытый) - ~1500₽",
    "🔫 AK-47 | Abyssal (Скрытый) - ~1400₽",
    "🔫 LR-300 | Winter (Скрытый) - ~1300₽",
    "🔫 M249 | Hacienda (Скрытый) - ~1600₽",
    "🔫 MP5 | Hive (Скрытый) - ~1200₽",
    "🔫 Bolt Action Rifle | Dragon Lore (Скрытый) - ~2000₽",
    "🔫 Thompson | Scrap (Скрытый) - ~1100₽",
    "🔫 SAR | Glow (Скрытый) - ~1000₽",
    "👕 Костюм | Hazard (Скрытый) - ~1500₽",
    "👕 Костюм | Forest Raider (Скрытый) - ~1400₽",
    "👕 Костюм | Arctic (Скрытый) - ~1300₽",
    "🪖 Шлем | Facepunch (Скрытый) - ~1200₽",
    "🪖 Шлем | Bone (Скрытый) - ~1100₽",
    "🎒 Рюкзак | Punk (Скрытый) - ~1000₽",
    "🎒 Рюкзак | Alien (Скрытый) - ~1800₽",
    "🔨 Кирка | Ice (Скрытый) - ~900₽",
    "🔨 Кирка | Bone (Скрытый) - ~1000₽",
    "🪵 Топор | Ice (Скрытый) - ~900₽"
]

def get_random_skins(count: int = 4) -> list:
    """Возвращает случайные скины (1-4 штуки)"""
    count = random.randint(1, 4)
    return random.sample(RUST_SKINS, min(count, len(RUST_SKINS)))

def generate_skins_message() -> str:
    """Генерирует сообщение со случайными скинами"""
    skins = get_random_skins()
    message = "🎁 ТВОИ СКИНЫ RUST:\n\n"
    total = 0
    for i, skin in enumerate(skins, 1):
        # Парсим цену из строки
        price_match = re.search(r'~(\d+)₽', skin)
        price = int(price_match.group(1)) if price_match else 1000
        total += price
        message += f"{i}. {skin}\n"
    message += f"\n💎 Общая стоимость: ~{total:,}₽"
    message += f"\n📦 Количество предметов: {len(skins)}"
    return message, len(skins), total

def is_trade_link(text: str) -> bool:
    """Проверяет, является ли текст ссылкой на трейд"""
    patterns = [
        r'https?://steamcommunity\.com/tradeoffer/new/\?partner=\d+&token=[a-zA-Z0-9_-]+',
        r'steamcommunity\.com/tradeoffer/new/\?partner=\d+&token=[a-zA-Z0-9_-]+'
    ]
    for pattern in patterns:
        if re.search(pattern, text):
            return True
    return False

class UserState:
    def __init__(self, user_id: int, username: str):
        self.user_id = user_id
        self.username = username
        self.current_task_index = 0
        self.waiting_for_screenshot = False
        self.current_task_key = None
        self.reward_claimed = False
        self.trade_link = None
        self.completed_tasks = []
        self.last_activity = datetime.now()
        self.reminder_sent = False
        self.waiting_for_trade_link = False
        self.received_skins = None
        self.skins_count = 0
        self.skins_total = 0

async def send_reminder(context: ContextTypes.DEFAULT_TYPE, user_id: int, task_name: str, task_num: int):
    try:
        await context.bot.send_message(
            chat_id=user_id,
            text=f"⏰ НАПОМИНАНИЕ!\n\n"
                 f"Ты начал выполнять задания для Rust, но так и не завершил!\n\n"
                 f"📋 Ты остановился на {task_name} (Задание {task_num}/3)\n\n"
                 f"🎁 Не забывай, что за выполнение 3 заданий ты получишь скины Rust!\n\n"
                 f"👉 Продолжить - просто отправь скриншот для этого задания\n"
                 f"❌ Отменить - нажми /start",
            parse_mode=ParseMode.HTML
        )
        logger.info(f"Напоминание отправлено пользователю {user_id}")
    except Exception as e:
        logger.error(f"Ошибка отправки напоминания {user_id}: {e}")

async def check_reminders(context: ContextTypes.DEFAULT_TYPE):
    now = datetime.now()
    to_remove = []
    
    for user_id, user in user_data.items():
        if user.reward_claimed:
            to_remove.append(user_id)
            continue
        
        if user.current_task_index >= len(TASKS_ORDER):
            continue
        
        time_diff = now - user.last_activity
        hours_passed = time_diff.total_seconds() / 3600
        
        if hours_passed >= 1 and not user.reminder_sent:
            task_key = TASKS_ORDER[user.current_task_index]
            task_name = TASK_INFO[task_key]["name"]
            task_num = user.current_task_index + 1
            
            await send_reminder(context, user_id, task_name, task_num)
            user.reminder_sent = True
        
        elif hours_passed >= 2 and user.reminder_sent:
            task_key = TASKS_ORDER[user.current_task_index]
            task_name = TASK_INFO[task_key]["name"]
            task_num = user.current_task_index + 1
            
            await send_reminder(context, user_id, task_name, task_num)
            user.last_activity = now
    
    for user_id in to_remove:
        if user_id in user_data:
            del user_data[user_id]

async def main_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton("🎁 ПОЛУЧИТЬ СКИНЫ RUST", callback_data="start_tasks")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    user = update.effective_user
    text = (
        f"🎮 ПОЛУЧИ СКИНЫ RUST БЕСПЛАТНО! 🎮\n\n"
        f"Привет, {user.first_name}! 👋\n\n"
        f"Активируй скрытый промокод разработчиков.\n\n"
        f"💰 Выполни 3 задания и получи от 1 до 4 случайных скинов Rust (стоимостью 1000-2000₽ каждый)!\n\n"
        f"👇 Нажми на кнопку:"
    )
    
    if update.callback_query:
        await update.callback_query.edit_message_text(text, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
    else:
        await update.message.reply_text(text, reply_markup=reply_markup, parse_mode=ParseMode.HTML)

async def start_tasks(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    user_id = query.from_user.id
    
    if user_id in user_data:
        user = user_data[user_id]
        if user.reward_claimed:
            await query.edit_message_text("❌ Ты уже получил скины! Нельзя проходить задания повторно.", parse_mode=ParseMode.HTML)
            return
    
    user = UserState(user_id, query.from_user.username)
    user.current_task_index = 0
    user.completed_tasks = []
    user.last_activity = datetime.now()
    user.reminder_sent = False
    
    user_data[user_id] = user
    
    await show_current_task(query, user)

async def show_current_task(query, user: UserState):
    user.last_activity = datetime.now()
    user.reminder_sent = False
    
    if user.current_task_index >= len(TASKS_ORDER):
        # Все задания выполнены, просим ссылку на трейд
        user.waiting_for_trade_link = True
        await query.edit_message_text(
            text=f"✅ ПОЗДРАВЛЯЮ! ТЫ ВЫПОЛНИЛ ВСЕ 3 ЗАДАНИЯ! 🎉🎉🎉\n\n"
                 f"━━━━━━━━━━━━━━━━━━━━━━\n"
                 f"🎁 ТЕПЕРЬ ОТПРАВЬ ССЫЛКУ НА ТРЕЙД STEAM:\n\n"
                 f"📌 Как получить ссылку на трейд:\n"
                 f"1. Зайди в свой инвентарь Steam\n"
                 f"2. Нажми 'Предложить обмен'\n"
                 f"3. Скопируй ссылку для обмена\n"
                 f"4. Отправь её сюда\n\n"
                 f"━━━━━━━━━━━━━━━━━━━━━━\n"
                 f"⏱ Трейд со скинами придет в течение 12 часов!\n"
                 f"━━━━━━━━━━━━━━━━━━━━━━\n\n"
                 f"❌ Отмена - нажми /start",
            parse_mode=ParseMode.HTML
        )
        return
    
    task_key = TASKS_ORDER[user.current_task_index]
    task = TASK_INFO[task_key]
    
    current = user.current_task_index + 1
    total = len(TASKS_ORDER)
    
    text = (
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"📋 ЗАДАНИЕ {current} ИЗ {total}\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n\n"
        f"{task['name']}\n\n"
        f"{task['description']}\n\n"
        f"🔗 <a href='{task['link']}'>👉 {task['button']} 👈</a>\n\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"📸 КАК ПОДТВЕРДИТЬ:\n"
        f"После выполнения отправь СКРИНШОТ подтверждения\n"
        f"⏱ Автопроверка займет 5 секунд\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n\n"
        f"❌ Отмена - нажми /start\n"
        f"⏰ Если забудешь - я напомню через 1-2 часа!"
    )
    
    keyboard = [[InlineKeyboardButton("◀️ ОТМЕНИТЬ ВСЕ", callback_data="cancel")]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    user.waiting_for_screenshot = True
    user.current_task_key = task_key
    
    await query.edit_message_text(
        text=text,
        reply_markup=reply_markup,
        parse_mode=ParseMode.HTML,
        disable_web_page_preview=True
    )

async def handle_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    user_id = query.from_user.id
    if user_id in user_data:
        del user_data[user_id]
    
    await main_menu(update, context)

async def handle_trade_link(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    text = update.message.text
    
    if user_id not in user_data:
        await update.message.reply_text("❌ Сначала нажми /start и выбери 'ПОЛУЧИТЬ СКИНЫ RUST'")
        return
    
    user = user_data[user_id]
    
    if not user.waiting_for_trade_link:
        await update.message.reply_text("❌ Сейчас не нужно отправлять ссылку. Сначала выполни все задания!")
        return
    
    if not is_trade_link(text):
        await update.message.reply_text(
            "❌ Это не похоже на ссылку для обмена Steam!\n\n"
            "📌 Правильный формат:\n"
            "https://steamcommunity.com/tradeoffer/new/?partner=XXXXXXXX&token=XXXXXXXX\n\n"
            "Попробуй еще раз или нажми /start для отмены"
        )
        return
    
    # Сохраняем ссылку на трейд и генерируем случайные скины
    user.trade_link = text
    user.reward_claimed = True
    user.waiting_for_trade_link = False
    user.received_skins, user.skins_count, user.skins_total = generate_skins_message()
    
    await update.message.reply_text(
        f"✅ ССЫЛКА НА ТРЕЙД ПРИНЯТА!\n\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"{user.received_skins}\n\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"🎁 ТВОИ СКИНЫ RUST БУДУТ ОТПРАВЛЕНЫ В ТЕЧЕНИЕ 12 ЧАСОВ!\n\n"
        f"📝 Сохрани этот диалог, если возникнут вопросы.\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n\n"
        f"Спасибо за участие! 🎮"
    )
    
    # Удаляем пользователя из активных
    del user_data[user_id]

async def handle_screenshot(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    
    if user_id not in user_data:
        await update.message.reply_text("❌ Сначала нажми /start и выбери 'ПОЛУЧИТЬ СКИНЫ RUST'")
        return
    
    user = user_data[user_id]
    
    if user.reward_claimed:
        await update.message.reply_text("❌ Ты уже получил скины!")
        return
    
    if not user.waiting_for_screenshot:
        await update.message.reply_text("❌ Сейчас не нужно отправлять скриншот. Нажми /start")
        return
    
    user.last_activity = datetime.now()
    user.reminder_sent = False
    
    photo = update.message.photo[-1]
    user.waiting_for_screenshot = False
    
    current_num = user.current_task_index + 1
    task_name = TASK_INFO[user.current_task_key]["name"]
    
    checking_msg = await update.message.reply_text(
        f"⏳ ПРОВЕРКА ЗАДАНИЯ {current_num}/3...\n\n"
        f"📋 {task_name}\n\n"
        f"🔍 Идет автоматическая проверка скриншота...\n"
        f"⏱ Подожди 5 секунд!\n\n"
        f"Не отправляй новые сообщения!"
    )
    
    async def check_and_next():
        await asyncio.sleep(5)
        
        try:
            await checking_msg.delete()
        except:
            pass
        
        completed_task = user.current_task_key
        user.completed_tasks.append(completed_task)
        user.current_task_index += 1
        
        if user.current_task_index >= len(TASKS_ORDER):
            await update.message.reply_text(
                f"✅ ЗАДАНИЕ {current_num}/3 ВЫПОЛНЕНО!\n\n"
                f"🎉 ПОЗДРАВЛЯЮ! ТЫ ВЫПОЛНИЛ ВСЕ 3 ЗАДАНИЯ!\n\n"
                f"🎁 Теперь отправь ссылку на трейд Steam, чтобы получить скины Rust!"
            )
            await asyncio.sleep(2)
            
            class DummyQuery:
                def __init__(self, user_id):
                    self.from_user = type('obj', (object,), {'id': user_id})
                async def edit_message_text(self, text, reply_markup=None, parse_mode=None, disable_web_page_preview=None):
                    await update.message.reply_text(text, reply_markup=reply_markup, parse_mode=parse_mode, disable_web_page_preview=disable_web_page_preview)
            
            dummy = DummyQuery(user_id)
            await show_current_task(dummy, user)
        else:
            await update.message.reply_text(
                f"✅ ЗАДАНИЕ {current_num}/3 ВЫПОЛНЕНО!\n\n"
                f"Отлично! Переходим к заданию {current_num + 1}/3... 🚀"
            )
            await asyncio.sleep(2)
            
            class DummyQuery:
                def __init__(self, user_id):
                    self.from_user = type('obj', (object,), {'id': user_id})
                async def edit_message_text(self, text, reply_markup=None, parse_mode=None, disable_web_page_preview=None):
                    await update.message.reply_text(text, reply_markup=reply_markup, parse_mode=parse_mode, disable_web_page_preview=disable_web_page_preview)
            
            dummy = DummyQuery(user_id)
            await show_current_task(dummy, user)
    
    asyncio.create_task(check_and_next())

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if user_id in user_data:
        del user_data[user_id]
    await main_menu(update, context)

async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    data = query.data
    
    if data == "start_tasks":
        await start_tasks(update, context)
    elif data == "cancel":
        await handle_cancel(update, context)

async def reminder_callback(context: ContextTypes.DEFAULT_TYPE):
    await check_reminders(context)

def main():
    print("🚀 БОТ ЗАПУСКАЕТСЯ...")
    print("🎮 Rust Bot - Скины")
    print("📋 Задания по порядку:")
    print("   1. Яндекс Браузер")
    print("   2. СберПрайм")
    print("   3. 24TV")
    print("🎁 Награда: 1-4 случайных скина Rust (1000-2000₽ каждый)")
    print("🎮 После заданий запросит ссылку на трейд Steam")
    print("⏰ Трейд придет в течение 12 часов")
    print("⏰ Напоминания: через 1 и 2 часа бездействия")
    
    application = Application.builder().token(TOKEN).build()
    
    job_queue = application.job_queue
    if job_queue:
        job_queue.run_repeating(reminder_callback, interval=1800, first=60)
        print("✅ Система напоминаний запущена (проверка каждые 30 минут)")
    
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CallbackQueryHandler(handle_callback))
    application.add_handler(MessageHandler(filters.PHOTO, handle_screenshot))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_trade_link))
    
    application.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == '__main__':
    main()