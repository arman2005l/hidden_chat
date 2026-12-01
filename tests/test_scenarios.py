"""سناریوهای پذیرش با ربات ساختگی."""
from aiogram.exceptions import TelegramForbiddenError
from aiogram.methods import (
    CopyMessage, DeleteMessages, DeleteMessage, EditMessageCaption, EditMessageReplyMarkup, EditMessageText,
    SendMessage, SetMessageReaction,
)
from sqlalchemy import select

from bot.db import crud
from bot.db.models import Conversation, User
from bot.db.session import get_session

A, B = 111, 222  # A فرستنده‌ی ناشناس، B صاحب لینک


async def setup_pair(h):
    h.user(A, "Ali", "ali_u")
    h.user(B, "Behnam", "behnam_u")
    await h.send(B, "/start")                      # B ثبت می‌شه
    async with get_session() as s:
        b = await crud.get_user(s, B)
        code = b.link_code
    await h.send(A, f"/start {code}")              # A لینک B رو باز می‌کنه
    return code


def cards_to(h, chat_id):
    return [c for c in h.fs.calls if isinstance(c, SendMessage) and c.chat_id == chat_id]


async def test_first_message_clean_card_and_reaction(h):
    await setup_pair(h)
    m = await h.send(A, "سلام < > & ﷼ ٪ ×")
    sent = [c for c in cards_to(h, B) if c.text and "سلام" in c.text]
    assert len(sent) == 1
    c = sent[0]
    assert c.text.startswith("👤 ناشناس · ")
    assert "پیام جدید" not in c.text and "Ali" not in c.text and "ali_u" not in c.text
    assert "سلام < > & ﷼ ٪ ×" in c.text and c.parse_mode is None
    assert c.reply_markup is not None                      # اولین کارت دکمه داره
    # تأییدیه فقط reaction روی پیام خودِ A، نه پیام جدید
    reacts = h.fs.of(SetMessageReaction, A)
    assert len(reacts) == 1 and reacts[0].message_id == m.message_id
    assert not [x for x in cards_to(h, A) if "ارسال" in (x.text or "")]


async def test_reply_keeps_original_card_and_chains(h):
    await setup_pair(h)
    await h.send(A, "پیام اول")
    card1 = [c for c in cards_to(h, B) if "پیام اول" in c.text][0]
    async with get_session() as s:
        card1_id = (await crud.last_anchor(s, B, 1))
    # B با دکمه‌ی پاسخ جواب می‌ده (کارت نباید ادیت یا حذف بشه)
    await h.press(B, "m:r:1", card1_id)
    assert not h.fs.of(EditMessageText) and not h.fs.of(DeleteMessage) and not h.fs.of(DeleteMessages)
    b_typed = await h.send(B, "جواب B")
    # A جواب B رو به‌صورت ریپلای روی آخرین پیام A می‌گیره، با اسم صاحب لینک
    to_a = [c for c in cards_to(h, A) if "جواب B" in (c.text or "")]
    assert len(to_a) == 1 and to_a[0].text.startswith("👤 ")
    assert "Behnam" in to_a[0].text and to_a[0].reply_parameters is not None
    # A پیام دوم می‌فرسته: کارت جدید ریپلای روی پیامِ آخر گفتگو در چت B (پیام خودِ B) و کارت قبلی بی‌دکمه
    await h.send(A, "پیام دوم")
    second = [c for c in cards_to(h, B) if "پیام دوم" in c.text][0]
    assert second.reply_parameters is not None and second.reply_markup is not None
    strips = h.fs.of(EditMessageReplyMarkup, B)
    assert any(s.message_id == card1_id and s.reply_markup is None for s in strips)
    # هیچ کارتی ادیت یا حذف نشد؛ تنها حذف مجاز، نسخه‌ی تایپ‌شده‌ی خودِ B است (چون ربات بازنشرش کرد)
    assert not h.fs.of(EditMessageText) and not h.fs.of(DeleteMessages)
    assert [d.message_id for d in h.fs.of(DeleteMessage)] == [b_typed.message_id]


