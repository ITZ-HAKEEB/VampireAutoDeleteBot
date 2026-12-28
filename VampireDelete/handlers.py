import asyncio
from html import escape
from telegram import Update, ChatPermissions
from telegram.constants import ChatMemberStatus
from telegram.error import TelegramError
from telegram.ext import (
    CommandHandler, CallbackQueryHandler, MessageHandler, ChatJoinRequestHandler,
    ContextTypes, filters,
)
from .config import OWNER_ID, LOGGER_ID
from .database import users, groups, join_requests, save_user, save_group, save_join_request
from .keyboards import start_keyboard, group_link_keyboard

WELCOME = "🛡️ <b>VAMPIRE AUTO DELETE BOT</b>\n\nKeep your groups clean, safe and protected. Add me to your group and grant the required admin permissions.\n\n⚡ Fast moderation • Auto-delete • Group protection"

async def log(context, text, markup=None):
    try:
        await context.bot.send_message(LOGGER_ID, text, reply_markup=markup, parse_mode="HTML", disable_web_page_preview=True)
    except Exception:
        pass

async def is_admin(update, context):
    u, c = update.effective_user, update.effective_chat
    if not u or not c: return False
    if u.id == OWNER_ID: return True
    try:
        m = await context.bot.get_chat_member(c.id, u.id)
        return m.status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER)
    except Exception: return False

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    u = update.effective_user
    await save_user(u)
    await log(context, f"🟢 <b>BOT STARTED</b>\nName: {escape(u.full_name)}\nUsername: @{escape(u.username or 'N/A')}\nUser ID: <code>{u.id}</code>")
    me = await context.bot.get_me()
    await update.effective_message.reply_text(WELCOME, parse_mode="HTML", reply_markup=start_keyboard(me.username))

async def howto(update, context):
    text = ("📖 <b>HOW TO USE</b>\n\nAdd the bot and promote it with required permissions. "
            "\n/approve request — auto-approve new join requests.\n/approve off — turn auto-approve off."
            "\n/all accept — approve recorded pending requests.\n/all request dismiss — decline recorded pending requests."
            "\n/purge 20 — delete up to 20 recent accessible messages.\n/ban — reply to a user's message."
            "\n/unban USER_ID — unban by numeric ID.\n/mute and /unmute — reply to a user's message."
            "\n/id — show chat ID.\n/broadcast — owner replies to a message."
            "\n\nTelegram does not expose a full list of older pending requests or reliable deleted-account status.")
    if update.callback_query:
        await update.callback_query.answer()
        await update.callback_query.edit_message_text(text, parse_mode="HTML")
    else: await update.effective_message.reply_text(text, parse_mode="HTML")

async def added(update, context):
    chat = update.effective_chat
    await save_group(chat)
    actor = update.effective_user.full_name if update.effective_user else "Unknown"
    try: link = await context.bot.export_chat_invite_link(chat.id)
    except Exception: link = None
    await log(context, f"➕ <b>BOT ADDED</b>\nGroup: {escape(chat.title or 'Group')}\nChat ID: <code>{chat.id}</code>\nAdded by: {escape(actor)}", group_link_keyboard(link) if link else None)
    await update.effective_message.reply_text("🛡️ Vampire Auto Delete Bot is ready. Grant admin permissions to enable moderation.")

async def track(update, context):
    if update.effective_chat: await save_group(update.effective_chat)

