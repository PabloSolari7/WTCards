import asyncio
import random
import sqlite3
import time
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton


# --- ВСТАВЬТЕ ВАШИ ДАННЫЕ НИЖЕ ---
TOKEN = "9201193460:AAHOUJMcz_qhVx2oPoCLmxegGVGNZJecHUw"
ADMIN_ID = 1563482370  # СЮДА ВСТАВЬТЕ ВАШ ID (БЕЗ КАВЫЧЕК!)
DEFAULT_COOLDOWN = 30 # Перезарядка по умолчанию (в минутах)
BP_STEP = 20000    # Сколько очков нужно на каждый уровень БП (20000, 40000, 60000...)
BP_MAX_LEVEL = 30  # Максимальный уровень боевого пропуска
SNOWFLAKE_MULT = 5        # Множитель снежинок с крутки (очки * 5)
EVENT_EXCL_PRICE = 500000 # Цена 1 эксклюзивного танка
EVENT_LEG_PRICE = 400000  # Цена недостающего легендарного танка
EVENT_CHEST_PRICE = 200000 # Цена сундука с самолётами
EVENT_HELI_PRICE = 250000 # Цена сундука с вертолётами
EVENT_CAMO_PRICE = 300000 # Цена сундука с кастомизацией
#--------------------------------

bot = Bot(token=TOKEN)
dp = Dispatcher()
@dp.message.outer_middleware()
async def track_chats_middleware(handler, event: Message, data: dict):
  if event.chat and event.chat.type in ("group", "supergroup"):
    cur.execute("INSERT OR IGNORE INTO chats (chat_id) VALUES (?)", (event.chat.id,))
    conn.commit()
  return await handler(event, data)

conn = sqlite3.connect("tank_cards.db")
cur = conn.cursor()

cur.execute("""CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY, username TEXT, points INTEGER DEFAULT 0, last_spin INTEGER DEFAULT 0
)""")
cur.execute("""CREATE TABLE IF NOT EXISTS cards (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT,
    nation TEXT DEFAULT 'Не указана',
    rarity TEXT,
    points INTEGER,
    file_id TEXT,
    weight INTEGER
)""")
# Аккуратно добавляем колонку nation в старую базу, если её там ещё нет
try:
    cur.execute("ALTER TABLE cards ADD COLUMN nation TEXT DEFAULT 'Не указана'")
except sqlite3.OperationalError:
    pass

try:
  cur.execute("ALTER TABLE users ADD COLUMN claimed_bp INTEGER DEFAULT 0")
except sqlite3.OperationalError:
  pass

try:
  cur.execute("ALTER TABLE users ADD COLUMN snowflakes INTEGER DEFAULT 0")
except sqlite3.OperationalError:
  pass

try:
  cur.execute("ALTER TABLE users ADD COLUMN spin_count INTEGER DEFAULT 0")
except sqlite3.OperationalError:
  pass

try:
  cur.execute("ALTER TABLE users ADD COLUMN bp_points INTEGER DEFAULT 0")
except sqlite3.OperationalError:
  pass

try:
  cur.execute("ALTER TABLE cards ADD COLUMN unit_type TEXT DEFAULT 'tank'")
except sqlite3.OperationalError:
  pass
cur.execute("""CREATE TABLE IF NOT EXISTS chats (chat_id INTEGER PRIMARY KEY)""")
conn.commit()
cur.execute("""
    CREATE TABLE IF NOT EXISTS camos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        tank_id INTEGER,
        name TEXT,
        rarity TEXT,
        file_id TEXT,
        weight INTEGER DEFAULT 10
    )
""")
cur.execute("""
    CREATE TABLE IF NOT EXISTS user_camos (
        user_id INTEGER,
        camo_id INTEGER,
        equipped INTEGER DEFAULT 0,
        PRIMARY KEY (user_id, camo_id)
    )
""")
conn.commit()
cur.execute("""
    CREATE TABLE IF NOT EXISTS backgrounds (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT,
        rarity TEXT,
        file_id TEXT
    )
""")
cur.execute("""
    CREATE TABLE IF NOT EXISTS user_backgrounds (
        user_id INTEGER,
        bg_id INTEGER,
        equipped INTEGER DEFAULT 0,
        PRIMARY KEY (user_id, bg_id)
    )
""")
conn.commit()
cur.execute("""CREATE TABLE IF NOT EXISTS inventory (
    user_id INTEGER, card_id INTEGER
)""")
cur.execute("""CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY, value INTEGER
)""")
cur.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('cooldown_mins', ?)", (DEFAULT_COOLDOWN,))
conn.commit()

def get_cooldown_seconds() -> int:
    cur.execute("SELECT value FROM settings WHERE key = 'cooldown_mins'")
    mins, = cur.fetchone()
    return mins * 60

