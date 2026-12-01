"""
ตั้งรหัสผ่านใหม่ให้บัญชีที่มีอยู่แล้วใน public.users — รันในคอนเทนเนอร์ backend

    python reset_password.py <อีเมล> [--revoke-sessions]

    docker exec -it -w /app/backend -e PYTHONPATH=/app/backend <container> \
        python /tmp/reset_password.py <อีเมล>

กฎที่สคริปต์นี้บังคับไว้
  - ไม่สร้างบัญชีใหม่ ถ้าไม่พบบัญชีจะหยุดทันที
  - ไม่แตะ role, status, is_active, is_admin
  - ใช้ hash_password และ SCHEME_CURRENT ของระบบเอง ไม่เขียนสูตร hash ใหม่
  - รหัสผ่านกรอกสองครั้งแบบซ่อน ไม่ขึ้นจอ ไม่รับผ่าน argv ไม่รับผ่าน env
  - ไม่พิมพ์รหัสผ่านหรือ hash ออกมาเลย ทั้งบนจอและใน log
  - ต้องพิมพ์ yes ยืนยันก่อนเขียนฐานข้อมูล

คอลัมน์ที่แก้
  password_hash      รหัสใหม่
  password_scheme    ตั้งเป็นรูปแบบปัจจุบัน เพราะ hash ใหม่สร้างด้วยวิธีนั้น
  failed_login_count ล้างเป็น 0   ) เป็นผลพวงของรหัสเดิมที่ใช้ไม่ได้แล้ว
  locked_until       ล้างเป็น NULL)

ตัวเลือก --revoke-sessions
  เพิกถอนใบ refresh ทั้งหมดใน auth_sessions ด้วย ค่าเริ่มต้นคือไม่เพิกถอน
  ถ้าเพิกถอน เบราว์เซอร์ที่ยังเปิด dashboard อยู่จะถูกบังคับออกจากระบบ
  (access token ที่ออกไปแล้วยังใช้ได้จนหมดอายุตามเวลาของมันเอง)
"""
import getpass
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from sqlalchemy import text

from app.core.security import SCHEME_CURRENT, hash_password
from app.db.session import SessionLocal

args = [a for a in sys.argv[1:] if not a.startswith("--")]
flags = {a for a in sys.argv[1:] if a.startswith("--")}
unknown = flags - {"--revoke-sessions"}
if unknown:
    raise SystemExit(f"ไม่รู้จักตัวเลือก {', '.join(sorted(unknown))}")
if not args:
    raise SystemExit("ใช้: python reset_password.py <อีเมล> [--revoke-sessions]")
email = args[0]
revoke = "--revoke-sessions" in flags

