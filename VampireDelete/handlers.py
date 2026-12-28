import asyncio
from html import escape
from telegram import Update, ChatPermissions
from telegram.constants import ChatMemberStatus
from telegram.error import TelegramError, RetryAfter
from telegram.ext import (
    CommandHandler, CallbackQueryHandler, MessageHandler, ChatJoinRequestHandler,
    ContextTypes, filters,
)
from .config import OWNER_ID, LOGGER_ID
from .database import users, groups, join_requests, sudo_users, save_user, save_group, save_join_request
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
    if await is_sudo(u.id): return True
    try:
        m = await context.bot.get_chat_member(c.id, u.id)
        return m.status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER)
    except Exception: return False


async def is_sudo(user_id):
    if user_id == OWNER_ID:
        return True
    return await sudo_users.find_one({"user_id": user_id}) is not None


async def can_manage_group(update, context):
    user, chat = update.effective_user, update.effective_chat
    if not user or not chat:
        return False
    if await is_sudo(user.id):
        return True
    try:
        member = await context.bot.get_chat_member(chat.id, user.id)
        return member.status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER)
    except TelegramError:
        return False


async def addsudo(update, context):
    if not update.effective_user or not await is_sudo(update.effective_user.id):
        return await update.effective_message.reply_text("Use /all delete in your group as an admin, or ask the owner for SUDO access.")
    if not context.args or not context.args[0].isdigit():
        return await update.effective_message.reply_text("Usage: /addsudo USER_ID")
    user_id = int(context.args[0])
    if user_id == OWNER_ID:
        return await update.effective_message.reply_text("Owner already has full access.")
    await sudo_users.update_one({"user_id": user_id}, {"$set": {"user_id": user_id, "added_by": OWNER_ID}}, upsert=True)
    await update.effective_message.reply_text(f"✅ SUDO access granted to <code>{user_id}</code>.", parse_mode="HTML")


async def delsudo(update, context):
    if not update.effective_user or update.effective_user.id != OWNER_ID:
        return await update.effective_message.reply_text("Owner only.")
    if not context.args or not context.args[0].isdigit():
        return await update.effective_message.reply_text("Usage: /delsudo USER_ID")
    result = await sudo_users.delete_one({"user_id": int(context.args[0])})
    await update.effective_message.reply_text("✅ SUDO access removed." if result.deleted_count else "User is not in the SUDO list.")


async def sudolist(update, context):
    if not update.effective_user or update.effective_user.id != OWNER_ID:
        return await update.effective_message.reply_text("Owner only.")
    rows = []
    async for item in sudo_users.find({}, {"user_id": 1}).sort("user_id", 1):
        rows.append(str(item["user_id"]))
    body = "\\n".join(f"• <code>{x}</code>" for x in rows) if rows else "No SUDO users added."
    await update.effective_message.reply_text("👑 <b>SUDO USERS</b>\\n\\n" + body, parse_mode="HTML")


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    u = update.effective_user
    await save_user(u)
    await log(context, f"🟢 <b>BOT STARTED</b>\nName: {escape(u.full_name)}\nUsername: @{escape(u.username or 'N/A')}\nUser ID: <code>{u.id}</code>")
    me = await context.bot.get_me()
    await update.effective_message.reply_text(WELCOME, parse_mode="HTML", reply_markup=start_keyboard(me.username))

async def howto(update, context):
    text = ("📖 <b>HOW TO USE</b>\n\nAdd the bot to your group and promote it as admin. "
            "\nIn the bot DM: /set GROUP_ID — select a group.\n/all delete — delete messages the bot can access in the selected group."
            "\n/approve request — auto-approve new join requests.\n/approve off — turn auto-approve off."
            "\nIn the group: /all accept or /all request dismiss — process recorded join requests."
            "\n/ban, /unban USER_ID, /mute, /unmute — group moderation.\n/id — show chat ID."
            "\n\nTelegram does not let bots read full chat history; only received message updates can be tracked.")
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
    msg = update.effective_message
    chat = update.effective_chat
    if chat and msg:
        await save_group(chat)
        await groups.update_one({"chat_id": chat.id}, {"$max": {"latest_message_id": msg.message_id}})