def get_bp_info(points: int):
    level = min(points // BP_STEP, BP_MAX_LEVEL)
    if level >= BP_MAX_LEVEL:
        return BP_MAX_LEVEL, BP_MAX_LEVEL * BP_STEP, "🟩🟩🟩🟩🟩🟩🟩🟩🟩🟩 (МАКС.)"
    
    next_lvl_pts = (level + 1) * BP_STEP
    current_in_lvl = points - (level * BP_STEP)
    filled = int((current_in_lvl / BP_STEP) * 10)
    bar = "🟩" * filled + "⬜️" * (10 - filled)
    return level, next_lvl_pts, bar

def claim_bp_rewards(uid: int, current_lvl: int):
  cur.execute("SELECT claimed_bp FROM users WHERE user_id = ?", (uid,))
  row = cur.fetchone()
  claimed = row[0] if row and row[0] is not None else 0

  if current_lvl <= claimed:
    return []

  cur.execute("SELECT id, name, nation, rarity FROM cards WHERE COALESCE(unit_type, 'tank') = 'tank' AND (rarity LIKE '%Редк%' OR rarity LIKE '%редк%')")
  rares = cur.fetchall()

  cur.execute("SELECT id, name, nation, rarity FROM cards WHERE COALESCE(unit_type, 'tank') = 'tank' AND (rarity LIKE '%Эпич%' OR rarity LIKE '%эпич%')")
  epics = cur.fetchall()

  cur.execute("SELECT id, name, nation, rarity FROM cards WHERE COALESCE(unit_type, 'tank') = 'tank' AND (rarity LIKE '%Легенд%' OR rarity LIKE '%легенд%')")
  legs = cur.fetchall()


  cur.execute("SELECT id, name, nation, rarity FROM cards WHERE COALESCE(unit_type, 'tank') = 'tank'")
  all_c = cur.fetchall()
  if not all_c:
    return []
  if not rares:
    rares = all_c
  if not epics:
    epics = all_c
  if not legs:
    legs = all_c

  rewards_given = []

  for lvl in range(claimed + 1, current_lvl + 1):
    if lvl <= 5:
      card = random.choice(rares)
      tag = "🔵 РЕДКАЯ"
    elif lvl <= 15:
      card = random.choice(epics)
      tag = "🟣 ЭПИЧЕСКАЯ"
    else:
      card = random.choice(legs)
      tag = "🟡 ЛЕГЕНДАРНАЯ"
    
    cid, name, nation, rarity = card
    cur.execute("INSERT INTO inventory (user_id, card_id) VALUES (?, ?)", (uid, cid))
    rewards_given.append(f"• **Ур. {lvl}** ({tag}): {name} [{nation}]")

  cur.execute("UPDATE users SET claimed_bp = ? WHERE user_id = ?", (current_lvl, uid))
  conn.commit()
  return rewards_given

def register_user(user_id: int, username: str):
  cur.execute("INSERT OR IGNORE INTO users (user_id, username) VALUES (?, ?)", (user_id, username or "Танкист"))
  conn.commit()

def get_user_name(user_id: int, fallback: str = "Танкист") -> str:
  cur.execute("SELECT username FROM users WHERE user_id = ?", (user_id,))
  row = cur.fetchone()
  uname = ""
  if row:
    uname, = row
  name = uname if uname else (fallback or "Танкист")
  return str(name).replace("_", "\\_").replace("*", "\\*").replace("`", "\\`").replace("[", "\\[")

# Смена игрового ника внутри бота
@dp.message(Command("nick"))
async def change_nick(message: Message):
  uid = message.from_user.id
  register_user(uid, message.from_user.first_name)

  parts = message.text.split(maxsplit=1)
  if len(parts) < 2:
    return await message.reply("Укажите новый ник после команды, например:\n`/nick ТанковыйАс`", parse_mode="Markdown")

  new_nick = parts.pop(1).strip()
  if len(new_nick) < 2 or len(new_nick) > 20:
    return await message.reply("❌ Длина ника должна быть от 2 до 20 символов.")

  clean_nick = new_nick.replace("*", "").replace("_", "").replace("`", "")
  cur.execute("UPDATE users SET username = ? WHERE user_id = ?", (clean_nick, uid))
  conn.commit()
  await message.reply(f"✅ Ваш игровой ник изменён на: **{clean_nick}**", parse_mode="Markdown")


@dp.message(Command("start"))
async def cmd_start(message: Message):
    register_user(message.from_user.id, message.from_user.first_name)
    await message.reply(
        "🎖 **Добро пожаловать в WTCards!**\n\n"
        "Доступные команды:\n"
        "• `танк` или `/tank` — получить случайный танк\n"
        "• `ангар` или `/profile` — посмотреть коллекцию и очки\n"
        "• `топ` или `/top` — рейтинг игроков",
        parse_mode="Markdown"
    )

# Изменение перезарядки в минутах (ТОЛЬКО ДЛЯ АДМИНА)
@dp.message(Command("cd"))
async def set_cooldown(message: Message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split()
    if len(parts) < 2:
        cur_mins = get_cooldown_seconds() // 60
        return await message.reply(f"⏱ Текущий кулдаун: **{cur_mins} мин.**\nЧтобы изменить, напишите: `/cd 30`", parse_mode="Markdown")
    
    num_str = parts.pop(1)
    if not num_str.isdigit():
        return await message.reply("Укажите время в минутах числом, например: `/cd 15`", parse_mode="Markdown")
    
    new_mins = int(num_str)
    cur.execute("UPDATE settings SET value = ? WHERE key = 'cooldown_mins'", (new_mins,))
    conn.commit()
    await message.reply(f"✅ Новая перезарядка установлена: **{new_mins} мин.**", parse_mode="Markdown")

# Добавление новой карточки (ТОЛЬКО ДЛЯ АДМИНА)
@dp.message(F.photo, F.caption.startswith("/add "))
async def add_card(message: Message):
    if message.from_user.id != ADMIN_ID:
        return
    try:
        raw_text = message.caption.replace("/add", "", 1).strip()
        parts = raw_text.split("|")
        name = parts.pop(0).strip()
        nation = parts.pop(0).strip()
        rarity = parts.pop(0).strip()
        points = int(parts.pop(0).strip())
        weight = int(parts.pop(0).strip())
        photo_id = message.photo.pop().file_id

        cur.execute(
            "INSERT INTO cards (name, nation, rarity, points, file_id, weight) VALUES (?, ?, ?, ?, ?, ?)",
            (name, nation, rarity, points, photo_id, weight)
        )
        conn.commit()
        await message.reply(
            f"✅ Карточка добавлена!\n"
            f"🚜 **{name}** | {nation} | {rarity} | +{points} очк.",
            parse_mode="Markdown"
        )
    except Exception:
        await message.reply(
            "❌ Ошибка! Прикрепите фото и напишите в подписи 5 параметров:\n"
            "`/add Название | Нация | Редкость | Очки | Шанс`\n\n"
            "Пример:\n`/add Т-34-85 | СССР 🚩 | Обычный ⚪️ | 100 | 95`",
            parse_mode="Markdown"
        )
# Добавление камуфляжа в сундук кастомизации (ТОЛЬКО ДЛЯ АДМИНА)
@dp.message(F.photo, F.caption.startswith("/add_camo"))
async def add_camo(message: Message):
  if message.from_user.id != ADMIN_ID:
    return
  try:
    raw = message.caption.replace("/add_camo", "", 1).strip()
    parts = [p.strip() for p in raw.split("|")]
    tank_id = int(parts.pop(0))
    name, rarity = parts.pop(0), parts.pop(0)
    weight = int(parts.pop(0))
    file_id = message.photo.pop().file_id

    cur.execute("SELECT name FROM cards WHERE id = ? AND COALESCE(unit_type, 'tank') = 'tank'", (tank_id,))
    t_row = cur.fetchone()
    if not t_row:
      return await message.reply(f"❌ Танк с ID `{tank_id}` не найден в базе! Посмотрите нужный ID через `/list`.", parse_mode="Markdown")

    tank_name, = t_row
    cur.execute(
        "INSERT INTO camos (tank_id, name, rarity, file_id, weight) VALUES (?, ?, ?, ?, ?)",
        (tank_id, name, rarity, file_id, weight)
    )
    conn.commit()
    await message.reply(
        f"🎨 Камуфляж **{name}** добавлен в сундук кастомизации!\n"
        f"🚜 **Для танка:** {tank_name} (ID: {tank_id})\n"
        f"✨ **Редкость:** {rarity} | **Шанс:** {weight}",
        parse_mode="Markdown"
    )
  except Exception:
    await message.reply(
        "❌ Ошибка! Прикрепите фото танка в камуфляже и напишите:\n"
        "`/add_camo ID_танка | Название камуфляжа | Редкость | Шанс`\n\n"
        "Пример:\n`/add_camo 12 | Зимний охотник | Эпический 🟣 | 25`",
        parse_mode="Markdown"
    )
# Добавление фона профиля (ТОЛЬКО ДЛЯ АДМИНА)
@dp.message(F.photo, F.caption.startswith("/add_bg"))
async def add_bg(message: Message):
  if message.from_user.id != ADMIN_ID:
    return
  try:
    raw = message.caption.replace("/add_bg", "", 1).strip()
    parts = [p.strip() for p in raw.split("|")]
    name, rarity = parts.pop(0), parts.pop(0)
    file_id = message.photo.pop().file_id

    cur.execute("INSERT INTO backgrounds (name, rarity, file_id) VALUES (?, ?, ?)", (name, rarity, file_id))
    conn.commit()
    await message.reply(
        f"🖼 Фон профиля **{name}** ({rarity}) добавлен в базу!\n"
        f"🎁 Он будет автоматически предложен игрокам, собравшим все эксклюзивные танки.",
        parse_mode="Markdown"
    )
  except Exception:
    await message.reply(
        "❌ Ошибка! Прикрепите картинку фона и напишите:\n"
        "`/add_bg Название фона | Редкость`\n\n"
        "Пример:\n`/add_bg Новогодний штаб 2027 | Эксклюзивный ❄️`",
        parse_mode="Markdown"
    )

# Добавление вертолёта в сундук (ТОЛЬКО ДЛЯ АДМИНА)
@dp.message(F.photo, F.caption.startswith("/add_heli"))
async def add_heli(message: Message):
  if message.from_user.id != ADMIN_ID:
    return
  try:
    raw = message.caption.replace("/add_heli", "", 1).strip()
    parts = [p.strip() for p in raw.split("|")]
    name, nation, rarity = parts.pop(0), parts.pop(0), parts.pop(0)
    pts, weight = int(parts.pop(0)), int(parts.pop(0))
    file_id = message.photo.pop().file_id

    cur.execute(
        "INSERT INTO cards (name, nation, rarity, points, file_id, weight, unit_type) VALUES (?, ?, ?, ?, ?, ?, 'heli')",
        (name, nation, rarity, pts, file_id, weight)
    )
    conn.commit()
    await message.reply(f"🚁 Вертолёт **{name}** [{nation}] добавлен в сундук! (Редкость: {rarity}, Очки: {pts}, Шанс: {weight})", parse_mode="Markdown")
  except Exception:
    await message.reply(
        "❌ Ошибка! Прикрепите фото вертолёта и напишите:\n"
        "`/add_heli Название | Нация | Редкость | Очки | Шанс`\n\n"
        "Пример:\n`/add_heli Ка-52 Аллигатор | СССР 🚩 | Легендарный 🟡 | 10000 | 5`",
        parse_mode="Markdown"
    )        
# Добавление самолёта в сундук (ТОЛЬКО ДЛЯ АДМИНА)
@dp.message(F.photo, F.caption.startswith("/add_plane"))
async def add_plane(message: Message):
  if message.from_user.id != ADMIN_ID:
    return
  try:
    raw = message.caption.replace("/add_plane", "", 1).strip()
    parts = [p.strip() for p in raw.split("|")]
    name, nation, rarity = parts.pop(0), parts.pop(0), parts.pop(0)
    pts, weight = int(parts.pop(0)), int(parts.pop(0))
    file_id = message.photo.pop().file_id

    cur.execute(
        "INSERT INTO cards (name, nation, rarity, points, file_id, weight, unit_type) VALUES (?, ?, ?, ?, ?, ?, 'plane')",
        (name, nation, rarity, pts, file_id, weight)
    )
    conn.commit()
    await message.reply(f"✈️ Самолёт **{name}** [{nation}] добавлен в сундук! (Редкость: {rarity}, Очки: {pts}, Шанс: {weight})", parse_mode="Markdown")
  except Exception:
    await message.reply(
        "❌ Ошибка! Прикрепите фото самолёта и напишите:\n"
        "`/add_plane Название | Нация | Редкость | Очки | Шанс`\n\n"
        "Пример:\n`/add_plane МиГ-29 | СССР 🚩 | Эпический 🟣 | 5000 | 15`",
        parse_mode="Markdown"
    )

# Быстрая установка/смена НАЦИИ по ID карточки (ТОЛЬКО ДЛЯ АДМИНА)
@dp.message(Command("nation"))
async def set_nation(message: Message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split(maxsplit=2)
    if len(parts) < 3 or not parts[1].isdigit():
        return await message.reply(
            "Укажите ID карточки и нацию, например:\n`/nation 1 СССР 🚩`",
            parse_mode="Markdown"
        )
    card_id = int(parts[1])
    new_nation = parts[2].strip()
    cur.execute("UPDATE cards SET nation = ? WHERE id = ?", (new_nation, card_id))
    conn.commit()
    await message.reply(f"🌍 Нация карточки **#{card_id}** обновлена на: **{new_nation}**", parse_mode="Markdown")

# Полное редактирование карточки по ID (ТОЛЬКО ДЛЯ АДМИНА)
@dp.message(Command("edit"))
async def edit_card(message: Message):
    if message.from_user.id != ADMIN_ID:
        return
    try:
        raw_text = message.text.replace("/edit", "", 1).strip()
        parts = raw_text.split("|")
        card_id = int(parts.pop(0).strip())
        name = parts.pop(0).strip()
        nation = parts.pop(0).strip()
        rarity = parts.pop(0).strip()
        points = int(parts.pop(0).strip())
        weight = int(parts.pop(0).strip())

        cur.execute(
            "UPDATE cards SET name = ?, nation = ?, rarity = ?, points = ?, weight = ? WHERE id = ?",
            (name, nation, rarity, points, weight, card_id)
        )
        conn.commit()
        await message.reply(
            f"✏️ Карточка **#{card_id}** обновлена!\n"
            f"🚜 **{name}** | {nation} | {rarity} | +{points} очк. | шанс: {weight}",
            parse_mode="Markdown"
        )
    except Exception:
        await message.reply(
            "❌ Ошибка формата! Пишите так:\n"
            "`/edit ID | Название | Нация | Редкость | Очки | Шанс`\n\n"
            "Пример:\n`/edit 1 | Т-34-85 | СССР 🚩 | Обычный ⚪️ | 150 | 95`",
            parse_mode="Markdown"
        )

# Просмотр списка всех карточек с ID (ТОЛЬКО ДЛЯ АДМИНА)
def build_list_page(page: int = 0):
  cur.execute("SELECT id, name, nation, rarity, points, weight FROM cards")
  rows = cur.fetchall()
  if not rows:
    return "База карточек пуста.", None

  per_page = 20
  total_pages = (len(rows) - 1) // per_page + 1
  page = max(0, min(page, total_pages - 1))

  start = page * per_page
  chunk = rows[start:start + per_page]

  lines = [
      f"🆔 {cid} — {name} [{nation}] ({rarity}) | +{pts} очк. | шанс: {weight}"
      for cid, name, nation, rarity, pts, weight in chunk
  ]
  text = f"📋 Список карточек (Стр. {page + 1}/{total_pages}, всего: {len(rows)}):\n\n" + "\n".join(lines)

  buttons = []
  if page > 0:
    buttons.append(InlineKeyboardButton(text="⬅️ Назад", callback_data=f"list_page:{page - 1}"))
  if page < total_pages - 1:
    buttons.append(InlineKeyboardButton(text="Вперёд ➡️", callback_data=f"list_page:{page + 1}"))

  kb = InlineKeyboardMarkup(inline_keyboard=[buttons]) if buttons else None
  return text, kb

# Просмотр списка всех карточек со страницами (ТОЛЬКО ДЛЯ АДМИНА)
@dp.message(Command("list"))
async def list_cards(message: Message):
  if message.from_user.id != ADMIN_ID:
    return
  text, kb = build_list_page(0)
  await message.reply(text, reply_markup=kb)

@dp.callback_query(F.data.startswith("list_page:"))
async def cb_list_page(callback: CallbackQuery):
  if callback.from_user.id != ADMIN_ID:
    return await callback.answer("Недоступно", show_alert=True)
  page = int(callback.data.split(":")[1])
  text, kb = build_list_page(page)
  await callback.message.edit_text(text, reply_markup=kb)
  await callback.answer()

# Удаление карточки по ID (ТОЛЬКО ДЛЯ АДМИНА)
@dp.message(Command("del"))
async def delete_card(message: Message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split()
    if len(parts) < 2:
        return await message.reply("Укажите номер карточки, например: /del 1")
    num_str = parts.pop(1)
    if not num_str.isdigit():
        return await message.reply("Номер должен быть числом, например: /del 1")
    
    card_id = int(num_str)
    cur.execute("DELETE FROM cards WHERE id = ?", (card_id,))
    cur.execute("DELETE FROM inventory WHERE card_id = ?", (card_id,))
    conn.commit()
    await message.reply(f"🗑 Карточка #{card_id} удалена!")

# Выбивание танка (крутка)
# Выбивание танка (крутка)
@dp.message(Command("tank"))
@dp.message(F.text.lower().in_({"танк", "крутить", "карточка"}))
async def spin_tank(message: Message):
  uid = message.from_user.id
  register_user(uid, message.from_user.first_name)

  cur.execute("SELECT id, name, nation, rarity, points, file_id, weight FROM cards WHERE COALESCE(unit_type, 'tank') = 'tank'")
  all_cards = cur.fetchall()
  if not all_cards:
    return await message.reply("⚙️ В базе пока нет танков. Админ скоро добавит карточки!")

  cur.execute("SELECT last_spin FROM users WHERE user_id = ?", (uid,))
  last_spin, = cur.fetchone()
  now = int(time.time())
  cooldown_sec = get_cooldown_seconds()

  if now - last_spin < cooldown_sec:
    rem = cooldown_sec - (now - last_spin)
    hours, mins = rem // 3600, (rem % 3600) // 60
    secs = rem % 60
    if hours > 0:
      time_str = f"{hours} ч. {mins} мин."
    elif mins > 0:
      time_str = f"{mins} мин. {secs} сек."
    else:
      time_str = f"{secs} сек."
    return await message.reply(f"⏳ Перезарядка! Следующий танк через **{time_str}**", parse_mode="Markdown")

  weights_list = [w for _, _, _, _, _, _, w in all_cards]
  chosen_list = random.choices(all_cards, weights=weights_list, k=1)
  card_id, name, nation, rarity, pts, file_id, _ = chosen_list.pop()

  cur.execute("SELECT points, COALESCE(bp_points, 0) FROM users WHERE user_id = ?", (uid,))
  old_pts, old_bp_pts = cur.fetchone()
  old_lvl, _, _ = get_bp_info(old_bp_pts)

  new_pts = old_pts + pts
  new_bp_pts = old_bp_pts + pts
  new_lvl, _, _ = get_bp_info(new_bp_pts)

  cur.execute("SELECT COALESCE(spin_count, 0) FROM users WHERE user_id = ?", (uid,))
  row_sc = cur.fetchone()
  new_spin_count = (row_sc[0] if row_sc else 0) + 1

  bonus_snow = 0
  bonus_text = ""
  if new_spin_count % 10 == 0:
    bonus_snow = random.randint(100, 50000)
    bonus_text = f"\n🎁 **БОНУС ЗА АКТИВНОСТЬ ({new_spin_count}-я крутка):** +{bonus_snow:,} ❄️".replace(",", " ")

  snow_gain = pts * SNOWFLAKE_MULT
  total_snow_add = snow_gain + bonus_snow
  cur.execute(
      "UPDATE users SET last_spin = ?, points = ?, bp_points = ?, snowflakes = COALESCE(snowflakes, 0) + ?, spin_count = ? WHERE user_id = ?",
      (now, new_pts, new_bp_pts, total_snow_add, new_spin_count, uid)
  )

  cur.execute("INSERT INTO inventory (user_id, card_id) VALUES (?, ?)", (uid, card_id))
  conn.commit()

  lvl_up_text = ""
  if new_lvl > old_lvl:
    lvl_up_text = f"\n\n🎉 **НОВЫЙ УРОВЕНЬ БОЕВОГО ПРОПУСКА: {new_lvl} ур.!**"

  safe_card_name = str(name).replace("_", "\\_").replace("*", "\\*").replace("`", "\\`").replace("[", "\\[")

  caption = (
      f"🎖 **Новая боевая машина!**\n\n"
      f"🚜 **Техника:** {safe_card_name}\n"
      f"🌍 **Нация:** {nation}\n"
      f"✨ **Редкость:** {rarity}\n"
      f"🏆 **Очки:** +{pts}\n"
      f"❄️ **Снежинки:** +{snow_gain}{bonus_text}{lvl_up_text}"
  )
  try:
    await message.reply_photo(photo=file_id, caption=caption, parse_mode="Markdown")
  except Exception:
    await message.reply_photo(photo=file_id, caption=caption.replace("*", "").replace("\\", ""))

RARITY_CONFIG = [
    ("common", "⚪️ Обычные", "%Обыч%", "%обыч%"),
    ("rare", "🔵 Редкие", "%Редк%", "%редк%"),
    ("epic", "🟣 Эпические", "%Эпич%", "%эпич%"),
    ("legend", "🟡 Легендарные", "%Легенд%", "%легенд%"),
    ("exclusive", "❄️ Эксклюзивные", "%Эксклюз%", "%эксклюз%")
]

def get_rarity_info(r_code: str):
  for code, label, pat1, pat2 in RARITY_CONFIG:
    if code == r_code:
      return label, pat1, pat2
  return "⚪️ Обычные", "%Обыч%", "%обыч%"

def build_hangar_page(uid: int, first_name: str, page: int = 0):
  safe_name = first_name.replace("_", "\\_").replace("*", "\\*").replace("`", "\\`").replace("[", "\\[")
  cur.execute("SELECT points, COALESCE(bp_points, 0), COALESCE(snowflakes, 0) FROM users WHERE user_id = ?", (uid,))
  points, bp_points, snowflakes = cur.fetchone()
  bp_lvl, next_pts, bp_bar = get_bp_info(bp_points)

  cur.execute("""
      SELECT c.name, c.nation, c.rarity, COUNT(i.card_id)
      FROM inventory i JOIN cards c ON i.card_id = c.id
      WHERE i.user_id = ? GROUP BY c.id
  """, (uid,))
  rows = cur.fetchall()

  per_page = 5
  if not rows:
    inv_text = "Пока пусто. Напишите «танк»!"
    kb = None
    page_header = ""
  else:
    total_pages = (len(rows) - 1) // per_page + 1
    page = max(0, min(page, total_pages - 1))
    start = page * per_page
    chunk = rows[start:start + per_page]

    inv_lines = [f"• **{name}** [{nation}] ({rarity}) — {cnt} шт." for name, nation, rarity, cnt in chunk]
    inv_text = "\n".join(inv_lines)
    page_header = f" (Стр. {page + 1}/{total_pages})"

    nav_buttons = []
    if page > 0:
      nav_buttons.append(InlineKeyboardButton(text="⬅️ Назад", callback_data=f"hangar_page:{uid}:{page - 1}"))
    if page < total_pages - 1:
      nav_buttons.append(InlineKeyboardButton(text="Вперёд ➡️", callback_data=f"hangar_page:{uid}:{page + 1}"))

    kb_rows = []
    if nav_buttons:
      kb_rows.append(nav_buttons)
    kb_rows.append([InlineKeyboardButton(text="🖼 Посмотреть карточки", callback_data=f"rar_menu:{uid}")])
    kb_rows.append([InlineKeyboardButton(text="♻️ Обменять повторки", callback_data=f"melt_list:{uid}:0")])
    kb_rows.append([InlineKeyboardButton(text="🎨 Кастомизация", callback_data=f"cust_menu:{uid}")])
    kb = InlineKeyboardMarkup(inline_keyboard=kb_rows)

  text = (
      f"👤 **Танкист:** {get_user_name(uid, first_name)}\n"
      f"🏆 **Очки:** {points}\n"
      f"❄️ **Снежинки:** {snowflakes}\n"
      f"🎖 **БП «НОВОГОДНИЙ ЗАЛП»:** {bp_lvl}/{BP_MAX_LEVEL} ур. ({bp_points}/{next_pts})\n"
      f"{bp_bar}\n\n"
      f"🚜 **Ваш ангар{page_header}:**\n{inv_text}"
  )
  cur.execute("""
      SELECT b.file_id FROM user_backgrounds ub
      JOIN backgrounds b ON ub.bg_id = b.id
      WHERE ub.user_id = ? AND ub.equipped = 1
      LIMIT 1
  """, (uid,))
  bg_row = cur.fetchone()
  bg_file_id = None
  if bg_row:
    bg_file_id, = bg_row
  return text, kb, bg_file_id

async def send_or_edit_profile(msg_or_cb, uid: int, first_name: str, page: int = 0, is_edit: bool = False):
  text, kb, bg_file_id = build_hangar_page(uid, first_name, page)
  if not is_edit:
    if bg_file_id:
      await msg_or_cb.reply_photo(photo=bg_file_id, caption=text, reply_markup=kb, parse_mode="Markdown")
    else:
      await msg_or_cb.reply(text, reply_markup=kb, parse_mode="Markdown")
  else:
    msg = msg_or_cb.message
    if bg_file_id:
      if msg.photo:
        await msg.edit_caption(caption=text, reply_markup=kb, parse_mode="Markdown")
      else:
        await msg.delete()
        await msg.answer_photo(photo=bg_file_id, caption=text, reply_markup=kb, parse_mode="Markdown")
    else:
      if msg.photo:
        await msg.delete()
        await msg.answer(text, reply_markup=kb, parse_mode="Markdown")
      else:
        await msg.edit_text(text, reply_markup=kb, parse_mode="Markdown")

def build_type_menu(uid: int):
  # Считаем уникальные единицы у игрока
  cur.execute("SELECT COUNT(DISTINCT c.id) FROM inventory i JOIN cards c ON i.card_id = c.id WHERE i.user_id = ? AND COALESCE(c.unit_type, 'tank') = 'tank'", (uid,))
  t_cnt, = cur.fetchone()
  cur.execute("SELECT COUNT(DISTINCT c.id) FROM inventory i JOIN cards c ON i.card_id = c.id WHERE i.user_id = ? AND c.unit_type = 'plane'", (uid,))
  p_cnt, = cur.fetchone()
  cur.execute("SELECT COUNT(DISTINCT c.id) FROM inventory i JOIN cards c ON i.card_id = c.id WHERE i.user_id = ? AND c.unit_type = 'heli'", (uid,))
  h_cnt, = cur.fetchone()

  # Считаем сколько всего карт каждого типа добавлено в игру
  cur.execute("SELECT COUNT(*) FROM cards WHERE COALESCE(unit_type, 'tank') = 'tank'")
  t_total, = cur.fetchone()
  cur.execute("SELECT COUNT(*) FROM cards WHERE unit_type = 'plane'")
  p_total, = cur.fetchone()
  cur.execute("SELECT COUNT(*) FROM cards WHERE unit_type = 'heli'")
  h_total, = cur.fetchone()

  kb = InlineKeyboardMarkup(inline_keyboard=[
      [InlineKeyboardButton(text=f"🚜 Танки ({t_cnt}/{t_total})", callback_data=f"rar_tanks:{uid}")],
      [InlineKeyboardButton(text=f"✈️ Самолёты ({p_cnt}/{p_total})", callback_data=f"unit_list:{uid}:plane:0")],
      [InlineKeyboardButton(text=f"🚁 Вертолёты ({h_cnt}/{h_total})", callback_data=f"unit_list:{uid}:heli:0")],
      [InlineKeyboardButton(text="🔙 Вернуться в профиль", callback_data=f"hangar_back:{uid}")]
  ])
  text = (
      "🗂 **Каталог вашей техники**\n\n"
      f"• 🚜 **Танки:** {t_cnt} из {t_total}\n"
      f"• ✈️ **Самолёты:** {p_cnt} из {p_total}\n"
      f"• 🚁 **Вертолёты:** {h_cnt} из {h_total}\n\n"
      "Выберите категорию, чтобы открыть ангар:"
  )
  return text, kb

def build_tank_rarity_menu(uid: int):
  kb_rows = []
  summary_lines = []

  for code, label, pat1, pat2 in RARITY_CONFIG:
    cur.execute("""
        SELECT COUNT(*) FROM cards
        WHERE COALESCE(unit_type, 'tank') = 'tank' AND (rarity LIKE ? OR rarity LIKE ?)
    """, (pat1, pat2))
    total_cnt, = cur.fetchone()

    cur.execute("""
        SELECT COUNT(DISTINCT c.id) FROM inventory i JOIN cards c ON i.card_id = c.id
        WHERE i.user_id = ? AND COALESCE(c.unit_type, 'tank') = 'tank' AND (c.rarity LIKE ? OR c.rarity LIKE ?)
    """, (uid, pat1, pat2))
    owned_cnt, = cur.fetchone()

    left_cnt = max(0, total_cnt - owned_cnt)
    status = "✅ собраны все!" if total_cnt > 0 and left_cnt == 0 else f"осталось {left_cnt}"
    summary_lines.append(f"• **{label}:** {owned_cnt} из {total_cnt} *({status})*")
    kb_rows.append([InlineKeyboardButton(text=f"{label}: {owned_cnt}/{total_cnt} (ост. {left_cnt})", callback_data=f"rar_list:{uid}:{code}:0")])

  kb_rows.append([InlineKeyboardButton(text="🔙 Назад к выбору техники", callback_data=f"rar_menu:{uid}")])
  kb = InlineKeyboardMarkup(inline_keyboard=kb_rows)
  text = "🚜 **Танки по редкостям**\n\n" + "\n".join(summary_lines) + "\n\nВыберите редкость:"
  return text, kb

def build_rarity_list_page(uid: int, r_code: str, page: int = 0):
  label, pat1, pat2 = get_rarity_info(r_code)
  cur.execute("""
      SELECT c.id, c.name, c.nation, COUNT(i.card_id)
      FROM inventory i JOIN cards c ON i.card_id = c.id
      WHERE i.user_id = ? AND COALESCE(c.unit_type, 'tank') = 'tank' AND (c.rarity LIKE ? OR c.rarity LIKE ?)
      GROUP BY c.id ORDER BY c.id ASC
  """, (uid, pat1, pat2))
  rows = cur.fetchall()


  per_page = 10
  if not rows:
    inv_text = "Пока пусто. Напишите «танк»!"
    kb = None
    page_header = ""
  else:
    total_pages = (len(rows) - 1) // per_page + 1
    page = max(0, min(page, total_pages - 1))
    start = page * per_page
    chunk = rows[start:start + per_page]

    inv_lines = [f"• **{name}** [{nation}] ({rarity}) — {cnt} шт." for name, nation, rarity, cnt in chunk]
    inv_text = "\n".join(inv_lines)
    page_header = f" (Стр. {page + 1}/{total_pages})"

    nav_buttons = []
    if page > 0:
      nav_buttons.append(InlineKeyboardButton(text="⬅️ Назад", callback_data=f"hangar_page:{uid}:{page - 1}"))
    if page < total_pages - 1:
      nav_buttons.append(InlineKeyboardButton(text="Вперёд ➡️", callback_data=f"hangar_page:{uid}:{page + 1}"))

    kb_rows = []
    if nav_buttons:
      kb_rows.append(nav_buttons)
    kb_rows.append([InlineKeyboardButton(text="🖼 Посмотреть карточки", callback_data=f"rar_menu:{uid}")])
    kb = InlineKeyboardMarkup(inline_keyboard=kb_rows)

  text = (
      f"👤 **Танкист:** {first_name}\n"
      f"🏆 **Очки:** {points}\n"
      f"🎖 **Боевой пропуск:** {bp_lvl}/{BP_MAX_LEVEL} ур. ({points}/{next_pts})\n"
      f"{bp_bar}\n\n"
      f"🚜 **Ваш ангар{page_header}:**\n{inv_text}"
  )
  return text, kb

def build_rarity_list_page(uid: int, r_code: str, page: int = 0):
  label, pat1, pat2 = get_rarity_info(r_code)
  cur.execute("""
      SELECT c.id, c.name, c.nation, COUNT(i.card_id)
      FROM inventory i JOIN cards c ON i.card_id = c.id
      WHERE i.user_id = ? AND COALESCE(c.unit_type, 'tank') = 'tank' AND (c.rarity LIKE ? OR c.rarity LIKE ?)
      GROUP BY c.id ORDER BY c.id ASC
  """, (uid, pat1, pat2))
  rows = cur.fetchall()

  if not rows:
    kb = InlineKeyboardMarkup(inline_keyboard=[
         [InlineKeyboardButton(text="🔙 К выбору редкости", callback_data=f"rar_tanks:{uid}")]
    ])
    return f"{label}\n\nУ вас пока нет танков этой редкости.", kb

  per_page = 10
  total_pages = (len(rows) - 1) // per_page + 1
  page = max(0, min(page, total_pages - 1))
  start = page * per_page
  chunk = rows[start:start + per_page]

  lines = []
  kb_rows = []
  temp_row = []

  for idx, (cid, name, nation, cnt) in enumerate(chunk, start=start + 1):
    lines.append(f"{idx}. **{name}** [{nation}] — {cnt} шт.")
    btn_text = name if len(name) <= 18 else name[:16] + ".."
    temp_row.append(InlineKeyboardButton(text=f"🚜 {btn_text}", callback_data=f"view_card:{uid}:{r_code}:{page}:{cid}"))
    if len(temp_row) == 2:
      kb_rows.append(temp_row)
      temp_row = []

  if temp_row:
    kb_rows.append(temp_row)

  nav_buttons = []
  if page > 0:
    nav_buttons.append(InlineKeyboardButton(text="⬅️ Назад", callback_data=f"rar_list:{uid}:{r_code}:{page - 1}"))
  if page < total_pages - 1:
    nav_buttons.append(InlineKeyboardButton(text="Вперёд ➡️", callback_data=f"rar_list:{uid}:{r_code}:{page + 1}"))
  if nav_buttons:
    kb_rows.append(nav_buttons)

  kb_rows.append([InlineKeyboardButton(text="🔙 К выбору редкости", callback_data=f"rar_tanks:{uid}")])
  kb = InlineKeyboardMarkup(inline_keyboard=kb_rows)

  text = (
      f"{label} (Стр. {page + 1}/{total_pages})\n"
      f"Нажмите на кнопку с названием танка, чтобы посмотреть карточку:\n\n" + "\n".join(lines)
  )
  return text, kb

# Профиль и ангар со страницами
@dp.message(Command("profile"))
@dp.message(F.text.lower().in_({"ангар", "профиль"}))
async def my_hangar(message: Message):
  uid = message.from_user.id
  register_user(uid, message.from_user.first_name)
  await send_or_edit_profile(message, uid, message.from_user.first_name, 0, is_edit=False)

@dp.callback_query(F.data.startswith("hangar_page:"))
async def cb_hangar_page(callback: CallbackQuery):
  _, target_uid_str, page_str = callback.data.split(":")
  target_uid = int(target_uid_str)
  if callback.from_user.id != target_uid:
    return await callback.answer("Это ангар другого игрока!", show_alert=True)

  page = int(page_str)
  await send_or_edit_profile(callback, target_uid, callback.from_user.first_name, page, is_edit=True)
  await callback.answer()

@dp.callback_query(F.data.startswith("cust_menu:"))
async def cb_cust_menu(callback: CallbackQuery):
  _, target_uid_str = callback.data.split(":")
  target_uid = int(target_uid_str)
  if callback.from_user.id != target_uid:
    return await callback.answer("Это ангар другого игрока!", show_alert=True)

  cur.execute("""
      SELECT b.id, b.name, b.rarity, ub.equipped
      FROM user_backgrounds ub
      JOIN backgrounds b ON ub.bg_id = b.id
      WHERE ub.user_id = ?
  """, (target_uid,))
  bgs = cur.fetchall()

  kb_rows = []
  lines = ["🎨 **Кастомизация профиля**\n"]

  if not bgs:
    lines.append("У вас пока нет фонов профиля.\n💡 *Соберите все эксклюзивные танки в ивенте, чтобы получить уникальный новогодний фон!*")
  else:
    lines.append("🖼 **Ваши фоны профиля:**")
    for bg_id, b_name, b_rar, is_eq in bgs:
      status = "✅ [Надет]" if is_eq else ""
      lines.append(f"• **{b_name}** ({b_rar}) {status}")
      if is_eq:
        kb_rows.append([InlineKeyboardButton(text=f"🔄 Снять «{b_name[:18]}»", callback_data=f"set_bg:{target_uid}:0")])
      else:
        kb_rows.append([InlineKeyboardButton(text=f"🖼 Надеть «{b_name[:18]}»", callback_data=f"set_bg:{target_uid}:{bg_id}")])

  kb_rows.append([InlineKeyboardButton(text="🔙 Вернуться в профиль", callback_data=f"hangar_back:{target_uid}")])
  kb = InlineKeyboardMarkup(inline_keyboard=kb_rows)
  text = "\n".join(lines)

  if callback.message.photo:
    await callback.message.edit_caption(caption=text, reply_markup=kb, parse_mode="Markdown")
  else:
    await callback.message.edit_text(text, reply_markup=kb, parse_mode="Markdown")
  await callback.answer()

@dp.callback_query(F.data.startswith("set_bg:"))
async def cb_set_bg(callback: CallbackQuery):
  _, target_uid_str, bg_id_str = callback.data.split(":")
  target_uid = int(target_uid_str)
  if callback.from_user.id != target_uid:
    return await callback.answer("Это ангар другого игрока!", show_alert=True)

  bg_id = int(bg_id_str)
  cur.execute("UPDATE user_backgrounds SET equipped = 0 WHERE user_id = ?", (target_uid,))
  if bg_id > 0:
    cur.execute("UPDATE user_backgrounds SET equipped = 1 WHERE user_id = ? AND bg_id = ?", (target_uid, bg_id))
  conn.commit()

  await send_or_edit_profile(callback, target_uid, callback.from_user.first_name, 0, is_edit=True)
  await callback.answer("🖼 Обложка профиля обновлена!")

@dp.callback_query(F.data.startswith("hangar_back:"))
async def cb_hangar_back(callback: CallbackQuery):
  _, target_uid_str = callback.data.split(":")
  target_uid = int(target_uid_str)
  if callback.from_user.id != target_uid:
    return await callback.answer("Это ангар другого игрока!", show_alert=True)

  await send_or_edit_profile(callback, target_uid, callback.from_user.first_name, 0, is_edit=True)
  await callback.answer()

def build_unit_list_page(uid: int, u_type: str, page: int = 0):
  title_map = {"plane": "✈️ **Ваши самолёты**", "heli": "🚁 **Ваши вертолёты**"}
  u_title = title_map.get(u_type, "Техника")

  cur.execute("""
      SELECT c.id, c.name, c.nation, c.rarity, COUNT(i.card_id)
      FROM inventory i JOIN cards c ON i.card_id = c.id
      WHERE i.user_id = ? AND c.unit_type = ?
      GROUP BY c.id ORDER BY c.points DESC, c.id ASC
  """, (uid, u_type))
  rows = cur.fetchall()

  if not rows:
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Назад к выбору техники", callback_data=f"rar_menu:{uid}")]
    ])
    return f"{u_title}\n\nВ этом разделе пока пусто. Открывайте сундуки в магазине ивента!", kb

  per_page = 10
  total_pages = (len(rows) - 1) // per_page + 1
  page = max(0, min(page, total_pages - 1))
  start = page * per_page
  chunk = rows[start:start + per_page]

  lines = []
  kb_rows = []
  temp_row = []

  for idx, (cid, name, nation, rarity, cnt) in enumerate(chunk, start=start + 1):
    lines.append(f"{idx}. **{name}** [{nation}] ({rarity}) — {cnt} шт.")
    btn_name = name if len(name) <= 18 else name[:16] + ".."
    temp_row.append(InlineKeyboardButton(text=f"🖼 {btn_name}", callback_data=f"view_card:{uid}:unit_{u_type}:{page}:{cid}"))
    if len(temp_row) == 2:
      kb_rows.append(temp_row)
      temp_row = []

  if temp_row:
    kb_rows.append(temp_row)

  nav = []
  if page > 0:
    nav.append(InlineKeyboardButton(text="⬅️ Назад", callback_data=f"unit_list:{uid}:{u_type}:{page - 1}"))
  if page < total_pages - 1:
    nav.append(InlineKeyboardButton(text="Вперёд ➡️", callback_data=f"unit_list:{uid}:{u_type}:{page + 1}"))
  if nav:
    kb_rows.append(nav)

  kb_rows.append([InlineKeyboardButton(text="🔙 Назад к выбору техники", callback_data=f"rar_menu:{uid}")])
  kb = InlineKeyboardMarkup(inline_keyboard=kb_rows)
  text = f"{u_title} (Стр. {page + 1}/{total_pages})\n\n" + "\n".join(lines) + "\n\nНажмите на название, чтобы открыть фото:"
  return text, kb

@dp.callback_query(F.data.startswith("rar_menu:"))
async def cb_rar_menu(callback: CallbackQuery):
  _, target_uid_str = callback.data.split(":")
  target_uid = int(target_uid_str)
  if callback.from_user.id != target_uid:
    return await callback.answer("Это ангар другого игрока!", show_alert=True)
  text, kb = build_type_menu(target_uid)
  await callback.message.edit_text(text, reply_markup=kb, parse_mode="Markdown")
  await callback.answer()

@dp.callback_query(F.data.startswith("rar_tanks:"))
async def cb_rar_tanks(callback: CallbackQuery):
  _, target_uid_str = callback.data.split(":")
  target_uid = int(target_uid_str)
  if callback.from_user.id != target_uid:
    return await callback.answer("Это ангар другого игрока!", show_alert=True)
  text, kb = build_tank_rarity_menu(target_uid)
  await callback.message.edit_text(text, reply_markup=kb, parse_mode="Markdown")
  await callback.answer()

@dp.callback_query(F.data.startswith("unit_list:"))
async def cb_unit_list(callback: CallbackQuery):
  _, target_uid_str, u_type, page_str = callback.data.split(":")
  target_uid = int(target_uid_str)
  if callback.from_user.id != target_uid:
    return await callback.answer("Это ангар другого игрока!", show_alert=True)
  text, kb = build_unit_list_page(target_uid, u_type, int(page_str))
  await callback.message.edit_text(text, reply_markup=kb, parse_mode="Markdown")
  await callback.answer()

@dp.callback_query(F.data.startswith("rar_list:"))
async def cb_rar_list(callback: CallbackQuery):
  _, target_uid_str, r_code, page_str = callback.data.split(":")
  target_uid = int(target_uid_str)
  if callback.from_user.id != target_uid:
    return await callback.answer("Это ангар другого игрока!", show_alert=True)

  if r_code.startswith("unit_"):
    u_type = r_code.replace("unit_", "")
    text, kb = build_unit_list_page(target_uid, u_type, int(page_str))
  else:
    text, kb = build_rarity_list_page(target_uid, r_code, int(page_str))

  if callback.message.photo:
    await callback.message.delete()
    await callback.message.answer(text, reply_markup=kb, parse_mode="Markdown")
  else:
    await callback.message.edit_text(text, reply_markup=kb, parse_mode="Markdown")
  await callback.answer()

@dp.callback_query(F.data.startswith("view_card:"))
async def cb_view_card(callback: CallbackQuery):
  _, target_uid_str, r_code, page_str, cid_str = callback.data.split(":")
  target_uid = int(target_uid_str)
  if callback.from_user.id != target_uid:
    return await callback.answer("Это ангар другого игрока!", show_alert=True)

  cid = int(cid_str)
  cur.execute("""
      SELECT c.name, c.nation, c.rarity, c.points, c.file_id, COALESCE(c.unit_type, 'tank'), COUNT(i.card_id)
      FROM inventory i JOIN cards c ON i.card_id = c.id
      WHERE i.user_id = ? AND c.id = ? GROUP BY c.id
  """, (target_uid, cid))
  row = cur.fetchone()
  if not row:
    return await callback.answer("Карточка не найдена!", show_alert=True)

  name, nation, rarity, pts, file_id, u_type, cnt = row
  if u_type == "plane":
    u_label = "✈️ **Самолёт:**"
  elif u_type == "heli":
    u_label = "🚁 **Вертолёт:**"
  else:
    u_label = "🚜 **Танк:**"
 # Проверяем, есть ли у игрока камуфляж на этот танк
  camo_line = ""
  camo_btn = None
  if u_type == "tank":
    cur.execute("""
        SELECT c.id, c.name, c.rarity, c.file_id, uc.equipped
        FROM user_camos uc JOIN camos c ON uc.camo_id = c.id
        WHERE uc.user_id = ? AND c.tank_id = ?
        LIMIT 1
    """, (target_uid, cid))
    c_row = cur.fetchone()
    if c_row:
      camo_id, c_name, c_rar, c_file_id, is_eq = c_row
      safe_c_name = str(c_name).replace("_", "\\_").replace("*", "\\*").replace("`", "\\`").replace("[", "\\[")
      if is_eq:
        file_id = c_file_id
        camo_line = f"\n🎨 **Камуфляж:** {safe_c_name} ({c_rar}) [Надет]"
        camo_btn = InlineKeyboardButton(
            text="🔄 Снять камуфляж",
            callback_data=f"tog_camo:{target_uid}:{r_code}:{page_str}:{cid}:{camo_id}:0"
        )
      else:
        camo_line = f"\n🎨 **Доступен камуфляж:** {safe_c_name} ({c_rar})"
        camo_btn = InlineKeyboardButton(
            text=f"🎨 Надеть «{c_name[:16]}»",
            callback_data=f"tog_camo:{target_uid}:{r_code}:{page_str}:{cid}:{camo_id}:1"
        )

  safe_card_name = str(name).replace("_", "\\_").replace("*", "\\*").replace("`", "\\`").replace("[", "\\[")
  caption = (
      f"{u_label} {safe_card_name}\n"
      f"🌍 **Нация:** {nation}\n"
      f"✨ **Редкость:** {rarity}\n"
      f"🏆 **Ценность:** {pts} очк.\n"
      f"📦 **В ангаре:** {cnt} шт.{camo_line}"
  )

  card_kb_rows = []
  if camo_btn:
    card_kb_rows.append([camo_btn])
  card_kb_rows.append([InlineKeyboardButton(text="🔙 Назад к списку", callback_data=f"rar_list:{target_uid}:{r_code}:{page_str}")])
  card_kb = InlineKeyboardMarkup(inline_keyboard=card_kb_rows)

  await callback.message.delete()
  try:
    await callback.message.answer_photo(photo=file_id, caption=caption, reply_markup=card_kb, parse_mode="Markdown")
  except Exception:
    await callback.message.answer_photo(photo=file_id, caption=caption.replace("*", "").replace("\\", ""), reply_markup=card_kb)
  await callback.answer()

# Переключение камуфляжа (надеть / снять) прямо в просмотре танка
@dp.callback_query(F.data.startswith("tog_camo:"))
async def cb_toggle_camo(callback: CallbackQuery):
  _, target_uid_str, r_code, page_str, cid_str, camo_id_str, state_str = callback.data.split(":")
  target_uid = int(target_uid_str)
  if callback.from_user.id != target_uid:
    return await callback.answer("Это ангар другого игрока!", show_alert=True)

  cid = int(cid_str)
  camo_id = int(camo_id_str)
  new_state = int(state_str)

  cur.execute("UPDATE user_camos SET equipped = ? WHERE user_id = ? AND camo_id = ?", (new_state, target_uid, camo_id))
  conn.commit()

  # Перерисовываем карточку с новым видом
  callback.data = f"view_card:{target_uid}:{r_code}:{page_str}:{cid}"
  await cb_view_card(callback)

@dp.callback_query(F.data.startswith("hangar_back:"))
async def cb_hangar_back(callback: CallbackQuery):
  _, target_uid_str = callback.data.split(":")
  target_uid = int(target_uid_str)
  if callback.from_user.id != target_uid:
    return await callback.answer("Это ангар другого игрока!", show_alert=True)

  text, kb = build_hangar_page(target_uid, callback.from_user.first_name, 0)
  if callback.message.photo:
    await callback.message.delete()
    await callback.message.answer(text, reply_markup=kb, parse_mode="Markdown")
  else:
    await callback.message.edit_text(text, reply_markup=kb, parse_mode="Markdown")
  await callback.answer()

# Топ игроков
@dp.message(Command("top"))
@dp.message(F.text.lower() == "топ")
async def top_players(message: Message):
    cur.execute("SELECT username, points FROM users ORDER BY points DESC LIMIT 10")
    rows = cur.fetchall()
    top_lines = [f"{i+1}. {uname} — {pts} очк." for i, (uname, pts) in enumerate(rows)]
    top_text = "\n".join(top_lines) or "Рейтинг пуст."
    await message.reply(f"🏆 **Топ-10 танкистов:**\n\n{top_text}")

# Боевой пропуск (Сезон 2: НОВОГОДНИЙ ЗАЛП)
@dp.message(Command("bp"))
@dp.message(F.text.lower().in_({"бп", "пропуск", "боевой пропуск"}))
async def battle_pass(message: Message):
  uid = message.from_user.id
  register_user(uid, message.from_user.first_name)

  cur.execute("SELECT COALESCE(bp_points, 0), COALESCE(claimed_bp, 0) FROM users WHERE user_id = ?", (uid,))
  bp_points, claimed = cur.fetchone()
  bp_lvl, next_pts, bp_bar = get_bp_info(bp_points)

  if bp_lvl >= BP_MAX_LEVEL:
    status_text = "🏆 Вы достигли максимального 30 уровня Боевого пропуска!"
  else:
    need = next_pts - bp_points
    status_text = f"До **{bp_lvl + 1} уровня** осталось: **{need:,} очк.**".replace(",", " ")

  unclaimed = max(0, bp_lvl - claimed)
  reward_hint = ""
  if unclaimed > 0:
    reward_hint = f"\n\n🎁 **Доступно наград для получения: {unclaimed} шт.!**\nНапишите **`забрать`**, чтобы открыть их!"

  text = (
      f"🎄 **БОЕВОЙ ПРОПУСК — Сезон 2: «НОВОГОДНИЙ ЗАЛП»**\n\n"
      f"📊 **Ваш уровень:** {bp_lvl} из {BP_MAX_LEVEL}\n"
      f"💰 **Очки сезона:** {bp_points:,} / {next_pts:,}\n"
      f"{bp_bar}\n\n"
      f"{status_text}{reward_hint}"
  ).replace(",", " ")
  await message.reply(text, parse_mode="Markdown")

# Получение наград Боевого пропуска
@dp.message(Command("claim"))
@dp.message(F.text.lower().in_({"забрать", "награда", "награды"}))
async def claim_bp(message: Message):
  uid = message.from_user.id
  register_user(uid, message.from_user.first_name)

  cur.execute("SELECT COALESCE(bp_points, 0) FROM users WHERE user_id = ?", (uid,))
  bp_points, = cur.fetchone()
  bp_lvl, _, _ = get_bp_info(bp_points)

  rewards = claim_bp_rewards(uid, bp_lvl)
  if not rewards:
    return await message.reply("📭 У вас пока нет несобранных наград 2-го сезона БП. Крутите танки, чтобы повысить уровень!")

  rewards_text = "\n".join(rewards)
  await message.reply(
      f"🎉 **Вы забрали награды БП «НОВОГОДНИЙ ЗАЛП»!**\n\n"
      f"{rewards_text}\n\n"
      f"🚜 Все машины уже отправлены в ваш ангар!",
      parse_mode="Markdown"
  )

# Сброс прогресса БП для старта нового сезона (ТОЛЬКО ДЛЯ АДМИНА)
@dp.message(Command("new_season"))
async def start_new_season(message: Message):
  if message.from_user.id != ADMIN_ID:
    return
  cur.execute("UPDATE users SET bp_points = 0, claimed_bp = 0")
  conn.commit()
  await message.reply("🎄 **Сезон 2 «НОВОГОДНИЙ ЗАЛП» официально запущен!**\nУ всех игроков обнулены очки БП и счётчик забранных наград (общий рейтинг и ангар сохранены).", parse_mode="Markdown")

def build_event_menu(uid: int):
  cur.execute("SELECT COALESCE(snowflakes, 0) FROM users WHERE user_id = ?", (uid,))
  row = cur.fetchone()
  snowflakes, = row if row else (0,)

  cur.execute("SELECT COUNT(*) FROM cards WHERE rarity LIKE '%Эксклюз%' OR rarity LIKE '%эксклюз%'")
  total_excl, = cur.fetchone()

  cur.execute("""
      SELECT COUNT(DISTINCT c.id)
      FROM inventory i JOIN cards c ON i.card_id = c.id
      WHERE i.user_id = ? AND (c.rarity LIKE '%Эксклюз%' OR c.rarity LIKE '%эксклюз%')
  """, (uid,))
  owned_excl, = cur.fetchone()

  text = (
      f"🎄 **ИВЕНТ: ПРАЗДНИК К НАМ ПРИХОДИТ** 🎄\n\n"
      f"❄️ **Ваши снежинки:** {snowflakes:,}\n"
      f"🎁 **Собрано эксклюзивов:** {owned_excl} из {total_excl}\n\n"
      f"🛒 **Новогодний магазин:**\n"
      f"1️⃣ **Эксклюзивный танк** (без повторок) — **{EVENT_EXCL_PRICE:,} ❄️**\n"
      f"2️⃣ **Недостающий Легендарный танк** — **{EVENT_LEG_PRICE:,} ❄️**\n"
      f"3️⃣ **Сундук с самолётами** (случайная авиация) — **{EVENT_CHEST_PRICE:,} ❄️**\n"
      f"4️⃣ **Сундук с вертолётами** (ударные вертолёты) — **{EVENT_HELI_PRICE:,} ❄️**\n"
      f"5️⃣ **Сундук с кастомизацией** (камуфляжи без повторок) — **{EVENT_CAMO_PRICE:,} ❄️**\n\n"
      f"✨ *Снежинки выпадают с каждой крутки (×{SNOWFLAKE_MULT} от очков карточки)!*"
  ).replace(",", " ")

  kb = InlineKeyboardMarkup(inline_keyboard=[
      [InlineKeyboardButton(text=f"❄️ Купить Эксклюзив ({EVENT_EXCL_PRICE // 1000}к ❄️)", callback_data=f"buy_event:excl:{uid}")],
      [InlineKeyboardButton(text=f"🟡 Купить Легендарку ({EVENT_LEG_PRICE // 1000}к ❄️)", callback_data=f"buy_event:leg:{uid}")],
      [InlineKeyboardButton(text=f"📦 Сундук с самолётами ({EVENT_CHEST_PRICE // 1000}к ❄️)", callback_data=f"buy_event:chest:{uid}")],
      [InlineKeyboardButton(text=f"🎨 Сундук с кастомизацией ({EVENT_CAMO_PRICE // 1000}к ❄️)", callback_data=f"buy_event:camo:{uid}")],
      [InlineKeyboardButton(text=f"🚁 Сундук с вертолётами ({EVENT_HELI_PRICE // 1000}к ❄️)", callback_data=f"buy_event:heli:{uid}")]
  ])
  return text, kb

# Открытие меню ивента
@dp.message(Command("event"))
@dp.message(F.text.lower().in_({"ивент", "магазин", "праздник", "новый год"}))
async def event_shop(message: Message):
  uid = message.from_user.id
  register_user(uid, message.from_user.first_name)
  text, kb = build_event_menu(uid)
  await message.reply(text, reply_markup=kb, parse_mode="Markdown")

# Обработка покупок в ивентовом магазине
@dp.callback_query(F.data.startswith("buy_event:"))
async def cb_buy_event(callback: CallbackQuery):
  _, item_type, target_uid_str = callback.data.split(":")
  target_uid = int(target_uid_str)
  if callback.from_user.id != target_uid:
    return await callback.answer("Откройте свой магазин командой «ивент»!", show_alert=True)

  cur.execute("SELECT COALESCE(snowflakes, 0) FROM users WHERE user_id = ?", (target_uid,))
  snowflakes, = cur.fetchone()

  # Сундук с кастомизацией (камуфляжи строго без повторок)
  if item_type == "camo":
    price = EVENT_CAMO_PRICE
    cur.execute("""
        SELECT cm.id, cm.tank_id, cm.name, cm.rarity, cm.file_id, cm.weight, c.name
        FROM camos cm
        JOIN cards c ON cm.tank_id = c.id
        WHERE cm.id NOT IN (SELECT camo_id FROM user_camos WHERE user_id = ?)
    """, (target_uid,))
    avail_camos = cur.fetchall()

    if not avail_camos:
      await callback.answer()
      return await callback.message.reply("🚫 **У ВАС СОБРАНЫ ВСЕ ДОСТУПНЫЕ КАМУФЛЯЖИ**", parse_mode="Markdown")

    if snowflakes < price:
      need = price - snowflakes
      return await callback.answer(f"❌ Не хватает снежинок! Нужно ещё {need:,} ❄️".replace(",", " "), show_alert=True)

    weights_list = [max(1, w) for _, _, _, _, _, w, _ in avail_camos]
    chosen_list = random.choices(avail_camos, weights=weights_list, k=1)
    camo_id, tank_id, c_name, c_rar, c_file_id, _, tank_name = chosen_list.pop()

    cur.execute("UPDATE users SET snowflakes = snowflakes - ? WHERE user_id = ?", (price, target_uid))
    cur.execute("INSERT INTO user_camos (user_id, camo_id, equipped) VALUES (?, ?, 0)", (target_uid, camo_id))
    conn.commit()

    new_text, new_kb = build_event_menu(target_uid)
    await callback.message.edit_text(new_text, reply_markup=new_kb, parse_mode="Markdown")

    safe_c_name = str(c_name).replace("_", "\\_").replace("*", "\\*").replace("`", "\\`").replace("[", "\\[")
    safe_t_name = str(tank_name).replace("_", "\\_").replace("*", "\\*").replace("`", "\\`").replace("[", "\\[")
    caption = (
        f"🎨 **ВЫ ОТКРЫЛИ СУНДУК С КАСТОМИЗАЦИЕЙ!** 🎨\n\n"
        f"🖌 **Камуфляж:** {safe_c_name}\n"
        f"🚜 **Для танка:** {safe_t_name}\n"
        f"✨ **Редкость:** {c_rar}\n"
        f"❄️ **Потрачено:** -{price:,} снежинок\n\n"
        f"💡 *Надеть камуфляж можно в ангаре при просмотре карточки этого танка!*"
    ).replace(",", " ")

    try:
      await callback.message.answer_photo(photo=c_file_id, caption=caption, parse_mode="Markdown")
    except Exception:
      await callback.message.answer_photo(photo=c_file_id, caption=caption.replace("*", "").replace("\\", ""))
    return await callback.answer()

  
  # Сундук с самолётами или вертолётами
  if item_type in ("chest", "heli"):
    if item_type == "chest":
      price = EVENT_CHEST_PRICE
      u_filter = "plane"
      empty_msg = "✈️ В сундуках пока нет самолётов! Админ скоро добавит."
      box_title = "📦 **ВЫ ОТКРЫЛИ СУНДУК С АВИАЦИЕЙ!** ✈️"
      unit_line = "✈️ **Самолёт:**"
    else:
      price = EVENT_HELI_PRICE
      u_filter = "heli"
      empty_msg = "🚁 В сундуках пока нет вертолётов! Админ скоро добавит."
      box_title = "📦 **ВЫ ОТКРЫЛИ СУНДУК С ВЕРТОЛЁТАМИ!** 🚁"
      unit_line = "🚁 **Вертолёт:**"

    cur.execute("SELECT id, name, nation, rarity, points, file_id, weight FROM cards WHERE unit_type = ?", (u_filter,))
    units = cur.fetchall()
    if not units:
      return await callback.answer(empty_msg, show_alert=True)
    if snowflakes < price:
      need = price - snowflakes
      return await callback.answer(f"❌ Не хватает снежинок! Нужно ещё {need:,} ❄️".replace(",", " "), show_alert=True)

    weights_list = [max(1, w) for _, _, _, _, _, _, w in units]
    chosen_list = random.choices(units, weights=weights_list, k=1)
    cid, name, nation, rarity, pts, file_id, _ = chosen_list.pop()

    cur.execute("UPDATE users SET snowflakes = snowflakes - ?, points = COALESCE(points, 0) + ? WHERE user_id = ?", (price, pts, target_uid))
    cur.execute("INSERT INTO inventory (user_id, card_id) VALUES (?, ?)", (target_uid, cid))
    conn.commit()

    new_text, new_kb = build_event_menu(target_uid)
    await callback.message.edit_text(new_text, reply_markup=new_kb, parse_mode="Markdown")

    safe_card_name = str(name).replace("_", "\\_").replace("*", "\\*").replace("`", "\\`").replace("[", "\\[")

    caption = (
        f"{box_title}\n\n"
        f"{unit_line} {safe_card_name}\n"
        f"🌍 **Нация:** {nation}\n"
        f"✨ **Редкость:** {rarity}\n"
        f"🏆 **Ценность:** {pts} очк.\n"
        f"❄️ **Потрачено:** -{price:,} снежинок"
    ).replace(",", " ")

    try:
      await callback.message.answer_photo(photo=file_id, caption=caption, parse_mode="Markdown")
    except Exception:
      await callback.message.answer_photo(photo=file_id, caption=caption.replace("*", "").replace("\\", ""))
    return await callback.answer()

  # Эксклюзив или недостающая легендарка (танки без повторок)
  if item_type == "excl":
    price = EVENT_EXCL_PRICE
    pat1, pat2 = "%Эксклюз%", "%эксклюз%"
    title = "🎄 **ЭКСКЛЮЗИВНЫЙ ТАНК!** 🎄"
  else:
    price = EVENT_LEG_PRICE
    pat1, pat2 = "%Легенд%", "%легенд%"
    title = "🟡 **ЛЕГЕНДАРНЫЙ ТАНК!** 🟡"

  cur.execute("""
      SELECT id, name, nation, rarity, points, file_id
      FROM cards
      WHERE COALESCE(unit_type, 'tank') = 'tank'
        AND (rarity LIKE ? OR rarity LIKE ?)
        AND id NOT IN (SELECT card_id FROM inventory WHERE user_id = ?)
  """, (pat1, pat2, target_uid))
  available_cards = cur.fetchall()

  if not available_cards:
    await callback.answer()
    return await callback.message.reply("🚫 **У ВАС УЖЕ ИМЕЕТСЯ ВСЯ ТЕХНИКА ДАННОЙ РЕДКОСТИ**", parse_mode="Markdown")

  if snowflakes < price:
    need = price - snowflakes
    return await callback.answer(f"❌ Не хватает снежинок! Нужно ещё {need:,} ❄️".replace(",", " "), show_alert=True)

  chosen = random.choice(available_cards)
  cid, name, nation, rarity, pts, file_id = chosen

  cur.execute("UPDATE users SET snowflakes = snowflakes - ?, points = COALESCE(points, 0) + ? WHERE user_id = ?", (price, pts, target_uid))
  cur.execute("INSERT INTO inventory (user_id, card_id) VALUES (?, ?)", (target_uid, cid))
  conn.commit()

  new_text, new_kb = build_event_menu(target_uid)
  await callback.message.edit_text(new_text, reply_markup=new_kb, parse_mode="Markdown")

  safe_card_name = str(name).replace("_", "\\_").replace("*", "\\*").replace("`", "\\`").replace("[", "\\[")

  caption = (
      f"{title}\n\n"
      f"🚜 **Танк:** {safe_card_name}\n"
      f"🌍 **Нация:** {nation}\n"
      f"✨ **Редкость:** {rarity}\n"
      f"🏆 **Ценность:** {pts} очк.\n"
      f"❄️ **Потрачено:** -{price:,} снежинок"
  ).replace(",", " ")

  try:
    await callback.message.answer_photo(photo=file_id, caption=caption, parse_mode="Markdown")
  except Exception:
    await callback.message.answer_photo(photo=file_id, caption=caption.replace("*", "").replace("\\", ""))
  await callback.answer()
  if item_type == "excl":
    cur.execute("SELECT COUNT(*) FROM cards WHERE rarity LIKE '%Эксклюз%' OR rarity LIKE '%эксклюз%'")
    total_excl, = cur.fetchone()
    cur.execute("""
        SELECT COUNT(DISTINCT c.id) FROM inventory i JOIN cards c ON i.card_id = c.id
        WHERE i.user_id = ? AND (c.rarity LIKE '%Эксклюз%' OR c.rarity LIKE '%эксклюз%')
    """, (target_uid,))
    owned_excl, = cur.fetchone()

    if total_excl > 0 and owned_excl >= total_excl:
      cur.execute("SELECT id, name, rarity FROM backgrounds ORDER BY id DESC LIMIT 1")
      bg_row = cur.fetchone()
      if bg_row:
        bg_id, bg_name, bg_rar = bg_row
        cur.execute("SELECT 1 FROM user_backgrounds WHERE user_id = ? AND bg_id = ?", (target_uid, bg_id))
        if not cur.fetchone():
          reward_kb = InlineKeyboardMarkup(inline_keyboard=[
              [InlineKeyboardButton(text="🎁 ЗАБРАТЬ", callback_data=f"claim_excl_bg:{target_uid}:{bg_id}")]
          ])
          await callback.message.answer(
              f"🎉 **Вы прошли ивент «ПРАЗДНИК К НАМ ПРИХОДИТ»!**\n\n"
              f"🏆 Ваша награда: фон профиля **«{bg_name}»**, **{bg_rar}**.",
              reply_markup=reward_kb,
              parse_mode="Markdown"
          )

@dp.callback_query(F.data.startswith("claim_excl_bg:"))
async def cb_claim_excl_bg(callback: CallbackQuery):
  _, target_uid_str, bg_id_str = callback.data.split(":")
  target_uid = int(target_uid_str)
  if callback.from_user.id != target_uid:
    return await callback.answer("Эта награда предназначена другому игроку!", show_alert=True)

  bg_id = int(bg_id_str)
  cur.execute("INSERT OR IGNORE INTO user_backgrounds (user_id, bg_id, equipped) VALUES (?, ?, 0)", (target_uid, bg_id))
  conn.commit()

  await callback.message.edit_text(
      callback.message.text + "\n\n✅ **Награда получена! Фон добавлен во вкладку «🎨 Кастомизация» в вашем профиле.**",
      parse_mode="Markdown"
  )
  await callback.answer("🎁 Фон профиля добавлен в Кастомизацию!", show_alert=True)

def build_melt_list(uid: int, page: int = 0):
  cur.execute("""
      SELECT c.id, c.name, c.nation, c.points, COUNT(i.card_id) - 1 AS dupes
      FROM inventory i JOIN cards c ON i.card_id = c.id
      WHERE i.user_id = ?
      GROUP BY c.id
      HAVING COUNT(i.card_id) > 1
      ORDER BY c.points DESC, c.id ASC
  """, (uid,))
  rows = cur.fetchall()

  if not rows:
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Вернуться в профиль", callback_data=f"hangar_back:{uid}")]
    ])
    return "♻️ **Обмен повторок на снежинки**\n\nУ вас пока нет дубликатов техники (в ангаре остаётся минимум 1 экземпляр каждого танка).", kb

  per_page = 10
  total_pages = (len(rows) - 1) // per_page + 1
  page = max(0, min(page, total_pages - 1))
  start = page * per_page
  chunk = rows[start:start + per_page]

  lines = []
  kb_rows = []
  temp_row = []

  for idx, (cid, name, nation, pts, dupes) in enumerate(chunk, start=start + 1):
    safe_name = str(name).replace("_", "\\_").replace("*", "\\*").replace("`", "\\`").replace("[", "\\[")
    lines.append(f"{idx}. **{safe_name}** [{nation}] — дублей: **{dupes} шт.** ({pts} ❄️/шт.)")

    btn_text = name if len(name) <= 16 else name[:14] + ".."
    temp_row.append(InlineKeyboardButton(text=f"♻️ {btn_text} ({dupes})", callback_data=f"melt_pick:{uid}:{cid}:{page}"))
    if len(temp_row) == 2:
      kb_rows.append(temp_row)
      temp_row = []

  if temp_row:
    kb_rows.append(temp_row)

  nav_buttons = []
  if page > 0:
    nav_buttons.append(InlineKeyboardButton(text="⬅️ Назад", callback_data=f"melt_list:{uid}:{page - 1}"))
  if page < total_pages - 1:
    nav_buttons.append(InlineKeyboardButton(text="Вперёд ➡️", callback_data=f"melt_list:{uid}:{page + 1}"))
  if nav_buttons:
    kb_rows.append(nav_buttons)

  total_dupes = sum(dupes for _, _, _, _, dupes in rows)
  total_snow = sum(pts * dupes for _, _, _, pts, dupes in rows)
  kb_rows.append([
      InlineKeyboardButton(
          text=f"💥 Обменять ВСЕ повторки ({total_dupes} шт. = +{total_snow:,} ❄️)".replace(",", " "),
          callback_data=f"melt_all:{uid}"
      )
  ])
  
  kb_rows.append([InlineKeyboardButton(text="🔙 Вернуться в профиль", callback_data=f"hangar_back:{uid}")])
  kb = InlineKeyboardMarkup(inline_keyboard=kb_rows)

  text = (
      f"♻️ **Обмен повторок на снежинки** (Стр. {page + 1}/{total_pages})\n"
      f"Выберите технику, дубликаты которой хотите обменять:\n\n" + "\n".join(lines)
  )
  return text, kb

