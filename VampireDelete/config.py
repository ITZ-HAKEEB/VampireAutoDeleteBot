import os
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
OWNER_ID = int(os.getenv("OWNER_ID", "9060147147"))
LOGGER_ID = int(os.getenv("LOGGER_ID", "-1005774119186"))
SUPPORT_URL = os.getenv("SUPPORT_URL", "https://t.me/JERRY_UPDATES")
OWNER_URL = os.getenv("OWNER_URL", "https://t.me/ITZ_HAKEEB")
MONGO_URL = os.getenv("MONGO_URL", "").strip()
if not BOT_TOKEN: raise RuntimeError("BOT_TOKEN is missing")
if not MONGO_URL: raise RuntimeError("MONGO_URL is missing")
