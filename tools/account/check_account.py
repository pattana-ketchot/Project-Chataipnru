"""
ตรวจบัญชีใน PostgreSQL แบบ **อ่านอย่างเดียว** — ไม่แก้ข้อมูลใด ๆ

    python check_account.py <อีเมล>

ต้องรันในคอนเทนเนอร์ backend ของ production:
    docker exec -w /app/backend -e PYTHONPATH=/app/backend <container> python /tmp/check_account.py <อีเมล>

อ่านคอลัมน์จาก information_schema ก่อนแล้วค่อยถาม จึงใช้ได้ทั้งฐานที่ย้าย Phase 4
แล้วและฐานรุ่นเก่าที่ยังไม่มีคอลัมน์เพิ่ม — ไม่พิมพ์รหัสผ่านและไม่พิมพ์ hash
"""
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from sqlalchemy import text

from app.db.session import SessionLocal
from app.models.user import User

try:
    from app.core.security import SCHEME_CURRENT, SCHEME_LEGACY_BCRYPT
except ImportError:  # โค้ดรุ่นก่อนรองรับสองรูปแบบ
    SCHEME_CURRENT, SCHEME_LEGACY_BCRYPT = "bcrypt_sha256", "bcrypt"

try:
    from app.services.auth_service import (FAILURES_BEFORE_LOCK, FAILURES_BEFORE_LONG_LOCK,
                                           LOCK_MINUTES, LONG_LOCK_MINUTES, lock_state)
except ImportError:
    FAILURES_BEFORE_LOCK = FAILURES_BEFORE_LONG_LOCK = LOCK_MINUTES = LONG_LOCK_MINUTES = None
    lock_state = None

email = sys.argv[1] if len(sys.argv) > 1 else ""
if not email:
    raise SystemExit("ใช้: python check_account.py <อีเมล>")

local_part = email.split("@")[0]

# คอลัมน์ที่อยากอ่าน -> อ่านเฉพาะที่มีจริง ไม่งั้น SQL จะล้มทั้งคำสั่ง
WANT = ["id", "email", "full_name", "is_active", "is_admin", "role", "status",
        "password_scheme", "failed_login_count", "locked_until", "last_login_at",
        "email_verified_at", "supabase_user_id", "created_at", "updated_at"]

print("=" * 72)