async def set_group(update, context):
    if update.effective_chat.type != "private":
        return await update.effective_message.reply_text("Please use /set in the bot DM.")
    if not update.effective_user or update.effective_user.id != OWNER_ID:
        return await update.effective_message.reply_text("Owner only.")
    if not context.args:
        return await update.effective_message.reply_text("Use: /set GROUP_ID")
    try:
        chat_id = int(context.args[0])
        chat = await context.bot.get_chat(chat_id)
        member = await context.bot.get_chat_member(chat_id, context.bot.id)
        if member.status not in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER):
            return await update.effective_message.reply_text("Bot is not an admin in that group.")
        if not getattr(member, "can_delete_messages", False):
            return await update.effective_message.reply_text("Give the bot Delete Messages permission first.")
        await groups.update_one({"chat_id": chat_id}, {"$set": {"chat_id": chat_id, "title": chat.title, "selected_by": update.effective_user.id}}, upsert=True)
        await update.effective_message.reply_text(
            f"✅ Group ID set successfully!\n\nGroup: {escape(chat.title or 'Unknown')}\nID: <code>{chat_id}</code>",
            parse_mode="HTML",
        )
    except (ValueError, TelegramError) as e:
        await update.effective_message.reply_text(f"Could not set this group. Check the ID and bot access.\n{escape(str(e)[:250])}", parse_mode="HTML")

async def _cleanup_worker(application, chat_id, group, status_chat_id, status_message_id, last_id):
    bot = application.bot
    checked = bulk_ok = failed_batches = 0
    batch_size = 100
    title = escape(group.get("title") or "Group")

    for high in range(last_id, 0, -batch_size):
        low = max(1, high - batch_size + 1)
        ids = list(range(high, low - 1, -1))
        checked += len(ids)
        try:
            await bot.delete_messages(chat_id=chat_id, message_ids=ids)
            bulk_ok += len(ids)
        except RetryAfter as e:
            await asyncio.sleep(float(e.retry_after) + 1)
            try:
                await bot.delete_messages(chat_id=chat_id, message_ids=ids)
                bulk_ok += len(ids)
            except TelegramError:
                # A rejected batch is skipped; do not flood Telegram with
                # hundreds of individual requests for invalid message IDs.
                failed_batches += 1
        except TelegramError:
            # Continue with the next batch. One invalid/old message range
            # must never stop the complete cleanup job.
            failed_batches += 1
        except Exception:
            failed_batches += 1

        if checked % 1000 == 0 or checked == last_id:
            try:
                await bot.edit_message_text(
                    chat_id=status_chat_id,
                    message_id=status_message_id,
                    text=(
                        f"🧹 Cleanup is still running\\nGroup: {title}\\n"
                        f"IDs checked: {checked} / {last_id}\\n"
                        f"Bulk-delete IDs accepted: {bulk_ok}\\n"
                        f"Rejected batches skipped: {failed_batches}"
                    ),
                )
            except TelegramError:
                pass
        await asyncio.sleep(0.15)

    try:
        await bot.edit_message_text(
            chat_id=status_chat_id,
            message_id=status_message_id,
            text=(
                f"✅ <b>CLEANUP ATTEMPT FINISHED</b>\\n\\n"
                f"Group: {title}\\nGroup ID: <code>{chat_id}</code>\\n"
                f"Message IDs checked: <b>{checked}</b>\\n"
                f"Bulk-delete IDs accepted: <b>{bulk_ok}</b>\\n"
                f"Rejected batches skipped: <b>{failed_batches}</b>\\n\\n"
                f"<i>The job continued after rejected batches. Telegram may reject old, missing, "
                f"or otherwise ineligible messages. Bots cannot read complete chat history or "
                f"control other bots, so complete deletion cannot be guaranteed.</i>"
            ),
            parse_mode="HTML",
        )
    except TelegramError:
        pass