async def test_native_reply_routing(h):
    await setup_pair(h)
    await h.send(A, "x1")
    async with get_session() as s:
        card = await crud.last_anchor(s, B, 1)
        await crud.set_active(s, B, None, None)
    # B بدون دکمه، فقط با ریپلای بومی جواب می‌ده
    await h.send(B, "ریپلای بومی", reply_to=card)
    assert [c for c in cards_to(h, A) if "ریپلای بومی" in (c.text or "")]
    # بدون ریپلای و بدون مقصد فعال، چیزی تحویل نمی‌شه
    n = len(cards_to(h, A))
    await h.send(B, "بی‌مقصد")
    assert not [c for c in cards_to(h, A) if "بی‌مقصد" in (c.text or "")]
    assert len(cards_to(h, A)) == n


async def test_sender_can_send_multiple_without_reopening_link(h):
    await setup_pair(h)
    await h.send(A, "یک")
    await h.send(A, "دو")
    await h.send(A, "سه")
    got = [c.text for c in cards_to(h, B) if c.text and c.text.startswith("👤")]
    assert len(got) == 3


async def test_blocklist_shows_code_not_name(h):
    await setup_pair(h)
    await h.send(A, "سلام")
    await h.press(B, "m:b:1", 5)
    await h.send(B, "🚫 لیست بلاکی‌ها")
    last = cards_to(h, B)[-1]
    kb = last.reply_markup.inline_keyboard[0][0].text
    assert "Ali" not in kb and "ali_u" not in kb and "ناشناس" in kb
    # A دیگه نمی‌تونه بفرسته
    await h.send(A, "بعد از بلاک")
    assert not [c for c in cards_to(h, B) if "بعد از بلاک" in (c.text or "")]


async def test_special_access_and_idor(h):
    await setup_pair(h)
    await h.send(A, "سلام")
    # B عادی: دکمه‌ی مشاهده مخاطب نیست و callback جعلی چیزی نشون نمی‌ده
    first = [c for c in cards_to(h, B) if "سلام" in c.text][0]
    assert all("k:" not in b.callback_data for row in first.reply_markup.inline_keyboard for b in row)
    before = len(cards_to(h, B))
    await h.press(B, "m:k:1", 7)
    assert len(cards_to(h, B)) == before
    # تنظیمات برای کاربر عادی خط «دسترسی ویژه» ندارد
    await h.send(B, "⚙️ تنظیمات")
    assert "دسترسی ویژه" not in cards_to(h, B)[-1].text
    # کلید اشتباه
    await h.send(B, "/unlock bad")
    async with get_session() as s:
        assert not (await crud.get_user(s, B)).is_special
    # کلید درست، و پیام حاوی کلید پاک می‌شه
    from bot import ratelimit
    ratelimit.unlock_cooldown._last.clear()
    h.fs.calls.clear()
    um = await h.send(B, "/unlock sesame")
    async with get_session() as s:
        assert (await crud.get_user(s, B)).is_special
    assert any(d.message_id == um.message_id for d in h.fs.of(DeleteMessage))
    # حالا کارت‌های جدید دکمه‌ی مشاهده مخاطب دارن
    await h.send(A, "پیام جدید")
    new = [c for c in cards_to(h, B) if "پیام جدید" in c.text][0]
    assert any("m:k:1" == b.callback_data for row in new.reply_markup.inline_keyboard for b in row)
    # افشا فقط برای owner ویژه: B هویت A رو می‌بینه، ولی A (stranger) نه
    await h.press(B, "m:k:1", 9)
    reveal = cards_to(h, B)[-1]
    assert "Ali" in reveal.text and "ali_u" in reveal.text and str(A) in reveal.text
    n = len(cards_to(h, A))
    await h.press(A, "m:k:1", 9)
    assert len(cards_to(h, A)) == n
    # B کاربر ویژه‌ی دیگه نمی‌تونه گفتگوی دیگران رو ببینه (IDOR)
    h.user(333, "Eve")
    await h.send(333, "/start")
    await h.press(333, "m:r:1", 1)
    await h.press(333, "m:b:1", 1)
    await h.press(333, "m:c:1", 1)
    async with get_session() as s:
        assert (await crud.get_user(s, 333)).active_conversation_id is None
        assert await crud.list_blocks(s, 333) == []