with SessionLocal() as db:
    rows = db.execute(text(
        "select id, email::text as email, full_name, is_active, is_admin, role, status,"
        "       password_scheme, failed_login_count, locked_until, last_login_at"
        "  from public.users where lower(email::text) = lower(:e)"
    ), {"e": email}).mappings().all()

    if not rows:
        raise SystemExit(
            f"ไม่พบบัญชี {email} ใน public.users — สคริปต์นี้ไม่สร้างบัญชีใหม่ หยุด"
        )
    if len(rows) > 1:
        raise SystemExit(f"พบ {len(rows)} แถวที่ตรงแบบไม่สนตัวพิมพ์ — หยุด ต้องเลือกให้ชัดก่อน")

    u = rows[0]
    live = db.execute(text(
        "select count(*) from public.auth_sessions"
        " where user_id = :i and revoked_at is null and expires_at > now()"
    ), {"i": u["id"]}).scalar()

    print("บัญชีที่จะตั้งรหัสใหม่")
    print(f"  id                 : {u['id']}")
    print(f"  email              : {u['email']}")
    print(f"  full_name          : {u['full_name']}")
    print(f"  role               : {u['role']}        (ไม่เปลี่ยน)")
    print(f"  status             : {u['status']}        (ไม่เปลี่ยน)")
    print(f"  is_active          : {u['is_active']}        (ไม่เปลี่ยน)")
    print(f"  is_admin           : {u['is_admin']}        (ไม่เปลี่ยน)")
    print(f"  last_login_at      : {u['last_login_at']}")
    print()
    print("  สิ่งที่จะเปลี่ยน")
    print(f"    password_hash      : ตั้งใหม่")
    print(f"    password_scheme    : {u['password_scheme']} -> {SCHEME_CURRENT}")
    print(f"    failed_login_count : {u['failed_login_count']} -> 0")
    print(f"    locked_until       : {u['locked_until']} -> None")
    print(f"    เซสชันที่ยังใช้ได้  : {live} ใบ -> {'เพิกถอนทั้งหมด' if revoke else 'คงไว้'}")
    print()

    if not u["is_active"]:
        print("** เตือน: is_active เป็น False — ตั้งรหัสใหม่แล้วจะยังได้ 401 **")
        print("   สคริปต์นี้ไม่แก้ค่านี้ตามที่ตกลงไว้ ต้องตัดสินใจแยกต่างหาก")
        print()

    print("ตั้งรหัสผ่านใหม่ (ไม่ขึ้นจอ · อย่างน้อย 8 ตัวอักษร)")
    p1 = getpass.getpass("  รหัสใหม่: ")
    p2 = getpass.getpass("  พิมพ์อีกครั้ง: ")
    if p1 != p2:
        del p1, p2
        raise SystemExit("รหัสสองครั้งไม่ตรงกัน — ไม่ได้แก้อะไร")
    if len(p1) < 8:
        del p1, p2
        raise SystemExit("รหัสสั้นกว่า 8 ตัวอักษร — ไม่ได้แก้อะไร")
    del p2

    print()
    if input("ยืนยันการเขียนฐานข้อมูล พิมพ์ yes เพื่อดำเนินการ: ").strip().lower() != "yes":
        del p1
        raise SystemExit("ยกเลิกตามคำสั่งผู้ใช้ — ไม่ได้แก้อะไร")

    new_hash = hash_password(p1)
    del p1

    affected = db.execute(text(
        "update public.users"
        "   set password_hash = :h, password_scheme = :s,"
        "       failed_login_count = 0, locked_until = null"
        " where id = :i"
    ), {"h": new_hash, "s": SCHEME_CURRENT, "i": u["id"]}).rowcount
    del new_hash

    revoked = 0
    if revoke:
        revoked = db.execute(text(
            "update public.auth_sessions set revoked_at = now()"
            " where user_id = :i and revoked_at is null"
        ), {"i": u["id"]}).rowcount

    db.commit()

    after = db.execute(text(
        "select email::text as email, role, status, is_active, is_admin, password_scheme,"
        "       failed_login_count, locked_until, updated_at,"
        "       length(password_hash) as hash_len, left(password_hash, 4) as hash_prefix"
        "  from public.users where id = :i"
    ), {"i": u["id"]}).mappings().first()

print()
print(f"แก้ไป {affected} แถว — ค่าหลังแก้")
print(f"  email              : {after['email']}")
print(f"  role               : {after['role']}")
print(f"  status             : {after['status']}")
print(f"  is_active          : {after['is_active']}")
print(f"  is_admin           : {after['is_admin']}")
print(f"  password_scheme    : {after['password_scheme']}")
print(f"  failed_login_count : {after['failed_login_count']}")
print(f"  locked_until       : {after['locked_until']}")
print(f"  updated_at         : {after['updated_at']}")
print(f"  hash               : ยาว {after['hash_len']} ตัว ขึ้นต้น {after['hash_prefix']!r}")
if revoke:
    print(f"  เซสชันที่เพิกถอน    : {revoked}")
print()
print("ไม่มีรหัสผ่านหรือ hash ปรากฏในผลลัพธ์นี้")
