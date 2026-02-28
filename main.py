import os
import time
import secrets
from collections import defaultdict, deque
from telegram import Update
from telegram.ext import ApplicationBuilder, MessageHandler, CommandHandler, ContextTypes, filters
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

# ================= CONFIG =================

BOT_TOKEN = "8679543633:AAHirEBDqA-g4tjqLgP17lbCD-z-BaNboLA"
OWNER_ID = 5024998123  # 👈 Owner Telegram ID
MAX_FILE_SIZE = 50 * 1024 * 1024  # 50MB

MAX_REQUESTS = 5
TIME_WINDOW = 600  # 10 minutes

# ==========================================

user_requests = defaultdict(deque)
allowed_users = set([OWNER_ID])

# ================= UTIL ===================

def is_rate_limited(user_id):
    now = time.time()
    requests = user_requests[user_id]

    while requests and now - requests[0] > TIME_WINDOW:
        requests.popleft()

    if len(requests) >= MAX_REQUESTS:
        return True

    requests.append(now)
    return False


def is_authorized(user_id):
    return user_id in allowed_users


# ================= COMMANDS =================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized(update.effective_user.id):
        await update.message.reply_text("Unauthorized.")
        return

    await update.message.reply_text(
        "Lib Encryption Bot Active.\nType /help to see commands."
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id

    if not is_authorized(user_id):
        await update.message.reply_text("Unauthorized.")
        return

    if user_id == OWNER_ID:
        msg = (
            "Owner Commands:\n"
            "/adduser USER_ID\n"
            "/removeuser USER_ID\n"
            "/listusers\n\n"
            "User Command:\n"
            "Send .so / .dll file to encrypt"
        )
    else:
        msg = "Send .so / .dll file to encrypt."

    await update.message.reply_text(msg)


async def add_user(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != OWNER_ID:
        await update.message.reply_text("Only owner can add users.")
        return

    if len(context.args) != 1:
        await update.message.reply_text("Usage: /adduser USER_ID")
        return

    try:
        new_user = int(context.args[0])
        allowed_users.add(new_user)
        await update.message.reply_text(f"User {new_user} added.")
    except:
        await update.message.reply_text("Invalid User ID.")


async def remove_user(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != OWNER_ID:
        await update.message.reply_text("Only owner can remove users.")
        return

    if len(context.args) != 1:
        await update.message.reply_text("Usage: /removeuser USER_ID")
        return

    try:
        user_id = int(context.args[0])

        if user_id == OWNER_ID:
            await update.message.reply_text("Owner cannot be removed.")
            return

        allowed_users.discard(user_id)
        await update.message.reply_text(f"User {user_id} removed.")
    except:
        await update.message.reply_text("Invalid User ID.")


async def list_users(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != OWNER_ID:
        await update.message.reply_text("Only owner can view users.")
        return

    msg = "Allowed Users:\n\n"
    for uid in allowed_users:
        if uid == OWNER_ID:
            msg += f"{uid} (Owner)\n"
        else:
            msg += f"{uid}\n"

    await update.message.reply_text(msg)


# ================= FILE HANDLER =================

async def handle_file(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        user_id = update.effective_user.id

        if not is_authorized(user_id):
            await update.message.reply_text("Unauthorized.")
            return

        if is_rate_limited(user_id):
            await update.message.reply_text("Too many requests. Try later.")
            return

        document = update.message.document

        if not document.file_name.endswith((".so", ".dll")):
            await update.message.reply_text("Only .so or .dll allowed.")
            return

        if document.file_size > MAX_FILE_SIZE:
            await update.message.reply_text("File too large (Max 50MB).")
            return

        await update.message.reply_text("Encrypting... Please wait.")

        file = await document.get_file()
        file_path = await file.download_to_drive()

        with open(file_path, "rb") as f:
            data = f.read()

        original_size = len(data)

        key = AESGCM.generate_key(bit_length=256)
        aesgcm = AESGCM(key)

        nonce = secrets.token_bytes(12)
        aad = str(original_size).encode()

        encrypted = aesgcm.encrypt(nonce, data, aad)

        final_data = (
            original_size.to_bytes(8, "big") +
            nonce +
            encrypted
        )

        enc_file = file_path + ".enc"

        with open(enc_file, "wb") as f:
            f.write(final_data)

        del key
        del aesgcm

        with open(enc_file, "rb") as f:
            await update.message.reply_document(
                document=f,
                filename=document.file_name + ".enc"
            )

        os.remove(file_path)
        os.remove(enc_file)

    except Exception as e:
        await update.message.reply_text(f"Error: {str(e)}")


# ================= MAIN =================

def main():
    app = ApplicationBuilder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("adduser", add_user))
    app.add_handler(CommandHandler("removeuser", remove_user))
    app.add_handler(CommandHandler("listusers", list_users))
    app.add_handler(MessageHandler(filters.Document.ALL, handle_file))

    print("Bot Running...")
    app.run_polling()


if __name__ == "__main__":
    main()