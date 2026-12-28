# 🛡️ Vampire Auto Delete Bot

![Vampire Auto Delete](https://raw.githubusercontent.com/ITZ-HAKEEB/VampireAutoDeleteBot/main/assets/banner.svg)

**Fast Telegram group moderation and cleanup.**

[![Deploy to Heroku](https://www.herokucdn.com/deploy/button.svg)](https://heroku.com/deploy?template=https://github.com/ITZ-HAKEEB/VampireAutoDeleteBot)

[Updates & Support: @JERRY_UPDATES](https://t.me/JERRY_UPDATES)

## Features
- Start menu with Owner, Support, How To Use and Add Me In Your Group buttons.
- Logs user name, username and numeric ID when the bot is started.
- Logs group additions and adds an invite-link button when Telegram allows invite-link export.
- Public group-admin cleanup with `/cleanup`, private owner/SUDO group selection, plus reply-based ban/mute, unban and unmute.
- SUDO role management: owner can grant/revoke trusted SUDO users.
- Join-request manager: auto-approve new requests, bulk-approve or bulk-decline requests recorded by the bot, with a group summary report.
- Owner-only broadcast to users who started the bot and groups where the bot was added.
- MongoDB-backed user and group registry.

## Commands
- `/start` — open the welcome menu
- `/howtouse` — usage instructions
- `/id` — show current chat ID
- `/set GROUP_ID` — select a group privately in bot DM (owner only)\n- `/all delete` — delete message IDs the bot has tracked in the selected group, with progress and final report in DM
- `/ban` — reply to a user's message
- `/unban USER_ID` — unban a numeric user ID
- `/mute` / `/unmute` — reply to a user's message
- `/approve request` — automatically approve each new join request; `/approve off` disables it
- `/all accept` — approve all pending requests recorded by the bot
- `/all request dismiss` — decline all pending requests recorded by the bot
- `/broadcast` — owner replies to a message to broadcast it
- `/addsudo USER_ID`, `/delsudo USER_ID`, `/sudolist` — owner-only SUDO management

## Heroku deployment
1. Click **Deploy to Heroku**.
2. Set `BOT_TOKEN` from [@BotFather](https://t.me/BotFather).
3. Set `MONGO_URL` to your MongoDB connection URI.
4. Confirm `OWNER_ID=9060147147`, `LOGGER_ID=-1005774119186`, `SUPPORT_URL=https://t.me/JERRY_UPDATES`, and `OWNER_URL`.
5. Deploy and run the `worker` process. Promote the bot as an administrator and grant **Delete Messages** and **Invite Users via Link** permissions. For tracking ordinary group messages, disable privacy mode for the bot via BotFather.

## Important Telegram API limits
- Bots cannot fetch complete group history or control other bots. Cleanup attempts the message-ID range up to the latest ID recorded by this bot (bulk requests also cover gaps in that range), but Telegram may reject old, unavailable, or otherwise ineligible messages. Messages sent after the latest recorded ID, or in a group the bot cannot observe, are not discoverable.
- Telegram limits message deletion by message age and bot permissions; the final report separates deleted from unavailable/failed message IDs.
- The Bot API does not provide a complete member list for arbitrary groups; mass `/banall`, `/unbanall`, and `/muteall` operations are not included.
- Join-request commands only process requests the bot has received and stored. Telegram Bot API does not offer a method to list every already-pending request from before the bot began recording them.
- Telegram Bot API does not reliably expose whether a requester account is deleted. The report therefore separates accepted, declined, and failed requests instead of guessing a deleted-account count.
- Broadcast reaches only users who have started the bot and groups where it has been recorded. Telegram rate limits and privacy settings can cause delivery failures.
- Never commit your bot token or database credentials.