with SessionLocal() as db:
    have = db.execute(text(
        "select column_name from information_schema.columns"
        " where table_schema='public' and table_name='users' order by ordinal_position"
    )).scalars().all()

    print("1. คอลัมน์ที่มีจริงในตาราง public.users")
    print(f"   {', '.join(have)}")
    missing = [c for c in WANT if c not in have]
    if missing:
        print(f"   (ไม่มีในฐานนี้ จึงไม่ตรวจ: {', '.join(missing)})")

    print()
    print("2. ชนิดคอลัมน์ email")
    row = db.execute(text(
        "select data_type, udt_name from information_schema.columns"
        " where table_schema='public' and table_name='users' and column_name='email'"
    )).first()
    print(f"   ฐานข้อมูล : {row[0] if row else '?'} / {row[1] if row else '?'}")
    print(f"   model ผูก : {User.__table__.c.email.type}")

    print()
    print("3. ค้นหาแบบเดียวกับโค้ดล็อกอินจริง")
    print("   auth.py ใช้: db.query(User).filter(User.email == payload.email).first()")
    found = db.query(User).filter(User.email == email).first()
    swapped = email.lower() if email != email.lower() else email.upper()
    found_swapped = db.query(User).filter(User.email == swapped).first()
    print(f"   ค้นด้วย {email!r} -> {'พบบัญชี' if found else 'ไม่พบบัญชี'}")
    print(f"   ค้นด้วย {swapped!r} -> {'พบบัญชี' if found_swapped else 'ไม่พบบัญชี'}")
    if bool(found) != bool(found_swapped):
        print("   => ตัวพิมพ์เล็กใหญ่มีผล ต้องพิมพ์อีเมลให้ตรงตามที่เก็บไว้")
    elif found:
        print("   => ไม่สนตัวพิมพ์ ตัวพิมพ์ไม่ใช่สาเหตุของ 401")

    print()
    print("4. บัญชีที่สะกดใกล้เคียง")
    total = db.execute(text("select count(*) from public.users")).scalar()
    near = db.execute(text(
        "select email::text from public.users where email::text ilike :pat order by email::text"
    ), {"pat": f"%{local_part}%"}).scalars().all()
    print(f"   บัญชีทั้งหมดในฐาน : {total}")
    for e in near:
        print(f"   พบ : {e!r}")
    if not near:
        print(f"   ไม่พบบัญชีใดที่มี {local_part!r} อยู่ในอีเมล")

    print()
    print("5. รายละเอียดบัญชี (ไม่แสดง hash)")
    cols = [c for c in WANT if c in have]
    select = ", ".join(f"{c}::text as {c}" if c == "email" else c for c in cols)
    rows = db.execute(text(
        f"select {select}, length(password_hash) as hash_len,"
        "        left(password_hash, 4) as hash_prefix"
        "   from public.users where lower(email::text) = lower(:e)"
    ), {"e": email}).mappings().all()

    if not rows:
        print("   ไม่พบบัญชีนี้ใน public.users")

    for u in rows:
        for c in cols:
            note = ""
            if c == "is_active":
                note = "   <- False จะได้ 401 แม้รหัสถูก"
            elif c == "status":
                note = "   (login ไม่ได้ตรวจค่านี้ แต่สิทธิ์หน้าผู้ดูแลตรวจ)"
            elif c == "password_scheme":
                note = f"   <- ต้องตรงกับวิธีที่สร้าง hash จริง ({SCHEME_CURRENT} / {SCHEME_LEGACY_BCRYPT})"
            elif c == "supabase_user_id" and u[c]:
                note = "   <- บัญชีนี้ย้ายมาจาก Supabase"
            print(f"   {c:<19}: {u[c]}{note}")

        print(f"   {'hash':<19}: ยาว {u['hash_len']} ตัว ขึ้นต้น {u['hash_prefix']!r}")
        print(f"   {'':<19}  รูปแบบ $2b$ ยาว 60 ใช้ได้กับทั้งสอง scheme")
        print(f"   {'':<19}  ความยาวและตัวขึ้นต้นจึงแยกไม่ได้ว่าเป็นแบบไหน ต้องดู password_scheme")

        if "failed_login_count" in u:
            n = u["failed_login_count"] or 0
            print()
            print(f"   ตัวนับรหัสผิด = {n}")
            if n > 0:
                print("   => นี่คือหลักฐานว่า **หาแถวเจอแล้ว แต่ verify_password ไม่ผ่าน**")
                print("      (record_login_failure ทำงานเฉพาะเมื่อพบ user และรหัสไม่ตรง)")
                print("      เหลือสองสาเหตุ: รหัสที่กรอกไม่ตรง หรือ password_scheme ไม่ตรงกับ hash จริง")
            else:
                print("   => ยังไม่มีการใส่รหัสผิดที่ถูกบันทึก")

        if lock_state and "locked_until" in u:
            st = lock_state(u["locked_until"])
            print()
            if st.locked:
                print(f"   บัญชีถูกล็อกอยู่ เหลืออีก {st.retry_after_seconds} วินาที")
                print("   ** ระหว่างถูกล็อกจะได้ 429 ไม่ใช่ 401 **")
            else:
                print("   ตอนนี้ไม่ถูกล็อก (ถ้าถูกล็อกจะได้ 429 ไม่ใช่ 401)")
            print(f"   เกณฑ์: ผิด {FAILURES_BEFORE_LOCK} ครั้ง ล็อก {LOCK_MINUTES} นาที · "
                  f"ผิด {FAILURES_BEFORE_LONG_LOCK} ครั้ง ล็อก {LONG_LOCK_MINUTES} นาที")

    print()
    print("6. เซสชันที่ยังใช้ได้ของบัญชีนี้")
    try:
        s = db.execute(text(
            "select count(*) from public.auth_sessions s"
            "  join public.users u on u.id = s.user_id"
            " where lower(u.email::text) = lower(:e)"
            "   and s.revoked_at is null and s.expires_at > now()"
        ), {"e": email}).scalar()
        print(f"   ยังไม่หมดอายุและไม่ถูกเพิกถอน : {s}")
        print("   นี่คือเหตุที่เบราว์เซอร์เดิมยังเข้า dashboard ได้ทั้งที่ล็อกอินใหม่ไม่ผ่าน")
    except Exception as exc:  # noqa: BLE001
        print(f"   อ่านตาราง auth_sessions ไม่ได้: {type(exc).__name__}")

print("=" * 72)
print("อ่านอย่างเดียว ไม่ได้แก้ข้อมูลใด")
