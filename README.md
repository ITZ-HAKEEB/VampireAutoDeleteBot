# 🛡️ Vampire Auto Delete Bot

![Vampire Auto Delete](https://raw.githubusercontent.com/ITZ-HAKEEB/VampireAutoDeleteBot/main/assets/banner.svg)

**Fast Telegram group moderation and cleanup.**

[![Deploy to Heroku](https://www.herokucdn.com/deploy/button.svg)](https://heroku.com/deploy?template=https://github.com/ITZ-HAKEEB/VampireAutoDeleteBot)

[Updates & Support: @JERRY_UPDATES](https://t.me/JERRY_UPDATES)

## Features
- Start menu with Owner, Support, How To Use and Add Me In Your Group buttons.
- Logs user name, username and numeric ID when the bot is started.
- Logs group additions and adds an invite-link button when Telegram allows invite-link export.
- Admin-authorized recent-message purge, reply-based ban/mute, unban and unmute.
- Owner-only broadcast to users who started the bot and groups where the bot was added.
- MongoDB-backed user and group registry.

## Commands
- `/start` — open the welcome menu
- `/howtouse` — usage instructions
- `/id` — show current chat ID
- `/purge 20` — delete up to 20 recent accessible messages (maximum 100)
- `/ban` — reply to a user's message
- `/unban USER_ID` — unban a numeric user ID
- `/mute` / `/unmute` — reply to a user's message
- `/broadcast` — owner replies to a message to broadcast it

## Heroku deployment
1. Click **Deploy to Heroku**.
2. Set `BOT_TOKEN` from [@BotFather](https://t.me/BotFather).
3. Set `MONGO_URL` to your MongoDB connection URI.
4. Confirm `OWNER_ID=9060147147`, `LOGGER_ID=-1005774119186`, `SUPPORT_URL=https://t.me/JERRY_UPDATES`, and `OWNER_URL`.
5. Deploy and run the `worker` process. Promote the bot with only the permissions it needs.

## Important Telegram API limits
- Bots cannot access hidden, deleted, or otherwise inaccessible messages.
- Telegram limits message deletion by message age and bot permissions. `/purge` is capped at 100 recent message IDs per run.
- The Bot API does not provide a complete member list for arbitrary groups; mass `/banall`, `/unbanall`, and `/muteall` operations are not included.
- Broadcast reaches only users who have started the bot and groups where it has been recorded. Telegram rate limits and privacy settings can cause delivery failures.
- Never commit your bot token or database credentials.