def build_melt_pick(uid: int, cid: int, page: int = 0):
  cur.execute("""
      SELECT c.name, c.nation, c.rarity, c.points, COUNT(i.card_id) - 1 AS dupes
      FROM inventory i JOIN cards c ON i.card_id = c.id
      WHERE i.user_id = ? AND c.id = ?
      GROUP BY c.id
  """, (uid, cid))
  row = cur.fetchone()

  if not row:
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 К списку повторок", callback_data=f"melt_list:{uid}:{page}")]
    ])
    return "❌ Карточка не найдена.", kb

  name, nation, rarity, pts, dupes = row
  if dupes <= 0:
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 К списку повторок", callback_data=f"melt_list:{uid}:{page}")]
    ])
    return f"✅ У танка **{name}** больше не осталось повторок (последний экземпляр сохранён в ангаре).", kb

  kb_rows = [
      [InlineKeyboardButton(text=f"♻️ Обменять 1 шт. (+{pts:,} ❄️)".replace(",", " "), callback_data=f"melt_do:{uid}:{cid}:1:{page}")]
  ]
  if dupes >= 5:
    kb_rows.append([InlineKeyboardButton(text=f"♻️ Обменять 5 шт. (+{pts * 5:,} ❄️)".replace(",", " "), callback_data=f"melt_do:{uid}:{cid}:5:{page}")])
  if dupes > 1:
    kb_rows.append([InlineKeyboardButton(text=f"🔥 Обменять ВСЕ {dupes} шт. (+{pts * dupes:,} ❄️)".replace(",", " "), callback_data=f"melt_do:{uid}:{cid}:{dupes}:{page}")])

  kb_rows.append([InlineKeyboardButton(text="🔙 К списку повторок", callback_data=f"melt_list:{uid}:{page}")])
  kb = InlineKeyboardMarkup(inline_keyboard=kb_rows)
  safe_name = str(name).replace("_", "\\_").replace("*", "\\*").replace("`", "\\`").replace("[", "\\[")

  text = (
      f"♻️ **Обмен дубликатов**\n\n"
      f"🚜 **Техника:** {safe_name} [{nation}]\n"
      f"✨ **Редкость:** {rarity}\n"
      f"📦 **Доступно повторок:** {dupes} шт. *(+1 оригинал в ангаре)*\n"
      f"❄️ **Цена за 1 повторку:** {pts:,} снежинок\n\n"
      f"Выберите, сколько штук обменять:"
  ).replace(",", " ")
  return text, kb

