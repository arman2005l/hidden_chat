import time


class Cooldown:
    """محدودیت فاصله‌ی زمانی برای هر کلید. کلیدهای قدیمی با cleanup پاک می‌شن."""

    def __init__(self) -> None:
        self._last: dict[object, float] = {}

    def remaining(self, key: object, seconds: float, now: float | None = None) -> float:
        if seconds <= 0:
            return 0.0
        now = time.monotonic() if now is None else now
        last = self._last.get(key)
        if last is None:
            return 0.0
        return max(0.0, seconds - (now - last))

    def hit(self, key: object, now: float | None = None) -> None:
        self._last[key] = time.monotonic() if now is None else now

    def cleanup(self, max_age: float = 3600, now: float | None = None) -> int:
        now = time.monotonic() if now is None else now
        old = [k for k, t in self._last.items() if now - t > max_age]
        for k in old:
            del self._last[k]
        return len(old)

    def __len__(self) -> int:
        return len(self._last)


# نمونه‌های سراسری
message_cooldown = Cooldown()   # فاصله‌ی بین پیام‌ها
warn_cooldown = Cooldown()      # خودِ هشدار هم محدود می‌شه
callback_cooldown = Cooldown()  # ضد اسپم دکمه‌ها
unlock_cooldown = Cooldown()    # ضد اسپم /unlock
