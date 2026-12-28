from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from .config import OWNER_URL, SUPPORT_URL
def start_keyboard(username):
    return InlineKeyboardMarkup([[InlineKeyboardButton("👑 Owner",url=OWNER_URL),InlineKeyboardButton("📢 Support",url=SUPPORT_URL)],[InlineKeyboardButton("📖 How To Use",callback_data="howto")],[InlineKeyboardButton("➕ Add Me In Your Group",url=f"https://t.me/{username}?startgroup=true")]])
def group_link_keyboard(link):
    return InlineKeyboardMarkup([[InlineKeyboardButton("🔗 Open Group",url=link)]])
