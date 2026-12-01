#!/usr/bin/env python3
"""
مهاجرت دیتابیس نسخه‌ی ۱ (SQLite) به ساختار جدید.

استفاده:
    python3 migrate_from_v1.py --src data/bat.db --dst data/bat_v2.db

- از فایل مبدأ قبل از هر کاری بکاپ (.bak_<زمان>) می‌گیره و روی مبدأ هیچ چیزی نمی‌نویسه.
- ساختار واقعی جدول‌ها با PRAGMA table_info خونده می‌شه؛ ستون/جدول ناشناخته (مثل patchهای قبلی) باعث کرش نمی‌شه.
- منتقل می‌شه: کاربران (لینک، فعال‌بودن لینک، دسترسی ویژه)، بلاک‌ها، گفتگوها.
- منتقل نمی‌شه: متن پیام‌ها و رکوردهای قدیمی ردیابی پیام (دیگه کارتی برای پاک‌سازی نیست).
- برای هر گفتگو یه کد ناشناس جدید و تصادفی ساخته می‌شه.
"""
import argparse
import datetime
import shutil
import sqlite3
import sys
from pathlib import Path

from sqlalchemy import create_engine

from bot.anon_code import generate_code
from bot.db.models import SCHEMA_VERSION, Base


def now_str() -> str:
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None).isoformat(sep=" ")


def table_cols(con: sqlite3.Connection, table: str) -> list[str]:
    return [r[1] for r in con.execute(f"PRAGMA table_info({table})")]


def has_table(con: sqlite3.Connection, table: str) -> bool:
    return con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone() is not None


def migrate(src: Path, dst: Path, force: bool = False) -> dict:
    if not src.exists():
        raise SystemExit(f"فایل مبدأ پیدا نشد: {src}")
    if dst.exists():
        if not force:
            raise SystemExit(f"فایل مقصد از قبل وجود داره: {dst} (برای بازنویسی --force بده)")
        dst.unlink()
    for suffix in ("-wal", "-shm"):
        p = Path(str(dst) + suffix)
        if p.exists():
            p.unlink()

    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    backup = src.with_name(f"{src.name}.bak_{stamp}")
    shutil.copy2(src, backup)

    dst.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{dst}")
    Base.metadata.create_all(engine)
    engine.dispose()

    s = sqlite3.connect(f"file:{src}?mode=ro", uri=True)
    s.row_factory = sqlite3.Row
    d = sqlite3.connect(dst)
    d.execute("PRAGMA foreign_keys=OFF")
    report = {"users": 0, "blocks": 0, "conversations": 0, "skipped": 0, "backup": str(backup)}
    t = now_str()

    d.execute("INSERT INTO schema_version (id, version) VALUES (1, ?)", (SCHEMA_VERSION,))

    # ── کاربران ──
    user_ids: set[int] = set()
    used_codes: set[str] = set()
    if has_table(s, "users"):
        cols = set(table_cols(s, "users"))
        for r in s.execute("SELECT * FROM users"):
            uid = r["id"]
            code = (r["link_code"] if "link_code" in cols else None) or ""
            if not code or code in used_codes:
                code = generate_code(10).lower()
            used_codes.add(code)
            d.execute(
                "INSERT INTO users (id, first_name, username, link_code, link_active, is_special, "
                "unlock_fail_count, bot_blocked, created_at, last_seen) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (
                    uid,
                    (r["first_name"] if "first_name" in cols else "") or "",
                    r["username"] if "username" in cols else None,
                    code,
                    int(r["link_active"]) if "link_active" in cols and r["link_active"] is not None else 1,
                    int(r["is_special"]) if "is_special" in cols and r["is_special"] is not None else 0,
                    0, 0,
                    (r["created_at"] if "created_at" in cols and r["created_at"] else t),
                    t,
                ),
            )
            user_ids.add(uid)
            report["users"] += 1

    # ── گفتگوها (با کد ناشناس جدید) ──
    pair_code: dict[tuple[int, int], str] = {}
    codes_by_owner: dict[int, set[str]] = {}
    if has_table(s, "conversations"):
        cols = set(table_cols(s, "conversations"))
        seen_pairs: set[tuple[int, int]] = set()
        for r in s.execute("SELECT * FROM conversations ORDER BY id"):
            o, st = r["owner_id"], r["stranger_id"]
            if o not in user_ids or st not in user_ids or (o, st) in seen_pairs or o == st:
                report["skipped"] += 1
                continue
            seen_pairs.add((o, st))
            used = codes_by_owner.setdefault(o, set())
            code = generate_code(6)
            while code in used:
                code = generate_code(6)
            used.add(code)
            created = (r["created_at"] if "created_at" in cols and r["created_at"] else t)
            d.execute(
                "INSERT INTO conversations (id, owner_id, stranger_id, anon_code, created_at, last_activity_at) "
                "VALUES (?,?,?,?,?,?)",
                (r["id"], o, st, code, created, created),
            )
            pair_code[(o, st)] = code
            report["conversations"] += 1

    # ── بلاک‌ها ──
    if has_table(s, "blocks"):
        cols = set(table_cols(s, "blocks"))
        seen: set[tuple[int, int]] = set()
        for r in s.execute("SELECT * FROM blocks"):
            a, b = r["blocker_id"], r["blocked_id"]
            if a not in user_ids or b not in user_ids or (a, b) in seen:
                report["skipped"] += 1
                continue
            seen.add((a, b))
            code = pair_code.get((a, b)) or pair_code.get((b, a)) or ""
            d.execute(
                "INSERT INTO blocks (blocker_id, blocked_id, last_anon_code, created_at) VALUES (?,?,?,?)",
                (a, b, code, (r["created_at"] if "created_at" in cols and r["created_at"] else t)),
            )
            report["blocks"] += 1

    d.commit()
    d.close()
    s.close()
    return report


def main() -> None:
    ap = argparse.ArgumentParser(description="مهاجرت دیتابیس خفاش نسخه‌ی ۱ به ۲")
    ap.add_argument("--src", required=True, type=Path)
    ap.add_argument("--dst", required=True, type=Path)
    ap.add_argument("--force", action="store_true", help="اگه مقصد وجود داره بازنویسی بشه")
    a = ap.parse_args()
    r = migrate(a.src, a.dst, a.force)
    print("مهاجرت تموم شد ✅")
    print(f"  کاربران:   {r['users']}")
    print(f"  گفتگوها:   {r['conversations']}")
    print(f"  بلاک‌ها:    {r['blocks']}")
    print(f"  ردشده‌ها:   {r['skipped']}")
    print(f"  بکاپ مبدأ: {r['backup']}")


if __name__ == "__main__":
    sys.exit(main())
