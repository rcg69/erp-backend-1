"""Seed a database with a coherent, idempotent client demo dataset.

The server calls this idempotent seeder after connecting to the database on
every application startup. To run it manually against a dedicated demo database:
    python seed_demo_data.py --confirm-demo-db

This script only inserts missing demo records. Existing records are reused
without being overwritten, and unrelated school records are left untouched.
"""

import argparse
import random
import re
import struct
import zlib
from datetime import date, time, timedelta
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection

from database import DATABASE_URL, engine, ensure_database_schema
from services.bootstrap_service import ensure_bootstrap_admin
from services.password_service import hash_password


LEGACY_SEED_MARKER = "DEMO_DATA_SEED_V1"
SEED_MARKER = "DEMO_DATA_SEED_V2"
LOCK_ID = 741852964
DEMO_PASSWORD = "DemoAccess123!"
DEMO_ACADEMIC_YEAR = "2026-2027"

TABLE_LOOKUPS = {
    "sections": (("section",),),
    "staff": (("number",),),
    "subjects": (("code",), ("name",)),
    "grades": (("academic_year", "grade", "section_id"),),
    "students": (("roll_number", "grade", "section"),),
    "users": (("email",), ("username",)),
    "profile_images": (("user_id",),),
    "timetables": (("grade_id", "section_id", "day_of_week", "period_number"),),
    "class_sessions": (("timetable_id", "session_date"),),
    "exams": (("name", "academic_year", "grade_id", "section_id"),),
    "exam_subjects": (("exam_id", "subject_id"),),
    "student_marks": (("exam_subject_id", "student_id"),),
}
NORMALIZED_LOOKUPS = {
    "students": (
        "LOWER(TRIM(roll_number)) = LOWER(TRIM(:roll_number)) AND "
        "LOWER(TRIM(grade)) = LOWER(TRIM(:grade)) AND "
        "LOWER(TRIM(section)) = LOWER(TRIM(:section))",
    ),
    "users": (
        "LOWER(TRIM(email)) = LOWER(TRIM(:email))",
        "LOWER(TRIM(username)) = LOWER(TRIM(:username))",
    ),
}

STAFF = [
    ("Ananya Rao", "DEMO-ST-01", "staff01@example.com", "demo_staff01", (49, 96, 160)),
    ("Rohan Mehta", "DEMO-ST-02", "staff02@example.com", "demo_staff02", (37, 140, 125)),
    ("Meera Nair", "DEMO-ST-03", "staff03@example.com", "demo_staff03", (150, 90, 170)),
    ("Kabir Shah", "DEMO-ST-04", "staff04@example.com", "demo_staff04", (220, 135, 65)),
    ("Nisha Iyer", "DEMO-ST-05", "staff05@example.com", "demo_staff05", (92, 130, 190)),
    ("Vikram Rao", "DEMO-ST-06", "staff06@example.com", "demo_staff06", (180, 105, 95)),
    ("Pooja Menon", "DEMO-ST-07", "staff07@example.com", "demo_staff07", (65, 155, 135)),
    ("Arjun Nair", "DEMO-ST-08", "staff08@example.com", "demo_staff08", (135, 115, 185)),
    ("Kavya Shah", "DEMO-ST-09", "staff09@example.com", "demo_staff09", (205, 145, 75)),
    ("Rahul Das", "DEMO-ST-10", "staff10@example.com", "demo_staff10", (75, 145, 175)),
    ("Sneha Reddy", "DEMO-ST-11", "staff11@example.com", "demo_staff11", (190, 115, 145)),
    ("Aditya Bose", "DEMO-ST-12", "staff12@example.com", "demo_staff12", (100, 160, 100)),
    ("Ira Thomas", "DEMO-ST-13", "staff13@example.com", "demo_staff13", (160, 125, 85)),
    ("Karan Joshi", "DEMO-ST-14", "staff14@example.com", "demo_staff14", (85, 125, 180)),
    ("Maya Kapoor", "DEMO-ST-15", "staff15@example.com", "demo_staff15", (175, 105, 160)),
    ("Sahil Verma", "DEMO-ST-16", "staff16@example.com", "demo_staff16", (110, 150, 190)),
    ("Tara Patel", "DEMO-ST-17", "staff17@example.com", "demo_staff17", (195, 135, 105)),
    ("Neel Kulkarni", "DEMO-ST-18", "staff18@example.com", "demo_staff18", (90, 165, 145)),
    ("Zara Ali", "DEMO-ST-19", "staff19@example.com", "demo_staff19", (155, 115, 195)),
    ("Dev Malhotra", "DEMO-ST-20", "staff20@example.com", "demo_staff20", (210, 125, 90)),
]