@dp.message(Command("melt"))
@dp.message(F.text.lower().in_({"обмен", "повторки", "обменять"}))
async def cmd_melt(message: Message):
  uid = message.from_user.id
  register_user(uid, message.from_user.first_name)
  text, kb = build_melt_list(uid, 0)
  await message.reply(text, reply_markup=kb, parse_mode="Markdown")

@dp.callback_query(F.data.startswith("melt_list:"))
async def cb_melt_list(callback: CallbackQuery):
  _, target_uid_str, page_str = callback.data.split(":")
  target_uid = int(target_uid_str)
  if callback.from_user.id != target_uid:
    return await callback.answer("Это ангар другого игрока!", show_alert=True)

  text, kb = build_melt_list(target_uid, int(page_str))
  await callback.message.edit_text(text, reply_markup=kb, parse_mode="Markdown")
  await callback.answer()

@dp.callback_query(F.data.startswith("melt_pick:"))
async def cb_melt_pick(callback: CallbackQuery):
  _, target_uid_str, cid_str, page_str = callback.data.split(":")
  target_uid = int(target_uid_str)
  if callback.from_user.id != target_uid:
    return await callback.answer("Это ангар другого игрока!", show_alert=True)

  text, kb = build_melt_pick(target_uid, int(cid_str), int(page_str))
  await callback.message.edit_text(text, reply_markup=kb, parse_mode="Markdown")
  await callback.answer()

