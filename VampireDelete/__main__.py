import logging
from telegram.ext import Application
from .config import BOT_TOKEN, LOGGER_ID
from .database import ensure_indexes
from .handlers import register
logging.basicConfig(level=logging.INFO,format="%(asctime)s | %(levelname)s | %(name)s | %(message)s")
async def post_init(app):
    await ensure_indexes()
    me=await app.bot.get_me()
    logging.info("Vampire Auto Delete Bot started as @%s",me.username)
    try:
        await app.bot.send_message(
            chat_id=LOGGER_ID,
            text="✅ <b>BOT STARTED SUCCESSFULLY</b>\n\nVampire Auto Delete Bot is online. Please try again.",
            parse_mode="HTML",
        )
    except Exception as exc:
        logging.error("Could not send startup message to logger group: %s", exc)
def main():
    app=Application.builder().token(BOT_TOKEN).post_init(post_init).build()
    register(app)
    app.run_polling(allowed_updates=["message","callback_query","my_chat_member","chat_join_request"])
if __name__=="__main__": main()