SUBJECTS = [
    ("DEMO-MATH", "Mathematics", "Numbers, patterns and problem solving"),
    ("DEMO-ENG", "English", "Reading, writing and communication"),
    ("DEMO-SCI", "Science", "Life, materials and the physical world"),
    ("DEMO-SOC", "Social Studies", "History, geography and civics"),
]

STUDENT_NAMES = [
    ("Aarav Sharma", "Ishita Sharma"),
    ("Aditi Kapoor", "Sanjay Kapoor"),
    ("Arjun Verma", "Neha Verma"),
    ("Diya Patel", "Kiran Patel"),
    ("Kabir Reddy", "Suma Reddy"),
    ("Mira Iyer", "Anil Iyer"),
    ("Reyansh Das", "Pooja Das"),
    ("Sara Khan", "Imran Khan"),
    ("Vihaan Joshi", "Ritu Joshi"),
    ("Anaya Menon", "Suresh Menon"),
    ("Dev Malhotra", "Nisha Malhotra"),
    ("Tara Bose", "Amit Bose"),
    ("Neil Thomas", "Grace Thomas"),
    ("Zoya Ali", "Farah Ali"),
    ("Ishaan Kulkarni", "Manoj Kulkarni"),
    ("Myra Chawla", "Rakesh Chawla"),
]

PERIODS = [
    (time(8, 30), time(9, 15)),
    (time(9, 15), time(10, 0)),
    (time(10, 15), time(11, 0)),
    (time(11, 0), time(11, 45)),
]


def _png_chunk(kind: bytes, data: bytes) -> bytes:
    payload = kind + data
    return struct.pack(">I", len(data)) + payload + struct.pack(">I", zlib.crc32(payload) & 0xFFFFFFFF)


def _avatar_png(color: tuple[int, int, int]) -> bytes:
    """Create a small valid PNG avatar without adding an image dependency."""
    width = height = 64
    scanline = b"\x00" + bytes(color) * width
    pixels = scanline * height
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", header)
        + _png_chunk(b"IDAT", zlib.compress(pixels))
        + _png_chunk(b"IEND", b"")
    )


def _recent_school_days(end_date: date, count: int) -> list[date]:
    days: list[date] = []
    current = end_date
    while len(days) < count:
        if current.isoweekday() <= 5:
            days.append(current)
        current -= timedelta(days=1)
    return list(reversed(days))


def _upcoming_school_days(start_date: date, count: int) -> list[date]:
    days: list[date] = []
    current = start_date + timedelta(days=1)
    while len(days) < count:
        if current.isoweekday() <= 5:
            days.append(current)
        current += timedelta(days=1)
    return days


def _find_existing_id(
    conn: Connection,
    table: str,
    params: dict[str, Any],
) -> int | None:
    normalized = NORMALIZED_LOOKUPS.get(table, ())
    if table == "students" and {"roll_number", "grade", "section"}.issubset(params):
        candidates = (normalized[0],)
    elif table == "users":
        candidates = tuple(
            predicate
            for predicate, key in zip(normalized, ("email", "username"))
            if key in params
        )
    else:
        candidates = tuple(
            " AND ".join(f"{key} = :{key}" for key in keys)
            for keys in TABLE_LOOKUPS.get(table, ())
            if all(key in params for key in keys)
        )

    for predicate in candidates:
        found = conn.execute(
            text(f"SELECT id FROM {table} WHERE {predicate} LIMIT 1"), params
        ).scalar()
        if found is not None:
            return int(found)
    return None


