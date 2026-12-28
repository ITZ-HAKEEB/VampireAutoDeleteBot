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
        await groups.update_one({"chat_id": chat_id}, {"$set": {"chat_id": chat_id, "title": chat.title, "selected_by": OWNER_ID}}, upsert=True)
        await update.effective_message.reply_text(
            f"✅ Group ID set successfully!\n\nGroup: {escape(chat.title or 'Unknown')}\nID: <code>{chat_id}</code>",
            parse_mode="HTML",
        )
    except (ValueError, TelegramError) as e:
        await update.effective_message.reply_text(f"Could not set this group. Check the ID and bot access.\n{escape(str(e)[:250])}", parse_mode="HTML")

async def all_delete(update, context):
    if update.effective_chat.type != "private":
        return await update.effective_message.reply_text("Use /all delete in the bot DM.")
    if not update.effective_user or update.effective_user.id != OWNER_ID:
        return await update.effective_message.reply_text("Owner only.")
    if [x.lower() for x in context.args] != ["delete"]:
        return await update.effective_message.reply_text("Use: /all delete")

    group = await groups.find_one({"selected_by": OWNER_ID})
    if not group:
        return await update.effective_message.reply_text("First select a group using /set GROUP_ID.")

    chat_id = group["chat_id"]
    last_id = int(group.get("latest_message_id", 0))
    if not last_id:
        return await update.effective_message.reply_text(
            "No message ID has been recorded for this group yet. Make sure the bot is an admin and can receive group messages, then try again."
        )

    status = await update.effective_message.reply_text(
        f"🧹 Starting full cleanup attempt\nGroup: {escape(group.get('title') or 'Group')}\nTarget: ALL senders — owner, admins, members and every bot\n"
        f"Message ID range: 1–{last_id}\n\nNo sender is excluded: owner, admins, members and all bots are included in the message-ID deletion attempt. The bot will try Telegram's bulk-delete method in batches. "
        f"Results will appear here only."
    )
    checked = bulk_ok = deleted_individual = failed = 0
    batch_size = 100

    # Telegram accepts up to 100 message IDs per bulk-delete request.
    # Trying the ID range also covers gaps where the bot did not receive each update,
    # but Telegram still decides whether each message is eligible for deletion.
    for high in range(last_id, 0, -batch_size):
        low = max(1, high - batch_size + 1)
        ids = list(range(high, low - 1, -1))
        checked += len(ids)
        try:
            await context.bot.delete_messages(chat_id=chat_id, message_ids=ids)
            bulk_ok += len(ids)
        except RetryAfter as e:
            await asyncio.sleep(float(e.retry_after) + 0.5)
            try:
                await context.bot.delete_messages(chat_id=chat_id, message_ids=ids)
                bulk_ok += len(ids)
            except TelegramError:
                # Fall back to individual deletion so one restricted/old message
                # does not prevent the rest of the batch from being attempted.
                for message_id in ids:
                    try:
                        await context.bot.delete_message(chat_id=chat_id, message_id=message_id)
                        deleted_individual += 1
                    except RetryAfter as retry:
                        await asyncio.sleep(float(retry.retry_after) + 0.5)
                        try:
                            await context.bot.delete_message(chat_id=chat_id, message_id=message_id)
                            deleted_individual += 1
                        except TelegramError:
                            failed += 1
                    except TelegramError:
                        failed += 1
        except TelegramError:
            for message_id in ids:
                try:
                    await context.bot.delete_message(chat_id=chat_id, message_id=message_id)
                    deleted_individual += 1
                except RetryAfter as e:
                    await asyncio.sleep(float(e.retry_after) + 0.5)
                    try:
                        await context.bot.delete_message(chat_id=chat_id, message_id=message_id)
                        deleted_individual += 1
                    except TelegramError:
                        failed += 1
                except TelegramError:
                    failed += 1

        if checked % 1000 == 0 or checked == last_id:
            try:
                await status.edit_text(
                    f"🧹 Cleanup running\nGroup: {escape(group.get('title') or 'Group')}\n"
                    f"IDs checked: {checked}\nBulk batches accepted: {bulk_ok // batch_size}\n"
                    f"Individual deletes confirmed: {deleted_individual}\nFailed/unavailable: {failed}"
                )
            except TelegramError:
                pass
        await asyncio.sleep(0.1)

    await status.edit_text(
        f"✅ <b>CLEANUP ATTEMPT FINISHED</b>\n\n"
        f"Group: {escape(group.get('title') or 'Group')}\n"
        f"Group ID: <code>{chat_id}</code>\n"
        f"Message IDs checked: <b>{checked}</b>\n"
        f"Bulk-delete IDs in accepted batches: <b>{bulk_ok}</b>\n"
        f"Individual deletes confirmed: <b>{deleted_individual}</b>\n"
        f"Failed / unavailable: <b>{failed}</b>\n\n"
        f"<i>All sender types were included; no owner/admin/bot exemption was applied. Telegram does not let bots read complete chat history or control other bots. "
        f"IDs in this range were attempted, but old messages, missing IDs, and messages blocked by Telegram permissions/limits may remain.</i>",
        parse_mode="HTML",
    )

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
    app.add_handler(CommandHandler("set", set_group, filters=filters.ChatType.PRIVATE))
    app.add_handler(CommandHandler("all", all_delete, filters=filters.ChatType.PRIVATE))
    app.add_handler(CommandHandler("approve", approve_mode, filters=filters.ChatType.GROUPS))
    app.add_handler(CommandHandler("all", all_requests, filters=filters.ChatType.GROUPS))
    app.add_handler(CommandHandler("id", id_cmd, filters=filters.ChatType.GROUPS))
    app.add_handler(CommandHandler("ban", ban, filters=filters.ChatType.GROUPS))
    app.add_handler(CommandHandler("unban", unban, filters=filters.ChatType.GROUPS))
    app.add_handler(CommandHandler("mute", mute, filters=filters.ChatType.GROUPS))
    app.add_handler(CommandHandler("unmute", unmute, filters=filters.ChatType.GROUPS))
    app.add_handler(CommandHandler("broadcast", broadcast, filters=filters.ChatType.PRIVATE))
    app.add_handler(MessageHandler(filters.ChatType.GROUPS, track), group=1)
