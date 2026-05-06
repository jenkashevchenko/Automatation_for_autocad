import asyncio
import logging
import re
import os
from datetime import datetime
import gspread
from oauth2client.service_account import ServiceAccountCredentials
from aiogram import Bot, Dispatcher, types, F

# --- КОНФІГУРАЦІЯ ---
BOT_TOKEN = "8037400220:AAFzS19oifGppMz_HQYBn6_41oQNdn3cFB8"
GOOGLE_SHEET_NAME = "Work 2026"
GOOGLE_JSON_FILE = "tgtosheet-485710-0088b05ca293.json"
COUNTER_FILE = "project_counter.txt"  # Файл для збереження номера
BASE_PATH = "D:/McDonalds/2026"

# --- ФУНКЦІЇ ДЛЯ ЛІЧИЛЬНИКА ---
def get_next_number():
    if not os.path.exists(COUNTER_FILE):
        with open(COUNTER_FILE, "w") as f: f.write("1")
        return 1
    with open(COUNTER_FILE, "r") as f:
        return int(f.read().strip())

def update_number(new_val):
    with open(COUNTER_FILE, "w") as f:
        f.write(str(new_val))

# --- GOOGLE SHEETS ---
def connect_to_sheets():
    scope = ["https://spreadsheets.google.com/feeds", "https://www.googleapis.com/auth/drive"]
    creds = ServiceAccountCredentials.from_json_keyfile_name(GOOGLE_JSON_FILE, scope)
    client = gspread.authorize(creds)
    return client.open(GOOGLE_SHEET_NAME).sheet1

# --- ЛОГІКА ПАРСИНГУ ---
def parse_data(text):
    current_year = datetime.now().year
    
    # 1. SITE ID
    site_id_match = re.search(r"(MCD-RCBIM\s+\d+\s+[^\(\n]+)", text, re.IGNORECASE)
    site_id = site_id_match.group(1).strip() if site_id_match else "ERROR_ID"

    # 2. SITE NAME
    site_name_match = re.search(r"COVER SHEET.*?\):\s*(.*?)\s*(?=Matterport|Delivery|http)", text, re.IGNORECASE | re.DOTALL)
    site_name = site_name_match.group(1).strip() if site_name_match else "ERROR_NAME"

    # 3. URL
    all_urls = re.findall(r"(https?://[^\s\)]+)", text)
    target_url = "ERROR_URL"
    for url in all_urls:
        if "acc.autodesk.com" not in url:
            target_url = url
            break

    # 4. DATE
    date_match = re.search(r"Delivery date:\s*(\d{1,2}/\d{1,2})", text, re.IGNORECASE)
    date = f"{date_match.group(1)}/{current_year}" if date_match else "ERROR_DATE"

    return [site_id, site_name, target_url, date]

# --- ІНІЦІАЛІЗАЦІЯ БОТА ---
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

@dp.message()
async def handle_message(message: types.Message):
    user_text = message.text or ""

    # А) Якщо користувач ввів просто число (зміна лічильника)
    if user_text.isdigit():
        new_num = int(user_text)
        update_number(new_num)
        await message.reply(f"🔢 Лічильник оновлено! Наступний проєкт буде під номером: **{new_num}**", parse_mode="Markdown")
        return

    # Б) Обробка проєкту
    if len(user_text) < 20:
        return

    msg = await message.reply("⚙️ Обробляю дані та створюю папку...")
    
    try:
        parsed_data = parse_data(user_text)
        site_id = parsed_data[0]
        
        if site_id == "ERROR_ID":
            await msg.edit_text("⚠️ Не зміг знайти MCD-RCBIM ID у тексті.")
            return

        # 1. Отримуємо номер та формуємо назву папки
        current_num = get_next_number()
        # Очищення назви від символів, які заборонені в назвах папок Windows
        safe_site_id = re.sub(r'[\\/*?:"<>|]', "", site_id)
        folder_name = f"{current_num}-{safe_site_id}"
        full_path = os.path.join(BASE_PATH, folder_name)

        # 2. Створюємо папку
        if not os.path.exists(full_path):
            os.makedirs(full_path)
            folder_status = f"📂 Папку створено: `{folder_name}`"
        else:
            folder_status = f"ℹ️ Папка вже існує: `{folder_name}`"

        # 3. Запис у Google Sheets
        sheet = connect_to_sheets()
        
        # Get all values from the first column (Column A)
        # This function returns a list of values, ignoring empty cells even if they are styled
        col_a_values = sheet.col_values(1)
        
        # The next empty row is the number of currently filled rows + 1
        next_row = len(col_a_values) + 1
        
        # Update the specific cell range instead of using append_row
        # This overwrites the formatted empty row with your new data
        sheet.update(range_name=f"A{next_row}", values=[parsed_data])
        
        # 4. Оновлюємо лічильник для наступного разу
        update_number(current_num + 1)
        
        await msg.edit_text(
            f"✅ **Успішно!**\n\n"
            f"{folder_status}\n"
            f"A: `{parsed_data[0]}`\n"
            f"B: `{parsed_data[1]}`\n"
            f"D: `{parsed_data[3]}`\n\n"
            f"🚀 Наступний номер: **{current_num + 1}**",
            parse_mode="Markdown"
        )
        
    except Exception as e:
        await msg.edit_text(f"❌ Помилка: {e}")
        logging.error(e)

async def main():
    if not os.path.exists(BASE_PATH):
        print(f"Попередження: Шлях {BASE_PATH} не знайдено. Створюю його...")
        os.makedirs(BASE_PATH)
    print("Бот запущено...")
    await dp.start_polling(bot)

if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Бот зупинено")