def _insert_id(conn: Connection, statement: str, params: dict[str, Any]) -> int:
    """Return the natural-key match or insert the missing row once."""
    table_match = re.search(r"INSERT\s+INTO\s+([a-z_]+)", statement, re.IGNORECASE)
    if not table_match:
        raise ValueError("Expected an INSERT statement with a table name")
    table = table_match.group(1).lower()
    existing_id = _find_existing_id(conn, table, params)
    if existing_id is not None:
        return existing_id

    safe_statement = re.sub(
        r"RETURNING\s+id\s*$",
        "ON CONFLICT DO NOTHING RETURNING id",
        statement.strip(),
        flags=re.IGNORECASE,
    )
    inserted_id = conn.execute(text(safe_statement), params).scalar()
    if inserted_id is not None:
        return int(inserted_id)

    # A concurrent writer may have inserted the same natural key meanwhile.
    existing_id = _find_existing_id(conn, table, params)
    if existing_id is None:
        raise RuntimeError(f"Could not insert or locate the demo row in {table}.")
    return existing_id


def _insert_once(conn: Connection, statement: str, params: dict[str, Any]) -> bool:
    """Run an INSERT with database uniqueness as the skip-if-present guard."""
    safe_statement = statement.rstrip().rstrip(";") + " ON CONFLICT DO NOTHING"
    result = conn.execute(text(safe_statement), params)
    return result.rowcount == 1


def _ensure_demo_log(conn: Connection, user_id: int, action: str) -> bool:
    exists = conn.execute(
        text("SELECT 1 FROM access_logs WHERE user_id = :user_id AND action = :action LIMIT 1"),
        {"user_id": user_id, "action": action},
    ).first()
    if exists:
        return False
    conn.execute(
        text("INSERT INTO access_logs (user_id, action) VALUES (:user_id, :action)"),
        {"user_id": user_id, "action": action},
    )
    return True


def _ensure_user_matches(
    conn: Connection,
    *,
    user_id: int,
    role_id: int,
    person_id: int,
) -> None:
    row = conn.execute(
        text("SELECT role_id, person_id FROM users WHERE id = :user_id"),
        {"user_id": user_id},
    ).mappings().first()
    if not row or row["role_id"] != role_id or row["person_id"] != person_id:
        raise RuntimeError(
            "A demo login email or username is already attached to a different account. "
            "Resolve that account conflict before seeding."
        )


def _upsert_user_details(
    conn: Connection,
    *,
    user_id: int,
    name: str,
    email: str,
    phone: str,
    image_id: int,
    gender: str,
    date_of_birth: date,
    parent_name: str | None = None,
    parent_phone: str | None = None,
) -> None:
    conn.execute(
        text(
            """
            INSERT INTO user_details (
                user_id, image_id, full_name, gender, date_of_birth,
                nationality, mother_tongue, mobile_number, email_address,
                father_name, father_mobile_number, present_village_town_city,
                present_district, present_state, present_pin_code,
                present_country, same_as_present_address,
                permanent_village_town_city, permanent_district,
                permanent_state, permanent_pin_code, permanent_country
            ) VALUES (
                :user_id, :image_id, :full_name, :gender, :date_of_birth,
                'Indian', 'English', :mobile_number, :email_address,
                :father_name, :father_mobile_number, 'Hyderabad',
                'Hyderabad', 'Telangana', '500001', 'India', TRUE,
                'Hyderabad', 'Hyderabad', 'Telangana', '500001', 'India'
            )
            ON CONFLICT (user_id) DO UPDATE SET
                image_id = COALESCE(user_details.image_id, EXCLUDED.image_id),
                full_name = COALESCE(user_details.full_name, EXCLUDED.full_name),
                gender = COALESCE(user_details.gender, EXCLUDED.gender),
                date_of_birth = COALESCE(user_details.date_of_birth, EXCLUDED.date_of_birth),
                nationality = COALESCE(user_details.nationality, EXCLUDED.nationality),
                mother_tongue = COALESCE(user_details.mother_tongue, EXCLUDED.mother_tongue),
                mobile_number = COALESCE(user_details.mobile_number, EXCLUDED.mobile_number),
                email_address = COALESCE(user_details.email_address, EXCLUDED.email_address),
                father_name = COALESCE(user_details.father_name, EXCLUDED.father_name),
                father_mobile_number = COALESCE(user_details.father_mobile_number, EXCLUDED.father_mobile_number),
                present_village_town_city = COALESCE(user_details.present_village_town_city, EXCLUDED.present_village_town_city),
                present_district = COALESCE(user_details.present_district, EXCLUDED.present_district),
                present_state = COALESCE(user_details.present_state, EXCLUDED.present_state),
                present_pin_code = COALESCE(user_details.present_pin_code, EXCLUDED.present_pin_code),
                present_country = COALESCE(user_details.present_country, EXCLUDED.present_country),
                permanent_village_town_city = COALESCE(user_details.permanent_village_town_city, EXCLUDED.permanent_village_town_city),
                permanent_district = COALESCE(user_details.permanent_district, EXCLUDED.permanent_district),
                permanent_state = COALESCE(user_details.permanent_state, EXCLUDED.permanent_state),
                permanent_pin_code = COALESCE(user_details.permanent_pin_code, EXCLUDED.permanent_pin_code),
                permanent_country = COALESCE(user_details.permanent_country, EXCLUDED.permanent_country)
            """
        ),
        {
            "user_id": user_id,
            "image_id": image_id,
            "full_name": name,
            "gender": gender,
            "date_of_birth": date_of_birth,
            "mobile_number": phone,
            "email_address": email,
            "father_name": parent_name,
            "father_mobile_number": parent_phone,
        },
    )


