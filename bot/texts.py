# -*- coding: utf-8 -*-
"""همه‌ی متن‌های ربات. متن‌ها ساده‌ن (بدون parse_mode)؛ هیچ متن کاربری وارد قالب‌بندی نمی‌شه."""

WELCOME = (
    "🦇 به خفاش خوش اومدی!\n\n"
    "این ربات یه فضای کاملاً ناشناسه برای گفتگو. پیام‌هایی که برات می‌فرستن "
    "به‌صورت پیش‌فرض بدون نام و نشون به دستت می‌رسه.\n\n"
    "⚠️ توجه: بعضی حساب‌های دارای دسترسی بالا (صاحبان لینک) می‌تونن در شرایط خاص "
    "هویت فرستنده رو ببینن. لطفاً هر چیزی که می‌فرستی رو با همین آگاهی بفرست."
)
MAIN_MENU_HINT = "از دکمه‌های پایین یکی رو انتخاب کن 👇"

# منو (Reply Keyboard)
BTN_GET_LINK = "🔗 دریافت لینک من"
BTN_SEND_NO_LINK = "✉️ ارسال ناشناس بدون لینک"
BTN_SETTINGS = "⚙️ تنظیمات"
BTN_BLOCKLIST = "🚫 لیست بلاکی‌ها"
MENU_BUTTONS = {BTN_GET_LINK, BTN_SEND_NO_LINK, BTN_SETTINGS, BTN_BLOCKLIST}

# صفحه‌ی لینک
LINK_STATUS_ACTIVE = "فعال ✅"
LINK_STATUS_INACTIVE = "غیرفعال ❌"
BTN_TOGGLE_ACTIVATE = "✅ فعال‌سازی لینک"
BTN_TOGGLE_DEACTIVATE = "⏸ غیرفعال‌سازی موقت لینک"
BTN_SHARE_LINK = "📤 اشتراک‌گذاری لینک"
BTN_BACK = "🔙 بازگشت"


def link_page(link_url: str, is_active: bool) -> str:
    status = LINK_STATUS_ACTIVE if is_active else LINK_STATUS_INACTIVE
    return (
        f"وضعیت لینک: {status}\n\n"
        f"لینک ناشناس شما:\n{link_url}\n\n"
        "این لینک رو برای دوستات بفرست تا هرچی تو دلشونه رو کاملاً ناشناس بهت بگن.\n"
        "با دکمه‌ی زیر می‌تونی موقتاً لینکت رو غیرفعال/فعال کنی؛ وقتی غیرفعاله، "
        "کسی نمی‌تونه پیام جدیدی از این طریق برات بفرسته."
    )


LINK_INACTIVE_FOR_VISITOR = (
    "این لینک در حال حاضر توسط صاحبش غیرفعال شده و نمی‌تونی از این طریق پیام بفرستی."
)
INVALID_LINK = "این لینک معتبر نیست."


def link_greeting(owner_first_name: str) -> str:
    name = owner_first_name or "یه نفر"
    return (
        f"سلام 👋 من طرف {name} هستم.\n\n"
        "هر حرفی داری بدون این‌که اسمت نشون داده بشه همین‌جا بنویس و بفرست. ✍️"
    )


# ارسال بدون لینک
PROMPT_TARGET_USERNAME = (
    "یوزرنیم فرد مورد نظر رو بدون @ بفرست.\n"
    "توجه: طرف باید قبلاً حداقل یک‌بار ربات رو استارت کرده باشه."
)
TARGET_NOT_FOUND = "کاربری با این یوزرنیم پیدا نشد یا هنوز ربات رو استارت نکرده."
TARGET_IS_SELF = "نمی‌تونی برای خودت پیام ناشناس بفرستی."
PROMPT_TYPE_MESSAGE = "✍️ حالا پیامت رو بنویس و بفرست."

# مسیردهی
NO_TARGET_HINT = (
    "برای جواب دادن، روی پیامی که می‌خوای جوابش رو بدی ریپلای بزن "
    "یا دکمه‌ی «↩️ پاسخ» رو بزن."
)
REPLY_MODE_TOAST = "پاسخت رو همین‌جا بنویس ✍️"

# دکمه‌های کارت
BTN_REPLY = "↩️ پاسخ"
BTN_BLOCK = "🚫 بلاک"
BTN_SEEN = "👁 دیدم"
BTN_CLEAR_CHAT = "🧹 پاک کردن چت"
BTN_VIEW_CONTACT = "🕵️ مشاهده مخاطب"
BTN_CONFIRM_CLEAR = "✅ بله، پاک کن"
BTN_CANCEL = "↩️ انصراف"
BTN_DELETE_THIS = "🗑 حذف این پیام"

