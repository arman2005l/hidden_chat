import sqlite3

from bot import anon_code, render, security
from bot.ratelimit import Cooldown


def test_anon_code_shape_and_no_hash_char():
    seen = set()
    for _ in range(500):
        c = anon_code.generate_code()
        assert len(c) == 6 and set(c) <= set(anon_code.ALPHABET) and "#" not in c
        seen.add(c)
    assert len(seen) > 450  # تصادفی، نه ثابت


def test_cooldown_and_cleanup():
    c = Cooldown()
    c.hit("u", now=100.0)
    assert c.remaining("u", 10, now=103.0) == 7.0
    assert c.remaining("u", 10, now=111.0) == 0.0
    assert c.remaining("u", 0, now=101.0) == 0.0  # خاموش
    assert c.cleanup(max_age=5, now=200.0) == 1 and len(c) == 0


def test_render_special_chars_untouched():
    nasty = '< > & ﷼ ٪ × " \' \\ / * _ [ ] ( ) ` <b>x</b> &amp;'
    k = render.with_body(render.header_anon("A7F3K2"), nasty).as_kwargs()
    assert nasty in k["text"] and k["parse_mode"] is None


def test_render_header_has_no_hashtag_and_isolates_name():
    t = render.header_named("Ali").render()[0]
    assert "#" not in render.header_anon("ABC234").render()[0]
    assert "\u2068Ali\u2069" in t


def test_split_long_text_respects_limits():
    body = ("کلمه " * 3000) + "😀" * 3000
    parts = render.split_text(body, 3000)
    assert all(render.u16len(p) <= 3000 for p in parts) and len(parts) >= 3
    assert "".join(p.replace(" ", "") for p in parts) == body.replace(" ", "")


def test_caption_limit():
    h = render.header_anon("A7F3K2")
    assert render.caption_fits(h, "x" * 900) and not render.caption_fits(h, "x" * 1020)


def test_parse_cb_rejects_garbage():
    p = security.parse_cb
    assert p("m:r:5", "m:r") == (5,)
    for bad in (None, "", "m:r", "m:r:a", "m:r:1:2", "m:x:1", "m:r:-3", "m:r:" + "9" * 40, "m:r:1\n"):
        assert p(bad, "m:r") is None


def test_keys_equal_constant_time_api():
    assert security.keys_equal("abc", "abc") and not security.keys_equal("abc", "abd")
    assert not security.keys_equal("آبی", "آبه")


def test_migration_from_v1(tmp_path):
    import migrate_from_v1 as mig
    src, dst = tmp_path / "old.db", tmp_path / "new.db"
    con = sqlite3.connect(src)
    con.executescript("""
      CREATE TABLE users (id BIGINT PRIMARY KEY, first_name TEXT, username TEXT, link_code TEXT,
                          link_active BOOLEAN, is_special BOOLEAN, created_at TEXT, extra_patch_col TEXT);
      CREATE TABLE conversations (id INTEGER PRIMARY KEY, owner_id BIGINT, stranger_id BIGINT, created_at TEXT, anonymous_code TEXT);
      CREATE TABLE blocks (id INTEGER PRIMARY KEY, blocker_id BIGINT, blocked_id BIGINT, created_at TEXT);
      CREATE TABLE messages (id INTEGER PRIMARY KEY, conversation_id INT, sender_id BIGINT, content TEXT);
      INSERT INTO users VALUES (1,'Ali','ali','c1',1,0,'2026-01-01 00:00:00','x'),(2,'Beh','beh','c2',0,1,'2026-01-02 00:00:00','y'),(3,'Dup',NULL,'c1',1,0,NULL,NULL);
      INSERT INTO conversations VALUES (1,2,1,'2026-01-03 00:00:00','OLDCODE'),(2,2,1,'2026-01-03 00:00:00',NULL),(3,2,99,NULL,NULL);
      INSERT INTO blocks VALUES (1,2,1,NULL),(2,2,1,NULL),(3,7,1,NULL);
      INSERT INTO messages VALUES (1,1,1,'secret text');
    """)
    con.commit(); con.close()
    r = mig.migrate(src, dst)
    assert (r["users"], r["conversations"], r["blocks"]) == (3, 1, 1) and r["skipped"] == 4
    new = sqlite3.connect(dst)
    codes = [row[0] for row in new.execute("SELECT link_code FROM users")]
    assert len(set(codes)) == 3                                   # لینک تکراری اصلاح شد
    assert new.execute("SELECT is_special, link_active FROM users WHERE id=2").fetchone() == (1, 0)
    ac = new.execute("SELECT anon_code FROM conversations").fetchone()[0]
    assert len(ac) == 6 and ac != "OLDCODE"                       # کد قدیمی نمی‌ره
    assert new.execute("SELECT last_anon_code FROM blocks").fetchone()[0] == ac
    assert not new.execute("SELECT 1 FROM messages").fetchall()   # متن پیام‌ها منتقل نمی‌شه
    assert list(tmp_path.glob("old.db.bak_*"))                    # بکاپ ساخته شد
    assert sqlite3.connect(src).execute("SELECT COUNT(*) FROM users").fetchone()[0] == 3  # مبدأ دست‌نخورده