def seed_demo_data(*, prepare_database: bool = True) -> dict[str, int]:
    if prepare_database:
        ensure_database_schema()
        ensure_bootstrap_admin_from_database()
    counts: dict[str, int] = {}
    today = date.today()
    academic_year = DEMO_ACADEMIC_YEAR
    demo_password_hash = hash_password(DEMO_PASSWORD)

    with engine.begin() as conn:
        conn.execute(text("SELECT pg_advisory_xact_lock(:lock_id)"), {"lock_id": LOCK_ID})
        legacy_marker = conn.execute(
            text("SELECT created_at FROM access_logs WHERE action = :marker LIMIT 1"),
            {"marker": LEGACY_SEED_MARKER},
        ).mappings().first()
        current_marker = conn.execute(
            text("SELECT created_at FROM access_logs WHERE action = :marker LIMIT 1"),
            {"marker": SEED_MARKER},
        ).mappings().first()
        legacy_seed = legacy_marker is not None
        reference_marker = legacy_marker if legacy_seed else current_marker
        reference_marker = reference_marker or current_marker or legacy_marker
        reference_date = reference_marker["created_at"].date() if reference_marker else today
        school_days = _recent_school_days(reference_date, 10)
        upcoming_school_days = _upcoming_school_days(reference_date, 5)
        session_dates = school_days + upcoming_school_days
        section_names = ("A", "B") if legacy_seed else ("DEMO-A", "DEMO-B")
        grade_names = (
            ("8", "9", "1", "2", "3", "4", "5", "6", "7", "10")
            if legacy_seed
            else (
                "8-Demo", "9-Demo", "1-Demo", "2-Demo", "3-Demo",
                "4-Demo", "5-Demo", "6-Demo", "7-Demo", "10-Demo",
            )
        )

        role_rows = conn.execute(text("SELECT role_id, lower(role_name) AS role_name FROM roles")).mappings().all()
        role_ids = {row["role_name"]: row["role_id"] for row in role_rows}
        counts["roles"] = len(role_ids)
        required_roles = {"admin", "staff", "student"}
        if not required_roles.issubset(role_ids):
            raise RuntimeError("Required admin, staff, and student roles are missing.")

        section_ids: dict[str, int] = {}
        for section_name in section_names:
            section_ids[section_name] = _insert_id(
                conn,
                "INSERT INTO sections (section) VALUES (:section) RETURNING id",
                {"section": section_name},
            )
        counts["sections"] = len(section_ids)

        staff_ids: list[int] = []
        staff_user_ids: list[int] = []
        for index, (name, number, email, username, color) in enumerate(STAFF, start=1):
            staff_id = _insert_id(
                conn,
                "INSERT INTO staff (name, number, status) VALUES (:name, :number, 'active') RETURNING id",
                {"name": name, "number": number},
            )
            staff_ids.append(staff_id)
            user_id = _insert_id(
                conn,
                """
                INSERT INTO users (email, username, password_hash, person_id, role_id, is_active)
                VALUES (:email, :username, :password_hash, :person_id, :role_id, TRUE)
                RETURNING id
                """,
                {
                    "email": email,
                    "username": username,
                        "password_hash": demo_password_hash,
                    "person_id": staff_id,
                    "role_id": role_ids["staff"],
                },
            )
            staff_user_ids.append(user_id)
            _ensure_user_matches(
                conn,
                user_id=user_id,
                role_id=role_ids["staff"],
                person_id=staff_id,
            )
            image_id = _insert_id(
                conn,
                """
                INSERT INTO profile_images (user_id, filename, content_type, image_data)
                VALUES (:user_id, :filename, 'image/png', :image_data)
                RETURNING id
                """,
                {
                    "user_id": user_id,
                    "filename": f"{username}.png",
                    "image_data": _avatar_png(color),
                },
            )
            _upsert_user_details(
                conn,
                user_id=user_id,
                name=name,
                email=email,
                phone=f"+91 90000 0010{index}",
                image_id=image_id,
                gender=("Female" if index in (1, 3) else "Male"),
                date_of_birth=date(1985 + index, 4, 12),
            )
        counts["staff"] = len(staff_ids)
        counts["staff_users"] = len(staff_user_ids)

        subject_ids: list[int] = []
        for code, name, description in SUBJECTS:
            subject_ids.append(
                _insert_id(
                    conn,
                    """
                    INSERT INTO subjects (code, name, description, status)
                    VALUES (:code, :name, :description, 'active')
                    RETURNING id
                    """,
                    {"code": code, "name": name, "description": description},
                )
            )
        counts["subjects"] = len(subject_ids)

        classes: list[dict[str, Any]] = []
        class_index = 0
        for grade_name in grade_names:
            for section_name in section_names:
                # Give each of the 20 demo classes its own homeroom teacher.
                homeroom_staff = staff_ids[class_index]
                grade_id = _insert_id(
                    conn,
                    """
                    INSERT INTO grades (academic_year, grade, section_id, staff_id, status)
                    VALUES (:academic_year, :grade, :section_id, :staff_id, 'active')
                    RETURNING id
                    """,
                    {
                        "academic_year": academic_year,
                        "grade": grade_name,
                        "section_id": section_ids[section_name],
                        "staff_id": homeroom_staff,
                    },
                )
                classes.append(
                    {
                        "grade_id": grade_id,
                        "grade": grade_name,
                        "section_id": section_ids[section_name],
                        "section": section_name,
                        "staff_id": homeroom_staff,
                        "students": [],
                    }
                )
                class_index += 1
        counts["grades"] = len(classes)

        admin = conn.execute(
            text(
                """
                SELECT u.id, u.role_id
                FROM users u
                WHERE u.role_id = :admin_role_id
                ORDER BY u.id
                LIMIT 1
                """
            ),
            {"admin_role_id": role_ids["admin"]},
        ).mappings().first()
        if not admin:
            raise RuntimeError("No admin account exists to own demo exam and audit records.")
        admin_user_id = int(admin["id"])

        student_counter = 0
        next_student_account_number = 17
        student_user_ids: list[int] = []
        for class_index, class_item in enumerate(classes):
            grade_label = class_item["grade"]
            section_label = class_item["section"]
            for seat in range(20):
                student_counter += 1
                if class_index < 4 and seat < 4:
                    account_number = class_index * 4 + seat + 1
                else:
                    account_number = next_student_account_number
                    next_student_account_number += 1
                first_name, guardian = STUDENT_NAMES[(student_counter - 1) % len(STUDENT_NAMES)]
                name = (
                    first_name
                    if account_number <= len(STUDENT_NAMES)
                    else f"{first_name} {student_counter:03d}"
                )
                roll_number = (
                    f"D{grade_label}{section_label}-{seat + 1:02d}"
                    if legacy_seed
                    else f"D-{grade_label}-{section_label}-{seat + 1:02d}"
                )
                phone = f"+91 90000 002{student_counter:02d}"
                student_id = _insert_id(
                    conn,
                    """
                    INSERT INTO students (
                        name, roll_number, admission_date, parent_name,
                        mobile_number, grade, section, status
                    ) VALUES (
                        :name, :roll_number, :admission_date, :parent_name,
                        :mobile_number, :grade, :section, 'active'
                    ) RETURNING id
                    """,
                    {
                        "name": name,
                        "roll_number": roll_number,
                        "admission_date": date(today.year - 2, 6, 1),
                        "parent_name": guardian,
                        "mobile_number": phone,
                        "grade": grade_label,
                        "section": section_label,
                    },
                )
                email = f"student{account_number:03d}@example.com"
                username = f"demo_student{account_number:03d}"
                user_id = _insert_id(
                    conn,
                    """
                    INSERT INTO users (email, username, password_hash, person_id, role_id, is_active)
                    VALUES (:email, :username, :password_hash, :person_id, :role_id, TRUE)
                    RETURNING id
                    """,
                    {
                        "email": email,
                        "username": username,
                        "password_hash": demo_password_hash,
                        "person_id": student_id,
                        "role_id": role_ids["student"],
                    },
                )
                image_id = _insert_id(
                    conn,
                    """
                    INSERT INTO profile_images (user_id, filename, content_type, image_data)
                    VALUES (:user_id, :filename, 'image/png', :image_data)
                    RETURNING id
                    """,
                    {
                        "user_id": user_id,
                        "filename": f"{username}.png",
                        "image_data": _avatar_png(
                            ((49 + student_counter * 29) % 220 + 25,
                             (85 + student_counter * 37) % 150 + 50,
                             (125 + student_counter * 17) % 120 + 80)
                        ),
                    },
                )
                _upsert_user_details(
                    conn,
                    user_id=user_id,
                    name=name,
                    email=email,
                    phone=phone,
                    image_id=image_id,
                    gender=("Female" if student_counter % 2 == 0 else "Male"),
                    date_of_birth=date(2020 - int(re.match(r"\d+", grade_label).group()), 6, 15),
                    parent_name=guardian,
                    parent_phone=f"+91 90000 003{student_counter:02d}",
                )
                class_item["students"].append(
                    {"id": student_id, "name": name, "user_id": user_id}
                )
                student_user_ids.append(user_id)
                _ensure_user_matches(
                    conn,
                    user_id=user_id,
                    role_id=role_ids["student"],
                    person_id=student_id,
                )
        counts["students"] = student_counter
        counts["student_users"] = len(student_user_ids)
        counts["users"] = 1 + len(staff_user_ids) + len(student_user_ids)
        counts["user_details"] = counts["users"]

        admin_log = (
            "Demo admin account ready: admin@gmail.com"
            if legacy_seed
            else "Demo admin account ready"
        )
        _ensure_demo_log(conn, admin_user_id, admin_log)
        for user_id in staff_user_ids + student_user_ids:
            _ensure_demo_log(conn, user_id, "Demo account created")

        timetable_by_class: dict[tuple[int, int], list[dict[str, Any]]] = {}
        teacher_random = random.Random(20261209)
        for class_idx, class_item in enumerate(classes):
            class_slots: list[dict[str, Any]] = []
            for weekday in range(1, 6):
                for period_index, (start_time, end_time) in enumerate(PERIODS):
                    subject_idx = (period_index + weekday + class_idx) % len(subject_ids)
                    teacher_idx = teacher_random.randrange(len(staff_ids))
                    timetable_id = _insert_id(
                        conn,
                        """
                        INSERT INTO timetables (
                            grade_id, section_id, day_of_week, period_number,
                            start_time, end_time, room, status,
                            default_subject_id, default_staff_id, valid_from, valid_to
                        ) VALUES (
                            :grade_id, :section_id, :day_of_week, :period_number,
                            :start_time, :end_time, :room, 'active',
                            :subject_id, :staff_id, :valid_from, NULL
                        ) RETURNING id
                        """,
                        {
                            "grade_id": class_item["grade_id"],
                            "section_id": class_item["section_id"],
                            "day_of_week": weekday,
                            "period_number": period_index + 1,
                            "start_time": start_time,
                            "end_time": end_time,
                            "room": f"Room {101 + class_idx}",
                            "subject_id": subject_ids[subject_idx],
                            "staff_id": staff_ids[teacher_idx],
                            "valid_from": school_days[0],
                        },
                    )
                    class_slots.append(
                        {
                            "id": timetable_id,
                            "weekday": weekday,
                            "period": period_index + 1,
                            "subject_id": subject_ids[subject_idx],
                            "staff_id": staff_ids[teacher_idx],
                        }
                    )
            timetable_by_class[(class_item["grade_id"], class_item["section_id"])] = class_slots
        counts["timetables"] = sum(len(rows) for rows in timetable_by_class.values())

        session_counter = 0
        attendance_counter = 0
        attendance_statuses = ("PRESENT", "PRESENT", "PRESENT", "LATE", "ABSENT", "EXCUSED")
        for class_idx, class_item in enumerate(classes):
            slots = timetable_by_class[(class_item["grade_id"], class_item["section_id"])]
            for school_day_idx, session_date in enumerate(session_dates):
                todays_slots = [slot for slot in slots if slot["weekday"] == session_date.isoweekday()]
                for slot in todays_slots:
                    is_conducted = session_date <= reference_date
                    session_id = _insert_id(
                        conn,
                        """
                        INSERT INTO class_sessions (
                            timetable_id, subject_id, staff_id, session_date,
                            is_conducted, remarks
                        ) VALUES (
                            :timetable_id, :subject_id, :staff_id, :session_date,
                            :is_conducted, :remarks
                        ) RETURNING id
                        """,
                        {
                            "timetable_id": slot["id"],
                            "subject_id": slot["subject_id"],
                            "staff_id": slot["staff_id"],
                            "session_date": session_date,
                            "is_conducted": is_conducted,
                            "remarks": "Demo lesson completed" if is_conducted else "Upcoming demo lesson",
                        },
                    )
                    session_counter += 1
                    if not is_conducted:
                        continue
                    for student_idx, student in enumerate(class_item["students"]):
                        status = attendance_statuses[(school_day_idx + slot["period"] + student_idx) % len(attendance_statuses)]
                        _insert_once(
                            conn,
                            """
                            INSERT INTO attendance (session_id, student_id, academic_year, status, remarks)
                            VALUES (:session_id, :student_id, :academic_year, :status, :remarks)
                            """,
                            {
                                "session_id": session_id,
                                "student_id": student["id"],
                                "academic_year": academic_year,
                                "status": status,
                                "remarks": ("Demo attendance note" if status in {"LATE", "EXCUSED"} else None),
                            },
                        )
                        attendance_counter += 1
        counts["class_sessions"] = session_counter
        counts["attendance"] = attendance_counter

        exam_counter = 0
        exam_subject_counter = 0
        marks_counter = 0
        audit_counter = 0
        for class_idx, class_item in enumerate(classes):
            exam_id = _insert_id(
                conn,
                """
                INSERT INTO exams (
                    name, academic_year, grade_id, grade_name, section_id,
                    section_name, description, start_date, end_date, status, created_by
                ) VALUES (
                    :name, :academic_year, :grade_id, :grade_name, :section_id,
                    :section_name, :description, :start_date, :end_date, 'published', :created_by
                ) RETURNING id
                """,
                {
                    "name": (
                        f"Term 1 Assessment - Grade {class_item['grade']}{class_item['section']}"
                        if legacy_seed
                        else f"Demo Term 1 Assessment - Grade {class_item['grade']} {class_item['section']}"
                    ),
                    "academic_year": academic_year,
                    "grade_id": class_item["grade_id"],
                    "grade_name": class_item["grade"],
                    "section_id": class_item["section_id"],
                    "section_name": class_item["section"],
                    "description": "Published demo assessment with sample marks.",
                    "start_date": today - timedelta(days=14),
                    "end_date": today - timedelta(days=12),
                    "created_by": admin_user_id,
                },
            )
            exam_counter += 1
            for student in class_item["students"]:
                _insert_once(
                    conn,
                    "INSERT INTO exam_students (exam_id, student_id) VALUES (:exam_id, :student_id)",
                    {"exam_id": exam_id, "student_id": student["id"]},
                )
            for subject_idx, subject_id in enumerate(subject_ids):
                exam_subject_id = _insert_id(
                    conn,
                    """
                    INSERT INTO exam_subjects (
                        exam_id, subject_id, max_marks, pass_marks, exam_date,
                        evaluator_staff_id, evaluation_status
                    ) VALUES (
                        :exam_id, :subject_id, 100, 40, :exam_date,
                        :evaluator_staff_id, 'completed'
                    ) RETURNING id
                    """,
                    {
                        "exam_id": exam_id,
                        "subject_id": subject_id,
                        "exam_date": today - timedelta(days=14) + timedelta(days=subject_idx),
                        "evaluator_staff_id": staff_ids[subject_idx % len(staff_ids)],
                    },
                )
                exam_subject_counter += 1
                for student_idx, student in enumerate(class_item["students"]):
                    score = 68 + ((class_idx * 11 + student_idx * 5 + subject_idx * 7) % 29)
                    student_mark_id = _insert_id(
                        conn,
                        """
                        INSERT INTO student_marks (
                            exam_subject_id, student_id, marks_obtained, is_absent,
                            remarks, created_by, updated_by
                        ) VALUES (
                            :exam_subject_id, :student_id, :marks_obtained, FALSE,
                            :remarks, :created_by, :updated_by
                        ) RETURNING id
                        """,
                        {
                            "exam_subject_id": exam_subject_id,
                            "student_id": student["id"],
                            "marks_obtained": score,
                            "remarks": "Demo result",
                            "created_by": admin_user_id,
                            "updated_by": admin_user_id,
                        },
                    )
                    marks_counter += 1
                    has_audit = conn.execute(
                        text("SELECT 1 FROM student_marks_audit WHERE student_mark_id = :id LIMIT 1"),
                        {"id": student_mark_id},
                    ).first()
                    if not has_audit:
                        conn.execute(
                            text(
                                """
                                INSERT INTO student_marks_audit (
                                    student_mark_id, action, new_marks, new_is_absent,
                                    new_remarks, changed_by
                                ) VALUES (
                                    :student_mark_id, 'created', :new_marks, FALSE,
                                    'Demo result', :changed_by
                                )
                                """
                            ),
                            {
                                "student_mark_id": student_mark_id,
                                "new_marks": score,
                                "changed_by": admin_user_id,
                            },
                        )
                        audit_counter += 1
        counts["exams"] = exam_counter
        counts["exam_students"] = len(classes) * 20
        counts["exam_subjects"] = exam_subject_counter
        counts["student_marks"] = marks_counter
        counts["student_marks_audit"] = audit_counter
        counts["profile_images"] = len(staff_user_ids) + len(student_user_ids)
        counts["access_logs"] = len(staff_user_ids) + len(student_user_ids) + 2
        counts["refresh_tokens"] = 0
        counts["password_reset_tokens"] = 0

        _ensure_demo_log(conn, admin_user_id, SEED_MARKER)

    return counts


def ensure_bootstrap_admin_from_database() -> None:
    """Seed the first admin when startup has not already done so."""
    from database import SessionLocal

    db = SessionLocal()
    try:
        ensure_bootstrap_admin(db)
    finally:
        db.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Add missing ERP demo records without overwriting existing data.")
    parser.add_argument(
        "--confirm-demo-db",
        action="store_true",
        help="Confirm DATABASE_URL points to the dedicated demo database.",
    )
    args = parser.parse_args()
    if not args.confirm_demo_db:
        parser.error("Refusing to write data without --confirm-demo-db")

    if not DATABASE_URL:
        raise SystemExit("DATABASE_URL is not configured")

    print(f"Demo seed target: {engine.url.host}/{engine.url.database}")
    try:
        counts = seed_demo_data()
    except RuntimeError as exc:
        raise SystemExit(str(exc)) from exc

    print("Demo data is ready. Existing rows were reused; missing rows were added.")
    for table, count in counts.items():
        print(f"  {table}: {count}")
    print(f"\nDemo staff/student password: {DEMO_PASSWORD}")
    print("Admin login: admin@gmail.com (use the configured bootstrap admin password)")


if __name__ == "__main__":
    main()