async def on_join_request(update: Update, context: ContextTypes.DEFAULT_TYPE):
    req = update.chat_join_request
    if not req: return
    await save_group(req.chat)
    await save_join_request(req.chat, req.from_user)
    cfg = await groups.find_one({"chat_id": req.chat.id}, {"auto_approve_requests": 1})
    if cfg and cfg.get("auto_approve_requests"):
        try:
            await context.bot.approve_chat_join_request(req.chat.id, req.from_user.id)
            await join_requests.update_one({"chat_id": req.chat.id, "user_id": req.from_user.id}, {"$set": {"status": "approved"}})
            await log(context, f"✅ <b>JOIN REQUEST AUTO-APPROVED</b>\nGroup: {escape(req.chat.title or 'Group')}\nUser ID: <code>{req.from_user.id}</code>")
        except TelegramError as e:
            await join_requests.update_one({"chat_id": req.chat.id, "user_id": req.from_user.id}, {"$set": {"status": "failed", "error": str(e)[:300]}})
            await log(context, f"⚠️ <b>AUTO-APPROVE FAILED</b>\nGroup: {escape(req.chat.title or 'Group')}\nUser ID: <code>{req.from_user.id}</code>\nReason: {escape(str(e)[:250])}")

async def approve_mode(update, context):
    if not await is_admin(update, context): return await update.effective_message.reply_text("Admins only.")
    if not context.args or context.args[0].lower() not in ("request", "off", "on"):
        return await update.effective_message.reply_text("Use /approve request to enable auto-approval, or /approve off to disable it.")
    enabled = context.args[0].lower() in ("request", "on")
    await groups.update_one({"chat_id": update.effective_chat.id}, {"$set": {"chat_id": update.effective_chat.id, "auto_approve_requests": enabled}}, upsert=True)
    status = "ON — new join requests will be approved automatically." if enabled else "OFF — new join requests will stay pending."
    await update.effective_message.reply_text("✅ Auto-approve: " + status)

async def all_requests(update, context):
    if not await is_admin(update, context): return await update.effective_message.reply_text("Admins only.")
    args = [x.lower() for x in context.args]
    if args == ["accept"]:
        action = "accept"
    elif args == ["request", "dismiss"]:
        action = "dismiss"
    else:
        return await update.effective_message.reply_text("Use /all accept or /all request dismiss.")
    chat_id = update.effective_chat.id
    accepted = declined = failed = 0
    cursor = join_requests.find({"chat_id": chat_id, "status": "pending"}).sort("user_id", 1)
    async for row in cursor:
        uid = row["user_id"]
        try:
            if action == "accept":
                await context.bot.approve_chat_join_request(chat_id, uid)
                accepted += 1
                new_status = "approved"
            else:
                await context.bot.decline_chat_join_request(chat_id, uid)
                declined += 1
                new_status = "declined"
            await join_requests.update_one({"_id": row["_id"]}, {"$set": {"status": new_status}})
        except TelegramError as e:
            failed += 1
            await join_requests.update_one({"_id": row["_id"]}, {"$set": {"status": "failed", "error": str(e)[:300]}})
        await asyncio.sleep(0.05)
    action_text = "accept" if action == "accept" else "dismiss"
    await update.effective_message.reply_text(
        f"📋 <b>JOIN REQUEST REPORT</b>\n\n"
        f"✅ Accepted: <b>{accepted}</b>\n"
        f"❌ Declined: <b>{declined}</b>\n"
        f"⚠️ Could not process: <b>{failed}</b>\n\n"
        f"Action: <b>{action_text}</b>\n"
        f"<i>Telegram does not reliably identify deleted accounts; failed requests are not counted as deleted accounts.</i>",
        parse_mode="HTML",
    )

async def id_cmd(update, context):
    await update.effective_message.reply_text(f"Chat ID: <code>{update.effective_chat.id}</code>", parse_mode="HTML")

async def purge(update, context):
    if not await is_admin(update, context): return await update.effective_message.reply_text("Admins only.")
    try: count = max(1, min(int(context.args[0]) if context.args else 20, 100))
    except ValueError: return await update.effective_message.reply_text("Usage: /purge 20")
    chat_id, mid = update.effective_chat.id, update.effective_message.message_id
    deleted = 0
    for message_id in range(mid, max(0, mid-count-1), -1):
        try:
            await context.bot.delete_message(chat_id, message_id)
            deleted += 1
        except Exception: pass
    await context.bot.send_message(chat_id, f"🧹 Deleted {deleted} accessible messages.")