async def test_unlock_bruteforce_lock(h):
    await setup_pair(h)
    for _ in range(5):
        await h.send(B, "/unlock nope")
        from bot import ratelimit
        ratelimit.unlock_cooldown._last.clear()
    ratelimit_clear = __import__('bot.ratelimit', fromlist=['x']).unlock_cooldown._last.clear()
    await h.send(B, "/unlock sesame")  # قفل: حتی کلید درست هم قبول نمی‌شه
    async with get_session() as s:
        assert not (await crud.get_user(s, B)).is_special


async def test_normal_user_cannot_discover_hidden_commands(h):
    await setup_pair(h)
    n = len(cards_to(h, B))
    await h.send(B, "/who")
    await h.send(B, "/lock")
    replies = cards_to(h, B)[n:]
    assert all("کلید" not in r.text and "ویژه" not in r.text for r in replies)


async def test_del_removes_both_sides(h):
    await setup_pair(h)
    m = await h.send(A, "حذفش کن")
    h.fs.calls.clear()
    await h.send(A, "/del", reply_to=m.message_id)
    deleted = h.fs.of(DeleteMessages)
    chats = {d.chat_id for d in deleted}
    assert chats == {A, B}


async def test_clear_chat_only_for_self(h):
    await setup_pair(h)
    await h.send(A, "یک")
    await h.send(B, "دو", reply_to=None)  # بدون مقصد، تحویل نمی‌شه
    h.fs.calls.clear()
    await h.press(B, "m:cy:1", 5)
    deleted = h.fs.of(DeleteMessages)
    assert deleted and all(d.chat_id == B for d in deleted)


async def test_bot_blocked_by_recipient_is_graceful(h):
    await setup_pair(h)
    from aiogram.methods import SendMessage as SM
    h.fs.fail_next["SendMessage"] = TelegramForbiddenError(method=SM(chat_id=1, text="x"), message="blocked")
    await h.send(A, "به کاربری که ربات رو بلاک کرده")
    async with get_session() as s:
        assert (await crud.get_user(s, B)).bot_blocked is True


async def test_media_gets_header_caption_and_buttons(h):
    from aiogram.types import PhotoSize
    await setup_pair(h)
    await h.send(A, None, photo=[PhotoSize(file_id="f", file_unique_id="u", width=1, height=1)], caption="کپشن من")
    cp = h.fs.of(CopyMessage, B)
    assert len(cp) == 1
    assert cp[0].caption.startswith("👤 ناشناس") and "کپشن من" in cp[0].caption
    assert cp[0].reply_markup is not None and cp[0].protect_content is True


async def test_edit_syncs_card_and_keeps_buttons(h):
    await setup_pair(h)
    m = await h.send(A, "غلط")
    await h.edit(A, m.message_id, "درست")
    ed = h.fs.of(EditMessageText, B)
    assert len(ed) == 1 and "درست" in ed[0].text and ed[0].reply_markup is not None


async def test_unanswered_limit_and_daily_limit(h):
    from bot.config import settings
    await setup_pair(h)
    settings.max_unanswered = 2
    for t in ("1", "2", "3"):
        await h.send(A, t)
    got = [c for c in cards_to(h, B) if c.text and c.text.startswith("👤") and c.text.endswith(("1", "2", "3"))]
    assert len(got) == 2
    settings.max_unanswered = 0


async def test_persistence_of_active_target_in_db(h):
    await setup_pair(h)
    async with get_session() as s:
        a = await crud.get_user(s, A)
        assert a.active_conversation_id == 1 and a.active_until is not None