@dp.callback_query(F.data.startswith("melt_do:"))
async def cb_melt_do(callback: CallbackQuery):
  _, target_uid_str, cid_str, count_str, page_str = callback.data.split(":")
  target_uid = int(target_uid_str)
  if callback.from_user.id != target_uid:
    return await callback.answer("Это ангар другого игрока!", show_alert=True)

  cid = int(cid_str)
  req_count = int(count_str)
  page = int(page_str)

  cur.execute("SELECT COUNT(*), MAX(c.points) FROM inventory i JOIN cards c ON i.card_id = c.id WHERE i.user_id = ? AND c.id = ?", (target_uid, cid))
  row = cur.fetchone()
  total_owned, pts = row if row and row else (0, 0)
  dupes = max(0, total_owned - 1)

  if dupes <= 0 or req_count <= 0:
    return await callback.answer("❌ Нет доступных повторок для обмена!", show_alert=True)

  actual_count = min(req_count, dupes)
  snow_earned = actual_count * pts

  # Удаляем ровно actual_count записей этого танка из инвентаря пользователя
  cur.execute("""
      DELETE FROM inventory
      WHERE rowid IN (
          SELECT rowid FROM inventory
          WHERE user_id = ? AND card_id = ?
          LIMIT ?
      )
  """, (target_uid, cid, actual_count))
  cur.execute("UPDATE users SET snowflakes = COALESCE(snowflakes, 0) + ? WHERE user_id = ?", (snow_earned, target_uid))
  conn.commit()

  text, kb = build_melt_pick(target_uid, cid, page)
  await callback.message.edit_text(text, reply_markup=kb, parse_mode="Markdown")
  await callback.answer(f"✅ Обменяно {actual_count} шт. на +{snow_earned:,} ❄️!".replace(",", " "), show_alert=True)