async def target(update):
    m = update.effective_message
    return m.reply_to_message.from_user if m and m.reply_to_message else None

async def ban(update, context):
    if not await is_admin(update, context): return await update.effective_message.reply_text("Admins only.")
    u = await target(update)
    if not u: return await update.effective_message.reply_text("Reply to a user's message with /ban.")
    if u.id in (OWNER_ID, context.bot.id): return await update.effective_message.reply_text("Protected account.")
    await context.bot.ban_chat_member(update.effective_chat.id, u.id)
    await update.effective_message.reply_text(f"🚫 Banned {u.full_name}.")

async def unban(update, context):
    if not await is_admin(update, context): return await update.effective_message.reply_text("Admins only.")
    if not context.args or not context.args[0].isdigit(): return await update.effective_message.reply_text("Usage: /unban USER_ID")
    await context.bot.unban_chat_member(update.effective_chat.id, int(context.args[0]), only_if_banned=True)
    await update.effective_message.reply_text("✅ User unbanned.")

async def mute(update, context):
    if not await is_admin(update, context): return await update.effective_message.reply_text("Admins only.")
    u = await target(update)
    if not u: return await update.effective_message.reply_text("Reply to a user's message with /mute.")
    if u.id in (OWNER_ID, context.bot.id): return await update.effective_message.reply_text("Protected account.")
    await context.bot.restrict_chat_member(update.effective_chat.id, u.id, ChatPermissions(can_send_messages=False))
    await update.effective_message.reply_text(f"🔇 Muted {u.full_name}.")

async def unmute(update, context):
    if not await is_admin(update, context): return await update.effective_message.reply_text("Admins only.")
    u = await target(update)
    if not u: return await update.effective_message.reply_text("Reply to a user's message with /unmute.")
    perms = ChatPermissions(can_send_messages=True, can_send_audios=True, can_send_documents=True, can_send_photos=True, can_send_videos=True, can_send_video_notes=True, can_send_voice_notes=True, can_send_polls=True, can_send_other_messages=True, can_add_web_page_previews=True)
    await context.bot.restrict_chat_member(update.effective_chat.id, u.id, perms)
    await update.effective_message.reply_text(f"🔊 Unmuted {u.full_name}.")

async def broadcast(update, context):
    if not update.effective_user or update.effective_user.id != OWNER_ID: return
    src = update.effective_message.reply_to_message
    if not src: return await update.effective_message.reply_text("Reply to a message with /broadcast.")
    sent = failed = 0
    async for row in users.find({}, {"user_id": 1}):
        try:
            await context.bot.copy_message(row["user_id"], src.chat_id, src.message_id)
            sent += 1
        except Exception: failed += 1
    async for row in groups.find({}, {"chat_id": 1}):
        try:
            await context.bot.copy_message(row["chat_id"], src.chat_id, src.message_id)
            sent += 1
        except Exception: failed += 1
    await update.effective_message.reply_text(f"Broadcast finished. Sent: {sent} | Failed: {failed}")

def register(app):
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("howtouse", howto))
    app.add_handler(CallbackQueryHandler(howto, pattern="^howto$"))
    app.add_handler(MessageHandler(filters.StatusUpdate.NEW_CHAT_MEMBERS, added))
    app.add_handler(ChatJoinRequestHandler(on_join_request))
    app.add_handler(MessageHandler(filters.ChatType.GROUPS & ~filters.COMMAND, track))
    app.add_handler(CommandHandler("id", id_cmd))
    app.add_handler(CommandHandler("purge", purge))
    app.add_handler(CommandHandler("approve", approve_mode))
    app.add_handler(CommandHandler("all", all_requests))
    app.add_handler(CommandHandler("ban", ban))
    app.add_handler(CommandHandler("unban", unban))
    app.add_handler(CommandHandler("mute", mute))
    app.add_handler(CommandHandler("unmute", unmute))
    app.add_handler(CommandHandler("broadcast", broadcast))
