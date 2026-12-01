"""ساخت کارت‌ها. همه‌ی متن‌ها با entities ساخته می‌شن، پس هیچ کاراکتری (< > & ﷼ ٪ × …) خراب نمی‌شه."""
from aiogram.utils.formatting import Bold, Code, Text

ISO_OPEN = "\u2068"   # First Strong Isolate: اسم لاتین/فارسی چینش خط رو به‌هم نریزه
ISO_CLOSE = "\u2069"
MSG_LIMIT = 4096
CAPTION_LIMIT = 1024
SAFE_MSG = 3900


def u16len(s: str) -> int:
    """طول به‌صورت UTF-16 (همون چیزی که تلگرام می‌شماره)."""
    return len(s.encode("utf-16-le")) // 2


def header_anon(code: str) -> Text:
    return Text(Bold("👤 ناشناس"), " · ", Code(code))


def header_named(name: str) -> Text:
    safe = (name or "؟").strip() or "؟"
    return Text("👤 ", Bold(f"{ISO_OPEN}{safe}{ISO_CLOSE}"))


def header_you() -> Text:
    return Text(Bold("↩️ شما"))


def header_len(header: Text) -> int:
    return u16len(header.render()[0])


def with_body(header: Text | None, body: str | None) -> Text:
    parts: list = []
    if header is not None:
        parts.append(header)
    if body:
        if header is not None:
            parts.append("\n\n")
        parts.append(body)
    return Text(*parts)


def split_text(body: str, limit: int) -> list[str]:
    """متن بلند رو به تکه‌هایی با طول UTF-16 کمتر از limit می‌شکنه (ترجیحاً سر خط/فاصله)."""
    if limit < 10:
        limit = 10
    if u16len(body) <= limit:
        return [body]
    chunks: list[str] = []
    cur: list[str] = []
    cur_len = 0
    for ch in body:
        w = u16len(ch)
        if cur_len + w > limit:
            piece = "".join(cur)
            cut = max(piece.rfind("\n"), piece.rfind(" "))
            if cut > len(piece) * 0.6:
                chunks.append(piece[:cut].rstrip())
                cur = list(piece[cut:].lstrip()) + [ch]
            else:
                chunks.append(piece)
                cur = [ch]
            cur_len = u16len("".join(cur))
        else:
            cur.append(ch)
            cur_len += w
    if cur:
        chunks.append("".join(cur))
    return [c for c in chunks if c]


def caption_fits(header: Text, caption: str | None) -> bool:
    total = header_len(header) + (2 + u16len(caption) if caption else 0)
    return total <= CAPTION_LIMIT