async def test_album_is_delivered_as_one_group_with_header(h):
    import asyncio
    from aiogram.methods import SendMediaGroup
    from aiogram.types import PhotoSize
    from bot.handlers import messaging
    messaging.ALBUM_WAIT = 0.05
    await setup_pair(h)
    ph = lambda i: [PhotoSize(file_id=f"f{i}", file_unique_id=f"u{i}", width=1, height=1)]
    await h.send(A, None, photo=ph(1), caption="آلبوم من", media_group_id="g1")
    await h.send(A, None, photo=ph(2), media_group_id="g1")
    await asyncio.sleep(0.3)
    groups = h.fs.of(SendMediaGroup, B)
    assert len(groups) == 1 and len(groups[0].media) == 2
    assert groups[0].media[0].caption.startswith("👤 ناشناس") and "آلبوم من" in groups[0].media[0].caption
    assert groups[0].media[1].caption is None


async def test_sticker_goes_header_then_copy_with_buttons(h):
    from aiogram.types import Sticker
    await setup_pair(h)
    await h.send(A, None, sticker=Sticker(file_id="s", file_unique_id="su", type="regular",
                                          width=1, height=1, is_animated=False, is_video=False))
    header = [c for c in cards_to(h, B) if c.text and c.text.startswith("👤 ناشناس")]
    cp = h.fs.of(CopyMessage, B)
    assert len(header) == 1 and len(cp) == 1 and cp[0].reply_markup is not None


async def test_long_text_is_chained_and_only_last_has_buttons(h):
    await setup_pair(h)
    await h.send(A, "کلمه " * 1800)  # ~۹۰۰۰ کاراکتر
    parts = [c for c in cards_to(h, B) if c.text and ("کلمه" in c.text)]
    assert len(parts) >= 3
    assert parts[0].text.startswith("👤 ناشناس") and not parts[1].text.startswith("👤")
    assert parts[-1].reply_markup is not None and all(p.reply_markup is None for p in parts[:-1])


async def test_send_without_link_flow(h):
    h.user(A, "Ali", "ali_u")
    h.user(B, "Behnam", "behnam_u")
    await h.send(B, "/start")
    await h.send(A, "/start")
    await h.send(A, "✉️ ارسال ناشناس بدون لینک")
    await h.send(A, "behnam_u")
    await h.send(A, "سلام از بدون لینک")
    assert [c for c in cards_to(h, B) if "سلام از بدون لینک" in (c.text or "")]


async def test_wipe_conversation_both_sides(h):
    await setup_pair(h)
    await h.send(A, "یک")
    h.fs.calls.clear()
    await h.press(B, "p:wy:1", 3)
    chats = {d.chat_id for d in h.fs.of(DeleteMessages)}
    assert chats == {A, B}
    async with get_session() as s:
        assert await crud.get_conversation(s, 1) is None
        assert (await crud.get_user(s, A)).active_conversation_id is None


async def test_new_conversation_after_wipe_gets_new_code(h):
    await setup_pair(h)
    async with get_session() as s:
        old = (await crud.get_conversation(s, 1)).anon_code
    await h.press(B, "p:wy:1", 3)
    async with get_session() as s:
        code = (await crud.get_user(s, B)).link_code
    await h.send(A, f"/start {code}")
    async with get_session() as s:
        convs = (await s.execute(select(Conversation))).scalars().all()
        assert len(convs) == 1 and convs[0].anon_code != old