@dp.callback_query(F.data.startswith("melt_all:"))
async def cb_melt_all(callback: CallbackQuery):
  _, target_uid_str = callback.data.split(":")
  target_uid = int(target_uid_str)
  if callback.from_user.id != target_uid:
    return await callback.answer("Это ангар другого игрока!", show_alert=True)

  cur.execute("""
      SELECT c.id, c.points, COUNT(i.card_id) - 1 AS dupes
      FROM inventory i JOIN cards c ON i.card_id = c.id
      WHERE i.user_id = ?
      GROUP BY c.id
      HAVING COUNT(i.card_id) > 1
  """, (target_uid,))
  rows = cur.fetchall()

  if not rows:
    return await callback.answer("❌ У вас нет повторок для обмена!", show_alert=True)

  total_dupes = 0
  total_snow = 0

  for cid, pts, dupes in rows:
    total_dupes += dupes
    total_snow += pts * dupes
    cur.execute("""
        DELETE FROM inventory
        WHERE rowid IN (
            SELECT rowid FROM inventory
            WHERE user_id = ? AND card_id = ?
            LIMIT ?
        )
    """, (target_uid, cid, dupes))

  cur.execute("UPDATE users SET snowflakes = COALESCE(snowflakes, 0) + ? WHERE user_id = ?", (total_snow, target_uid))
  conn.commit()

  text, kb = build_melt_list(target_uid, 0)
  await callback.message.edit_text(text, reply_markup=kb, parse_mode="Markdown")
  await callback.answer(f"💥 Обменяно {total_dupes} повторок на +{total_snow:,} ❄️!".replace(",", " "), show_alert=True)