SEEN_TOAST = "به فرستنده خبر دادم که دیدی 👁"
BLOCK_SUCCESS = "🚫 این کاربر بلاک شد و دیگه نمی‌تونه برات پیام بفرسته."
BLOCK_ALREADY = "این کاربر از قبل بلاک بود."
BLOCKED_CANT_SEND = "امکان ارسال پیام به این گفتگو وجود نداره."
YOU_BLOCKED_HINT = "این کاربر رو بلاک کردی. اول از «لیست بلاکی‌ها» آنبلاکش کن."
CHAT_CLEARED = "🧹 تاریخچه‌ی این گفتگو از نظر شما پاک شد."
CLEAR_CONFIRM_TOAST = "مطمئنی؟ برای پاک شدن، دکمه‌ی «بله» رو بزن."

# سلام و تأییدیه
DELIVERED_FALLBACK = "✅ ارسال شد."
FAIL_BOT_BLOCKED = "پیام ارسال نشد؛ احتمالاً طرف مقابل ربات رو متوقف کرده."
FAIL_VOICE = "این کاربر دریافت پیام صوتی رو بسته؛ می‌تونی متن بفرستی."
FAIL_GENERIC = "مشکلی پیش اومد و پیام ارسال نشد. دوباره تلاش کن."
UNSUPPORTED_KIND = "این نوع پیام پشتیبانی نمی‌شه."
TOO_FAST = "یه کم آروم‌تر 🙂 چند ثانیه‌ی دیگه دوباره بفرست."
TOO_MANY_UNANSWERED = "چند پیام بی‌پاسخ داری؛ صبر کن تا طرف مقابل جواب بده."
DAILY_LIMIT_HIT = "امروز به سقف پیام این گفتگو رسیدی. فردا دوباره امتحان کن."
CONV_CLOSED_NOTICE = "این گفتگو بسته شد."

# تنظیمات
BTN_ACTIVITY = "📊 فعالیت‌های من"
BTN_WIPE_ALL = "💣 حذف کامل گفتگوها"
BTN_HELP = "ℹ️ راهنما"


def settings_page(is_special: bool, link_active: bool) -> str:
    lines = ["⚙️ تنظیمات", "", "🔗 وضعیت لینک: " + (LINK_STATUS_ACTIVE if link_active else LINK_STATUS_INACTIVE)]
    if is_special:  # فقط برای دارندگان دسترسی ویژه نمایش داده می‌شه
        lines.append("🕵️ دسترسی ویژه: فعال")
    lines += ["", "برای مدیریت لینک از دکمه‌ی «دریافت لینک من» در منو استفاده کن."]
    return "\n".join(lines)


ACTIVITY_EMPTY = "هنوز گفتگویی نداری."
WIPE_PICK = "کدوم گفتگو رو از دو طرف کامل پاک کنم؟ (قابل بازگشت نیست)"
WIPE_CONFIRM = "مطمئنی این گفتگو برای هر دو طرف کامل پاک بشه؟"
WIPE_DONE = "💣 گفتگو از دو طرف پاک شد."
DEL_DONE_HINT = "برای حذف پیام از دو طرف، روی پیام خودت ریپلای بزن و /del بفرست."
DEL_FAILED = "این پیام قابل حذف نبود."

HELP = (
    "ℹ️ راهنما\n\n"
    "🔗 «دریافت لینک من»: لینک ناشناس خودت رو بگیر و بفرست.\n"
    "✉️ «ارسال ناشناس بدون لینک»: با یوزرنیم به یه نفر که ربات رو استارت کرده پیام بده.\n"
    "↩️ جواب دادن: روی پیام ریپلای بزن، یا دکمه‌ی «پاسخ» رو بزن.\n"
    "🚫 بلاک: دکمه‌ی «بلاک» زیر آخرین پیام، یا ریپلای + /block\n"
    "🗑 حذف پیام خودت از دو طرف: ریپلای روی پیام + /del\n"
    "🧹 «پاک کردن چت»: فقط از چت خودت پاک می‌شه."
)

# بلاک‌لیست
BLOCKLIST_EMPTY = "لیست بلاکی‌های شما خالیه."
BTN_UNBLOCK = "✅ آنبلاک"


def blocklist_header(count: int) -> str:
    return f"🚫 لیست بلاکی‌های شما ({count} نفر):"


# دسترسی ویژه
UNLOCK_SUCCESS = "🕵️ فعال شد."
UNLOCK_WRONG = "کلید نادرسته."
UNLOCK_LOCKED = "تلاش‌های زیادی انجام شده؛ کمی بعد دوباره امتحان کن."
UNLOCK_ALREADY = "از قبل فعاله."
LOCK_DONE = "غیرفعال شد."
UNKNOWN_COMMAND = "این دستور رو نمی‌شناسم. /help"


def contact_revealed(
    name: str, username: str | None, user_id: int, first_at: str, count: int
) -> str:
    uname = f"@{username}" if username else "بدون یوزرنیم"
    return (
        "🕵️ هویت فرستنده\n"
        f"نام: {name or '—'}\n"
        f"یوزرنیم: {uname}\n"
        f"آیدی عددی: {user_id}\n"
        f"اولین پیام: {first_at}\n"
        f"تعداد پیام‌های گفتگو: {count}"
    )


NEUTRAL_OK = "انجام شد."
GENERIC_ERROR = "مشکلی پیش اومد، لطفاً دوباره تلاش کن."
CANCELLED = "لغو شد."