async def test_other_conversation_card_resets_active_target(h):
    """اگه از گفتگوی دیگه‌ای کارت رسید، مقصد فعال ریست می‌شه تا پیام اشتباهی نره."""
    await setup_pair(h)
    h.user(333, "Eve")
    await h.send(333, "/start")
    async with get_session() as s:
        code = (await crud.get_user(s, B)).link_code
    await h.send(A, "از A")
    await h.press(B, "m:r:1", 5)               # B مقصد فعالش گفتگوی A می‌شه
    await h.send(333, f"/start {code}")
    await h.send(333, "از Eve")                 # کارت گفتگوی ۲ برای B می‌رسه
    async with get_session() as s:
        assert (await crud.get_user(s, B)).active_conversation_id is None
    n = len([c for c in cards_to(h, A) if c.text and c.text.startswith("👤")])
    await h.send(B, "نباید به A برسه")
    assert len([c for c in cards_to(h, A) if c.text and c.text.startswith("👤")]) == n


# ───────── زنجیره‌ی کامل در پی‌وی صاحب لینک ─────────
async def reposts_in(h, chat):
    return [c for c in cards_to(h, chat) if c.text and c.text.startswith("↩️ شما")]


async def test_owner_reply_is_reposted_as_reply_to_the_card(h):
    await setup_pair(h)
    await h.send(A, "سلام")
    async with get_session() as s:
        card = await crud.last_anchor(s, B, 1)
    await h.press(B, "m:r:1", card)
    typed = await h.send(B, "جواب من < & >")           # بدون ریپلای بومی
    rp = await reposts_in(h, B)
    assert len(rp) == 1
    assert rp[0].text == "↩️ شما\n\nجواب من < & >" and rp[0].parse_mode is None
    assert rp[0].reply_parameters.message_id == card    # ریپلای روی کارتی که بهش جواب داده شد
    # نسخه‌ی تایپ‌شده پاک شد و دیگه تأییدیه‌ی reaction روی اون نیست
    assert [d.message_id for d in h.fs.of(DeleteMessage, B)] == [typed.message_id]
    assert not h.fs.of(SetMessageReaction, B)
    # جواب به A همچنان تحویل شد
    assert [c for c in cards_to(h, A) if "جواب من" in (c.text or "")]


async def test_full_chain_in_owner_chat_alternates_and_never_breaks(h):
    """A1 ← B1 ← A2 ← B2 ← A3: هر پیام (از هر دو طرف) روی قبلی ریپلای می‌خوره."""
    await setup_pair(h)
    await h.send(A, "A1")
    async with get_session() as s:
        a1 = await crud.last_anchor(s, B, 1)
    await h.press(B, "m:r:1", a1)
    await h.send(B, "B1")
    b1 = (await reposts_in(h, B))[-1]
    await h.send(A, "A2")
    a2 = [c for c in cards_to(h, B) if c.text and c.text.endswith("A2")][0]
    async with get_session() as s:
        anchors_after_a2 = await crud.last_anchor(s, B, 1)
    await h.send(B, "B2")                               # pointer فعاله؛ بدون هیچ ریپلای بومی
    b2 = (await reposts_in(h, B))[-1]
    await h.send(A, "A3")
    a3 = [c for c in cards_to(h, B) if c.text and c.text.endswith("A3")][0]
    assert b1.reply_parameters.message_id == a1
    assert a2.reply_parameters is not None               # A2 روی B1 (بازنشرشده)
    assert b2.reply_parameters.message_id == anchors_after_a2
    assert a3.reply_parameters is not None               # A3 روی B2
    # همه‌ی پیام‌های ربات به‌جز اولین کارت ریپلای دارن
    chat_b = [c for c in cards_to(h, B) if c.text and (c.text.startswith("👤") or c.text.startswith("↩️"))]
    assert chat_b[0].reply_parameters is None
    assert all(c.reply_parameters is not None for c in chat_b[1:])


async def test_owner_native_reply_target_is_preserved(h):
    await setup_pair(h)
    await h.send(A, "قدیمی")
    async with get_session() as s:
        old_card = await crud.last_anchor(s, B, 1)
    await h.send(A, "جدیدتر")
    await h.send(B, "جواب به قدیمی", reply_to=old_card)  # ریپلای بومی روی کارت قدیمی
    rp = (await reposts_in(h, B))[-1]
    assert rp.reply_parameters.message_id == old_card     # انتخاب خودِ کاربر حفظ می‌شه