# Вспомогательная функция рассылки по игрокам (ЛС) и групповым чатам
async def run_broadcast(message: Message, text: str):
  cur.execute("SELECT DISTINCT user_id FROM users")
  users = cur.fetchall()

  cur.execute("SELECT DISTINCT chat_id FROM chats")
  chats = cur.fetchall()

  sent_users = 0
  failed_users = 0
  sent_chats = 0
  failed_chats = 0

  status_msg = await message.reply(
      f"⏳ Начинаю рассылку...\n"
      f"👤 Игроков в базе: {len(users)}\n"
      f"💬 Групповых чатов: {len(chats)}"
  )

  # 1. Рассылка игрокам в личку
  for (uid,) in users:
    try:
      await bot.send_message(chat_id=uid, text=text)
      sent_users += 1
      await asyncio.sleep(0.05)
    except Exception:
      failed_users += 1

  # 2. Рассылка в публичные и групповые чаты
  for (cid,) in chats:
    try:
      await bot.send_message(chat_id=cid, text=text)
      sent_chats += 1
      await asyncio.sleep(0.05)
    except Exception:
      failed_chats += 1

  await status_msg.edit_text(
      f"✅ **Рассылка завершена!**\n\n"
      f"👤 **В личку игрокам:** доставлено {sent_users} (недоступно: {failed_users})\n"
      f"💬 **В групповые чаты:** доставлено {sent_chats} (ошибок: {failed_chats})",
      parse_mode="Markdown"
  )

# Объявление о начале тех. работ (ТОЛЬКО ДЛЯ АДМИНА)
@dp.message(Command("tech_start"))
async def cmd_tech_start(message: Message):
  if message.from_user.id != ADMIN_ID:
    return
  await run_broadcast(
      message,
      "⛔️ В ближайшее время в боте ведутся технические работы, пожалуйста ожидайте объявления дальнейшей информации."
  )

# Объявление об окончании тех. работ (ТОЛЬКО ДЛЯ АДМИНА)
@dp.message(Command("tech_end"))
async def cmd_tech_end(message: Message):
  if message.from_user.id != ADMIN_ID:
    return
  await run_broadcast(
      message,
      "✅ Технические работы проведены, бот снова доступен для игры."
  )

# Произвольная рассылка любого текста (ТОЛЬКО ДЛЯ АДМИНА)
@dp.message(Command("broadcast"))
async def cmd_broadcast(message: Message):
  if message.from_user.id != ADMIN_ID:
    return
  text = message.text.replace("/broadcast", "", 1).strip()
  if not text:
    return await message.reply("📢 Напишите текст после команды:\n`/broadcast Ваш текст`", parse_mode="Markdown")
  await run_broadcast(message, text)

async def main():
    print("Бот успешно запущен!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
