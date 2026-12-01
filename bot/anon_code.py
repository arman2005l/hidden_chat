import secrets

# الفبای بدون ابهام (بدون 0/O و 1/I/L)
ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


def generate_code(length: int = 6) -> str:
    """کد تصادفی؛ عمداً از روی آیدی تلگرام ساخته نمی‌شه."""
    return "".join(secrets.choice(ALPHABET) for _ in range(length))