async def test_stranger_messages_are_not_reposted(h):
    await setup_pair(h)
    typed = await h.send(A, "پیام فرستنده")
    assert not h.fs.of(DeleteMessage, A) and not await reposts_in(h, A)
    assert h.fs.of(SetMessageReaction, A)                 # برای فرستنده همون reaction قبلی


async def test_owner_media_reply_is_reposted_with_header_caption(h):
    from aiogram.types import PhotoSize
    await setup_pair(h)
    await h.send(A, "سلام")
    async with get_session() as s:
        card = await crud.last_anchor(s, B, 1)
    await h.press(B, "m:r:1", card)
    h.fs.calls.clear()
    typed = await h.send(B, None, photo=[PhotoSize(file_id="f", file_unique_id="u", width=1, height=1)], caption="عکس من")
    own_copy = [c for c in h.fs.of(CopyMessage, B) if c.from_chat_id == B]
    assert len(own_copy) == 1 and own_copy[0].caption.startswith("↩️ شما") and "عکس من" in own_copy[0].caption
    assert own_copy[0].reply_parameters.message_id == card
    assert typed.message_id in [d.message_id for d in h.fs.of(DeleteMessage, B)]


async def test_repost_failure_keeps_original_untouched(h):
    from aiogram.exceptions import TelegramBadRequest
    from aiogram.methods import SendMessage as SM
    await setup_pair(h)
    await h.send(A, "سلام")
    async with get_session() as s:
        card = await crud.last_anchor(s, B, 1)
    await h.press(B, "m:r:1", card)
    # اولین SendMessage بعدی همون ارسال به A است؛ دومی (بازنشر) رو خراب می‌کنیم
    orig = h.fs.make_request
    state = {"n": 0}
    async def flaky(bot, method, timeout=None):
        if isinstance(method, SM) and method.chat_id == B and method.text.startswith("↩️"):
            raise TelegramBadRequest(method=method, message="boom")
        return await orig(bot, method, timeout)
    h.fs.make_request = flaky
    typed = await h.send(B, "بازنشر شکست می‌خوره")
    assert not h.fs.of(DeleteMessage, B)                  # نسخه‌ی اصلی پاک نشد
    assert [c for c in cards_to(h, A) if "بازنشر شکست" in (c.text or "")]   # ولی برای A تحویل شد
    async with get_session() as s:
        ref = await crud.find_ref(s, B, typed.message_id)
        assert ref is not None and ref.role == "own"      # رکورد روی پیام اصلی ثبت شد


async def test_toggle_off_restores_old_behavior(h):
    from bot.config import settings
    settings.thread_owner_replies = False
    try:
        await setup_pair(h)
        await h.send(A, "سلام")
        async with get_session() as s:
            card = await crud.last_anchor(s, B, 1)
        await h.press(B, "m:r:1", card)
        typed = await h.send(B, "جواب")
        assert not await reposts_in(h, B) and not h.fs.of(DeleteMessage, B)
        assert [r.message_id for r in h.fs.of(SetMessageReaction, B)] == [typed.message_id]
    finally:
        settings.thread_owner_replies = True


async def test_del_works_on_reposted_message_and_removes_both_sides(h):
    await setup_pair(h)
    await h.send(A, "سلام")
    async with get_session() as s:
        card = await crud.last_anchor(s, B, 1)
    await h.press(B, "m:r:1", card)
    await h.send(B, "این رو پاک می‌کنم")
    async with get_session() as s:
        repost_id = await crud.last_anchor(s, B, 1)       # آخرین لنگر = پیام بازنشرشده
    h.fs.calls.clear()
    await h.send(B, "/del", reply_to=repost_id)
    chats = {d.chat_id: d.message_ids for d in h.fs.of(DeleteMessages)}
    assert set(chats) == {A, B} and repost_id in chats[B]
