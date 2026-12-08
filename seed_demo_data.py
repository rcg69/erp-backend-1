"""Seed a fresh ERP database with a coherent, rerunnable client demo dataset.

Run only against a dedicated demo database after setting DATABASE_URL:
    python seed_demo_data.py --confirm-demo-db

This script inserts records only. It refuses to run if school/demo tables
already contain data and never deletes or overwrites existing rows.
"""

import argparse
import struct
import zlib
from datetime import date, time, timedelta
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection

from database import DATABASE_URL, engine, ensure_database_schema
from services.bootstrap_service import ensure_bootstrap_admin
from services.password_service import hash_password


SEED_MARKER = "DEMO_DATA_SEED_V1"
LOCK_ID = 741852964
DEMO_PASSWORD = "DemoAccess123!"

SEED_TABLES = (
    "sections",
    "staff",
    "subjects",
    "grades",
    "students",
    "profile_images",
    "timetables",
    "class_sessions",
    "attendance",
    "exams",
    "exam_students",
    "exam_subjects",
    "student_marks",
    "student_marks_audit",
    "access_logs",
)

STAFF = [
    ("Ananya Rao", "DEMO-ST-01", "staff01@example.com", "demo_staff01", (49, 96, 160)),
    ("Rohan Mehta", "DEMO-ST-02", "staff02@example.com", "demo_staff02", (37, 140, 125)),
    ("Meera Nair", "DEMO-ST-03", "staff03@example.com", "demo_staff03", (150, 90, 170)),
    ("Kabir Shah", "DEMO-ST-04", "staff04@example.com", "demo_staff04", (220, 135, 65)),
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


def _academic_year(today: date) -> str:
    start_year = today.year if today.month >= 6 else today.year - 1
    return f"{start_year}-{start_year + 1}"


def _recent_school_days(end_date: date, count: int) -> list[date]:
    days: list[date] = []
    current = end_date
    while len(days) < count:
        if current.isoweekday() <= 5:
            days.append(current)
        current -= timedelta(days=1)
    return list(reversed(days))


def _insert_id(conn: Connection, statement: str, params: dict[str, Any]) -> int:
    return int(conn.execute(text(statement), params).scalar_one())


def _ensure_fresh_demo_database(conn: Connection) -> None:
    marker_exists = conn.execute(
        text("SELECT 1 FROM access_logs WHERE action = :marker LIMIT 1"),
        {"marker": SEED_MARKER},
    ).first()
    if marker_exists:
        raise RuntimeError("Demo data is already seeded; no changes were made.")

    non_admin_users = conn.execute(
        text("SELECT email FROM users WHERE lower(email) <> 'admin@gmail.com' LIMIT 1")
    ).first()
    if non_admin_users:
        raise RuntimeError(
            "This database already has user accounts. Seed only a fresh demo database."
        )

    for table in SEED_TABLES:
        if conn.execute(text(f"SELECT EXISTS (SELECT 1 FROM {table})")).scalar():
            raise RuntimeError(
                f"Table '{table}' already contains data. No demo rows were added. "
                "Use a fresh demo database to keep real school data separate."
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
            ON CONFLICT (user_id) DO NOTHING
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


def seed_demo_data() -> dict[str, int]:
    ensure_database_schema()

    # Check the target before creating even the bootstrap account.
    with engine.begin() as conn:
        conn.execute(text("SELECT pg_advisory_xact_lock(:lock_id)"), {"lock_id": LOCK_ID})
        _ensure_fresh_demo_database(conn)

    ensure_bootstrap_admin_from_database()
    counts: dict[str, int] = {}
    today = date.today()
    academic_year = _academic_year(today)
    school_days = _recent_school_days(today, 10)

    with engine.begin() as conn:
        conn.execute(text("SELECT pg_advisory_xact_lock(:lock_id)"), {"lock_id": LOCK_ID})
        _ensure_fresh_demo_database(conn)

        role_rows = conn.execute(text("SELECT role_id, lower(role_name) AS role_name FROM roles")).mappings().all()
        role_ids = {row["role_name"]: row["role_id"] for row in role_rows}
        counts["roles"] = len(role_ids)
        required_roles = {"admin", "staff", "student"}
        if not required_roles.issubset(role_ids):
            raise RuntimeError("Required admin, staff, and student roles are missing.")

        section_ids: dict[str, int] = {}
        for section_name in ("A", "B"):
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
                    "password_hash": hash_password(DEMO_PASSWORD),
                    "person_id": staff_id,
                    "role_id": role_ids["staff"],
                },
            )
            staff_user_ids.append(user_id)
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
        for grade_name in ("8", "9"):
            for section_name in ("A", "B"):
                homeroom_staff = staff_ids[class_index % len(staff_ids)]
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
                WHERE lower(u.email) = 'admin@gmail.com'
                LIMIT 1
                """
            )
        ).mappings().first()
        if not admin or admin["role_id"] != role_ids["admin"]:
            raise RuntimeError("Expected the initial admin account admin@gmail.com was not found.")
        admin_user_id = int(admin["id"])

        student_counter = 0
        student_user_ids: list[int] = []
        for class_item in classes:
            grade_label = class_item["grade"]
            section_label = class_item["section"]
            for seat in range(4):
                student_counter += 1
                name, guardian = STUDENT_NAMES[student_counter - 1]
                roll_number = f"D{grade_label}{section_label}-{seat + 1:02d}"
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
                email = f"student{student_counter:02d}@example.com"
                username = f"demo_student{student_counter:02d}"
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
                        "password_hash": hash_password(DEMO_PASSWORD),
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
                    date_of_birth=date(2012 - (int(grade_label) - 8), 6, 15),
                    parent_name=guardian,
                    parent_phone=f"+91 90000 003{student_counter:02d}",
                )
                class_item["students"].append(
                    {"id": student_id, "name": name, "user_id": user_id}
                )
                student_user_ids.append(user_id)
        counts["students"] = student_counter
        counts["student_users"] = len(student_user_ids)
        counts["users"] = 1 + len(staff_user_ids) + len(student_user_ids)
        counts["user_details"] = counts["users"]

        for email in ("admin@gmail.com",):
            conn.execute(
                text("INSERT INTO access_logs (user_id, action) VALUES (:user_id, :action)"),
                {"user_id": admin_user_id, "action": f"Demo admin account ready: {email}"},
            )
        for user_id in staff_user_ids + student_user_ids:
            conn.execute(
                text("INSERT INTO access_logs (user_id, action) VALUES (:user_id, :action)"),
                {"user_id": user_id, "action": "Demo account created"},
            )

        timetable_by_class: dict[tuple[int, int], list[dict[str, Any]]] = {}
        for class_idx, class_item in enumerate(classes):
            class_slots: list[dict[str, Any]] = []
            for weekday in range(1, 6):
                for period_index, (start_time, end_time) in enumerate(PERIODS):
                    subject_idx = (period_index + weekday + class_idx) % len(subject_ids)
                    teacher_idx = subject_idx % len(staff_ids)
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
            for school_day_idx, session_date in enumerate(school_days):
                todays_slots = [slot for slot in slots if slot["weekday"] == session_date.isoweekday()]
                for slot in todays_slots:
                    session_id = _insert_id(
                        conn,
                        """
                        INSERT INTO class_sessions (
                            timetable_id, subject_id, staff_id, session_date,
                            is_conducted, remarks
                        ) VALUES (
                            :timetable_id, :subject_id, :staff_id, :session_date,
                            TRUE, 'Demo lesson completed'
                        ) RETURNING id
                        """,
                        {
                            "timetable_id": slot["id"],
                            "subject_id": slot["subject_id"],
                            "staff_id": slot["staff_id"],
                            "session_date": session_date,
                        },
                    )
                    session_counter += 1
                    for student_idx, student in enumerate(class_item["students"]):
                        status = attendance_statuses[(school_day_idx + slot["period"] + student_idx) % len(attendance_statuses)]
                        conn.execute(
                            text(
                                """
                                INSERT INTO attendance (session_id, student_id, academic_year, status, remarks)
                                VALUES (:session_id, :student_id, :academic_year, :status, :remarks)
                                """
                            ),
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
                    "name": f"Term 1 Assessment - Grade {class_item['grade']}{class_item['section']}",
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
                conn.execute(
                    text("INSERT INTO exam_students (exam_id, student_id) VALUES (:exam_id, :student_id)"),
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
        counts["exam_students"] = len(classes) * 4
        counts["exam_subjects"] = exam_subject_counter
        counts["student_marks"] = marks_counter
        counts["student_marks_audit"] = audit_counter
        counts["profile_images"] = len(staff_user_ids) + len(student_user_ids)
        counts["access_logs"] = len(staff_user_ids) + len(student_user_ids) + 2
        counts["refresh_tokens"] = 0
        counts["password_reset_tokens"] = 0

        conn.execute(
            text("INSERT INTO access_logs (user_id, action) VALUES (:user_id, :action)"),
            {"user_id": admin_user_id, "action": SEED_MARKER},
        )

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
    parser = argparse.ArgumentParser(description="Seed a fresh ERP database with client demo records.")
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

    print("Demo data was inserted successfully:")
    for table, count in counts.items():
        print(f"  {table}: {count}")
    print(f"\nDemo staff/student password: {DEMO_PASSWORD}")
    print("Admin login: admin@gmail.com (use the configured bootstrap admin password)")


if __name__ == "__main__":
    main()
