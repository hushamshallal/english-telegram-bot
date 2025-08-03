import logging
import sqlite3
import os
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, InputFile
from telegram.ext import (ApplicationBuilder, CommandHandler, MessageHandler, filters,
                          CallbackQueryHandler, ContextTypes, ConversationHandler)
from dotenv import load_dotenv
import google.generativeai as genai

# إعداد التوكن واليوزر مباشرة
BOT_TOKEN = "8000984990:AAG4ZUI9v65MVPmTpd9e_w-UX6SiOJcs7h0"
ADMIN_ID = 568078399

# تسجيل
logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)
logger = logging.getLogger(__name__)

# قاعدة البيانات
conn = sqlite3.connect("bot_data.db", check_same_thread=False)
c = conn.cursor()
c.execute("""
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    username TEXT,
    stage TEXT,
    subscribed INTEGER
)
""")
c.execute("""
CREATE TABLE IF NOT EXISTS content (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    stage TEXT,
    type TEXT,
    file_id TEXT,
    name TEXT
)
""")
conn.commit()

SELECTING_STAGE, MAIN_MENU, ADD_CONTENT_STAGE, ADD_CONTENT_TYPE, ADD_CONTENT_NAME, ADD_CONTENT_FILE, AI_CHAT = range(7)

user_stage = {}
admin_temp = {}

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    c.execute("INSERT OR IGNORE INTO users (user_id, username, subscribed) VALUES (?, ?, 0)", (user.id, user.username))
    conn.commit()

    keyboard = [[
        InlineKeyboardButton("📘 المرحلة الأولى", callback_data='stage_1'),
        InlineKeyboardButton("📗 المرحلة الثانية", callback_data='stage_2')
    ], [
        InlineKeyboardButton("📕 المرحلة الثالثة", callback_data='stage_3'),
        InlineKeyboardButton("📙 المرحلة الرابعة", callback_data='stage_4')
    ]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text("مرحبًا بك في بوت المساعد الدراسي الذكي!\nاختر مرحلتك الدراسية:", reply_markup=reply_markup)
    return SELECTING_STAGE

async def select_stage(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    stage = query.data.replace("stage_", "")
    user_stage[query.from_user.id] = stage
    c.execute("UPDATE users SET stage = ? WHERE user_id = ?", (stage, query.from_user.id))
    conn.commit()

    keyboard = [[
        InlineKeyboardButton("📚 الكتب", callback_data='books'),
        InlineKeyboardButton("📝 الملخصات", callback_data='summaries')
    ], [
        InlineKeyboardButton("❓ الأسئلة", callback_data='questions'),
        InlineKeyboardButton("🤖 المساعد الذكي", callback_data='ai')
    ], [
        InlineKeyboardButton("🔄 تغيير المرحلة", callback_data='change_stage')
    ]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await query.edit_message_text("اختر من القائمة:", reply_markup=reply_markup)
    return MAIN_MENU

async def main_menu_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    stage = user_stage.get(user_id)

    if query.data == 'change_stage':
        return await start(update, context)

    elif query.data == 'ai':
        c.execute("SELECT subscribed FROM users WHERE user_id = ?", (user_id,))
        result = c.fetchone()
        if result and result[0]:
            await query.message.reply_text("أدخل سؤالك للذكاء الاصطناعي أو أرسل /stop للخروج من المحادثة:")
            return AI_CHAT
        else:
            await query.message.reply_text("🔒 هذه الميزة للمشتركين فقط. اتصل بالمدير لتفعيل اشتراكك.")
            return MAIN_MENU

    else:
        type_map = {
            'books': 'كتاب',
            'summaries': 'ملخص',
            'questions': 'سؤال'
        }
        c.execute("SELECT name, file_id FROM content WHERE stage = ? AND type = ?", (stage, type_map[query.data]))
        files = c.fetchall()
        if not files:
            await query.message.reply_text("📂 لا يوجد محتوى متاح حاليًا.")
        else:
            for name, file_id in files:
                await query.message.reply_document(document=file_id, filename=name)
        return MAIN_MENU

async def handle_ai(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.message.text
    if msg == "/stop":
        await update.message.reply_text("✅ تم إنهاء وضع الذكاء الاصطناعي.")
        return MAIN_MENU

    # رد وهمي للتجربة (لاحقاً Gemini)
    await update.message.reply_text(f"🤖 (رد تجريبي): {msg[::-1]}")
    return AI_CHAT

async def add_content(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("❌ هذا الأمر مخصص للمدير فقط.")
        return ConversationHandler.END

    await update.message.reply_text("🚀 حدد المرحلة التي تريد الإضافة لها (1-4):")
    return ADD_CONTENT_STAGE

async def content_stage(update: Update, context: ContextTypes.DEFAULT_TYPE):
    admin_temp["stage"] = update.message.text
    await update.message.reply_text("✏️ ما نوع المحتوى؟ (كتاب / ملخص / سؤال)")
    return ADD_CONTENT_TYPE

async def content_type(update: Update, context: ContextTypes.DEFAULT_TYPE):
    admin_temp["type"] = update.message.text
    await update.message.reply_text("📎 أرسل اسم الملف:")
    return ADD_CONTENT_NAME

async def content_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    admin_temp["name"] = update.message.text
    await update.message.reply_text("📤 الآن أرسل الملف نفسه:")
    return ADD_CONTENT_FILE

async def content_file(update: Update, context: ContextTypes.DEFAULT_TYPE):
    doc = update.message.document
    file_id = doc.file_id
    c.execute("INSERT INTO content (stage, type, file_id, name) VALUES (?, ?, ?, ?)",
              (admin_temp["stage"], admin_temp["type"], file_id, admin_temp["name"]))
    conn.commit()
    await update.message.reply_text("✅ تم حفظ الملف بنجاح!")
    return ConversationHandler.END

async def subscribe(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("❌ هذا الأمر مخصص للمدير فقط.")
        return
    if context.args:
        user_id = int(context.args[0])
        c.execute("UPDATE users SET subscribed = 1 WHERE user_id = ?", (user_id,))
        conn.commit()
        await update.message.reply_text(f"✅ تم تفعيل الاشتراك للمستخدم {user_id}")

async def unsubscribe(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("❌ هذا الأمر مخصص للمدير فقط.")
        return
    if context.args:
        user_id = int(context.args[0])
        c.execute("UPDATE users SET subscribed = 0 WHERE user_id = ?", (user_id,))
        conn.commit()
        await update.message.reply_text(f"🛑 تم إلغاء الاشتراك للمستخدم {user_id}")

if __name__ == '__main__':
    app = ApplicationBuilder().token(BOT_TOKEN).build()

    conv_handler = ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            SELECTING_STAGE: [CallbackQueryHandler(select_stage, pattern=r"^stage_")],
            MAIN_MENU: [CallbackQueryHandler(main_menu_handler)],
            AI_CHAT: [MessageHandler(filters.TEXT & ~filters.COMMAND, handle_ai)],
            ADD_CONTENT_STAGE: [MessageHandler(filters.TEXT, content_stage)],
            ADD_CONTENT_TYPE: [MessageHandler(filters.TEXT, content_type)],
            ADD_CONTENT_NAME: [MessageHandler(filters.TEXT, content_name)],
            ADD_CONTENT_FILE: [MessageHandler(filters.Document.ALL, content_file)]
        },
        fallbacks=[]
    )

    app.add_handler(conv_handler)
    app.add_handler(CommandHandler("add_content", add_content))
    app.add_handler(CommandHandler("subscribe", subscribe))
    app.add_handler(CommandHandler("unsubscribe", unsubscribe))

    print("✅ Bot is running...")
    app.run_polling()
