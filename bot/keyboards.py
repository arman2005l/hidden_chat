from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

from bot import texts


def _btn(text: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data)


def main_menu_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=texts.BTN_GET_LINK)],
            [KeyboardButton(text=texts.BTN_SEND_NO_LINK)],
            [KeyboardButton(text=texts.BTN_SETTINGS), KeyboardButton(text=texts.BTN_BLOCKLIST)],
        ],
        resize_keyboard=True,
    )


def link_page_keyboard(link_url: str, is_active: bool) -> InlineKeyboardMarkup:
    toggle = texts.BTN_TOGGLE_DEACTIVATE if is_active else texts.BTN_TOGGLE_ACTIVATE
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [_btn(toggle, "l:t")],
            [InlineKeyboardButton(text=texts.BTN_SHARE_LINK, url=f"https://t.me/share/url?url={link_url}")],
        ]
    )


def settings_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [_btn(texts.BTN_ACTIVITY, "s:act")],
            [_btn(texts.BTN_WIPE_ALL, "s:wipe")],
            [_btn(texts.BTN_HELP, "s:help")],
        ]
    )


def back_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[_btn(texts.BTN_BACK, "s:back")]])


def card_keyboard(conv_id: int, show_contact: bool) -> InlineKeyboardMarkup:
    """دکمه‌ها فقط روی آخرین کارت هر گفتگو هستن."""
    rows = [
        [_btn(texts.BTN_REPLY, f"m:r:{conv_id}"), _btn(texts.BTN_BLOCK, f"m:b:{conv_id}")],
        [_btn(texts.BTN_SEEN, f"m:s:{conv_id}"), _btn(texts.BTN_CLEAR_CHAT, f"m:c:{conv_id}")],
    ]
    if show_contact:
        rows.append([_btn(texts.BTN_VIEW_CONTACT, f"m:k:{conv_id}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def confirm_clear_keyboard(conv_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [_btn(texts.BTN_CONFIRM_CLEAR, f"m:cy:{conv_id}"), _btn(texts.BTN_CANCEL, f"m:cn:{conv_id}")]
        ]
    )


def reveal_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[_btn(texts.BTN_DELETE_THIS, "x:d")]])


def flow_cancel_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[_btn(texts.BTN_CANCEL, "x:c")]])


def blocklist_keyboard(items: list[tuple[int, str]]) -> InlineKeyboardMarkup:
    """items: (block_id, label). فقط کد ناشناس نمایش داده می‌شه، نه اسم."""
    return InlineKeyboardMarkup(
        inline_keyboard=[[_btn(f"{texts.BTN_UNBLOCK} — {label}", f"bl:u:{bid}")] for bid, label in items]
    )


def wipe_pick_keyboard(items: list[tuple[int, str]]) -> InlineKeyboardMarkup:
    rows = [[_btn(f"💣 {label}", f"p:w:{cid}")] for cid, label in items]
    rows.append([_btn(texts.BTN_BACK, "s:back")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def wipe_confirm_keyboard(conv_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[_btn(texts.BTN_CONFIRM_CLEAR, f"p:wy:{conv_id}"), _btn(texts.BTN_CANCEL, "s:wipe")]]
    )