async def all_delete(update, context):
    user = update.effective_user
    chat = update.effective_chat
    if not user or not chat:
        return
    expected = ["delete"] if chat.type == "private" else ([], ["delete"])
    if (context.args and [x.lower() for x in context.args] not in (expected if isinstance(expected, tuple) else (expected,))) or (chat.type == "private" and [x.lower() for x in context.args] != ["delete"]):
        return await update.effective_message.reply_text("Use /all delete in DM or /cleanup in your group.")

    if chat.type == "private":
        if not await is_sudo(user.id):
            return await update.effective_message.reply_text("Use /all delete in your group as an admin, or ask the owner for SUDO access.")
        group = await groups.find_one({"selected_by": user.id})
        if not group:
            return await update.effective_message.reply_text("First use /set GROUP_ID to select a group.")
        chat_id = int(group["chat_id"])
    else:
        if not await can_manage_group(update, context):
            return await update.effective_message.reply_text("Only this group's admins, the bot owner, or SUDO users can run cleanup.")
        chat_id = chat.id
        group_chat = await context.bot.get_chat(chat_id)
        group = {"chat_id": chat_id, "title": group_chat.title or "Group"}

    try:
        bot_member = await context.bot.get_chat_member(chat_id, context.bot.id)
        if bot_member.status not in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER) or not getattr(bot_member, "can_delete_messages", False):
            return await update.effective_message.reply_text("Please promote the bot as admin and grant Delete Messages permission.")
    except TelegramError as e:
        return await update.effective_message.reply_text(f"Cannot verify bot permissions: {escape(str(e)[:200])}")

    tracked = await groups.find_one({"chat_id": chat_id}, {"latest_message_id": 1})
    last_id = int((tracked or {}).get("latest_message_id", 0))
    if not last_id:
        return await update.effective_message.reply_text("No messages have been tracked yet. Let the bot receive group messages, then retry.")

    running = context.application.bot_data.setdefault("cleanup_jobs", set())
    if chat_id in running:
        return await update.effective_message.reply_text("Cleanup is already running for this group. It will continue in the background.")

    status = await update.effective_message.reply_text(
        f"🧹 Cleanup started in <b>{escape(group.get('title') or 'Group')}</b>.\\n"
        f"Target: all sender types, where Telegram permits deletion.\\n"
        f"Message ID range: 1–{last_id}.\\n"
        f"This task will continue in the background.",
        parse_mode="HTML",
    )
    running.add(chat_id)

    async def run_job():
        try:
            await _cleanup_worker(context.application, chat_id, group, status.chat_id, status.message_id, last_id)
        finally:
            running.discard(chat_id)

    context.application.create_task(run_job(), name=f"cleanup-{chat_id}")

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
    if args == ["accept"]: action = "accept"
    elif args == ["request", "dismiss"]: action = "dismiss"
    else: return await update.effective_message.reply_text("Use /all accept or /all request dismiss.")
    chat_id = update.effective_chat.id
    accepted = declined = failed = 0
    async for row in join_requests.find({"chat_id": chat_id, "status": "pending"}).sort("user_id", 1):
        try:
            if action == "accept":
                await context.bot.approve_chat_join_request(chat_id, row["user_id"])
                accepted += 1
                new_status = "approved"
            else:
                await context.bot.decline_chat_join_request(chat_id, row["user_id"])
                declined += 1
                new_status = "declined"
            await join_requests.update_one({"_id": row["_id"]}, {"$set": {"status": new_status}})
        except TelegramError as e:
            failed += 1
            await join_requests.update_one({"_id": row["_id"]}, {"$set": {"status": "failed", "error": str(e)[:300]}})
        await asyncio.sleep(0.05)
    await update.effective_message.reply_text(
        f"📋 <b>JOIN REQUEST REPORT</b>\n\n✅ Accepted: <b>{accepted}</b>\n❌ Declined: <b>{declined}</b>\n⚠️ Could not process: <b>{failed}</b>",
        parse_mode="HTML",
    )

async def id_cmd(update, context):
    await update.effective_message.reply_text(f"Chat ID: <code>{update.effective_chat.id}</code>", parse_mode="HTML")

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
    app.add_handler(CommandHandler("addsudo", addsudo, filters=filters.ChatType.PRIVATE))
    app.add_handler(CommandHandler("delsudo", delsudo, filters=filters.ChatType.PRIVATE))
    app.add_handler(CommandHandler("sudolist", sudolist, filters=filters.ChatType.PRIVATE))
    app.add_handler(CommandHandler("set", set_group, filters=filters.ChatType.PRIVATE))
    app.add_handler(CommandHandler("all", all_delete, filters=filters.ChatType.PRIVATE))
    app.add_handler(CommandHandler("cleanup", all_delete, filters=filters.ChatType.GROUPS))
    app.add_handler(CommandHandler("approve", approve_mode, filters=filters.ChatType.GROUPS))
    app.add_handler(CommandHandler("all", all_requests, filters=filters.ChatType.GROUPS))
    app.add_handler(CommandHandler("id", id_cmd, filters=filters.ChatType.GROUPS))
    app.add_handler(CommandHandler("ban", ban, filters=filters.ChatType.GROUPS))
    app.add_handler(CommandHandler("unban", unban, filters=filters.ChatType.GROUPS))
    app.add_handler(CommandHandler("mute", mute, filters=filters.ChatType.GROUPS))
    app.add_handler(CommandHandler("unmute", unmute, filters=filters.ChatType.GROUPS))
    app.add_handler(CommandHandler("broadcast", broadcast, filters=filters.ChatType.PRIVATE))
    app.add_handler(MessageHandler(filters.ChatType.GROUPS, track), group=1)
