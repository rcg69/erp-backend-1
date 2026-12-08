-- Demo data for the existing Mark-1 PostgreSQL schema.
-- Run this whole file in pgAdmin Query Tool. It is idempotent and commits
-- only when every statement succeeds. It does not delete existing records.
-- Demo student/staff login password: DemoAccess123!

BEGIN;

CREATE TEMP TABLE _demo_staff (
    staff_no text PRIMARY KEY,
    staff_id integer
) ON COMMIT DROP;

CREATE TEMP TABLE _demo_classes (
    class_no integer PRIMARY KEY,
    grade_name text NOT NULL,
    section_name text NOT NULL,
    section_id integer NOT NULL,
    grade_id integer NOT NULL,
    staff_id integer NOT NULL
) ON COMMIT DROP;

CREATE TEMP TABLE _demo_students (
    class_no integer NOT NULL,
    grade_name text NOT NULL,
    section_name text NOT NULL,
    seat integer NOT NULL,
    account_no integer NOT NULL,
    student_id integer NOT NULL,
    user_id integer,
    full_name text NOT NULL,
    guardian_name text NOT NULL,
    PRIMARY KEY (class_no, seat)
) ON COMMIT DROP;

CREATE TEMP TABLE _demo_staff_users (
    staff_no text PRIMARY KEY,
    staff_id integer NOT NULL,
    user_id integer NOT NULL,
    full_name text NOT NULL,
    email text NOT NULL
) ON COMMIT DROP;

-- Roles are normally created by the API schema bootstrap. Ensure they exist.
INSERT INTO roles (role_name)
VALUES ('admin'), ('staff'), ('student')
ON CONFLICT (role_name) DO NOTHING;

-- Ensure a first admin exists on a new database. This is an Argon2 hash for ram123.
INSERT INTO users (email, username, password_hash, role_id, is_active)
SELECT 'admin@gmail.com', 'admin',
       '$argon2id$v=19$m=65536,t=3,p=4$RPQUsk0hW0YBdXHMn9r6zw$fylStJvB+Ti3zCvmjYcWBQAGgEKuDuXmsYfPFZpdEII',
       r.role_id, TRUE
FROM roles r
WHERE lower(r.role_name) = 'admin'
ON CONFLICT DO NOTHING;

INSERT INTO user_details (user_id, full_name, email_address)
SELECT id, 'Administrator', 'admin@gmail.com'
FROM users WHERE lower(email) = 'admin@gmail.com'
ON CONFLICT (user_id) DO NOTHING;

INSERT INTO sections (section)
VALUES ('DEMO-A'), ('DEMO-B')
ON CONFLICT (section) DO NOTHING;

-- Keep the first four staff identities compatible with the existing seeder.
INSERT INTO staff (name, number, status) VALUES
    ('Ananya Rao',  'DEMO-ST-01', 'active'),
    ('Rohan Mehta', 'DEMO-ST-02', 'active'),
    ('Meera Nair',  'DEMO-ST-03', 'active'),
    ('Kabir Shah',  'DEMO-ST-04', 'active'),
    ('Nisha Iyer',  'DEMO-ST-05', 'active'),
    ('Vikram Rao',  'DEMO-ST-06', 'active'),
    ('Pooja Menon', 'DEMO-ST-07', 'active'),
    ('Arjun Nair',  'DEMO-ST-08', 'active'),
    ('Kavya Shah',  'DEMO-ST-09', 'active'),
    ('Rahul Das',   'DEMO-ST-10', 'active'),
    ('Sneha Reddy', 'DEMO-ST-11', 'active'),
    ('Aditya Bose', 'DEMO-ST-12', 'active'),
    ('Ira Thomas',  'DEMO-ST-13', 'active'),
    ('Karan Joshi', 'DEMO-ST-14', 'active'),
    ('Maya Kapoor', 'DEMO-ST-15', 'active'),
    ('Sahil Verma', 'DEMO-ST-16', 'active'),
    ('Tara Patel',  'DEMO-ST-17', 'active'),
    ('Neel Kulkarni','DEMO-ST-18', 'active'),
    ('Zara Ali',    'DEMO-ST-19', 'active'),
    ('Dev Malhotra','DEMO-ST-20', 'active')
ON CONFLICT (number) DO NOTHING;

INSERT INTO _demo_staff (staff_no, staff_id)
SELECT number, id FROM staff WHERE number LIKE 'DEMO-ST-%';

INSERT INTO subjects (code, name, description, status) VALUES
    ('DEMO-MATH', 'Mathematics', 'Numbers, patterns and problem solving', 'active'),
    ('DEMO-ENG',  'English', 'Reading, writing and communication', 'active'),
    ('DEMO-SCI',  'Science', 'Life, materials and the physical world', 'active'),
    ('DEMO-SOC',  'Social Studies', 'History, geography and civics', 'active')
ON CONFLICT DO NOTHING;

-- Create grades in the same order as the current Python seeder. This keeps
-- existing Grade 8/9 demo accounts mapped to the same classes and logins.
WITH grade_list(grade_name, grade_order) AS (
    VALUES ('8-Demo',1), ('9-Demo',2), ('1-Demo',3), ('2-Demo',4),
           ('3-Demo',5), ('4-Demo',6), ('5-Demo',7), ('6-Demo',8),
           ('7-Demo',9), ('10-Demo',10)
), class_list AS (
    SELECT row_number() OVER (ORDER BY g.grade_order, s.section_order)::integer AS class_no,
           g.grade_name, s.section_name, s.section_order
    FROM grade_list g
    CROSS JOIN (VALUES ('DEMO-A',1), ('DEMO-B',2)) AS s(section_name, section_order)
)
INSERT INTO grades (academic_year, grade, section_id, staff_id, status)
SELECT '2026-2027', c.grade_name, sec.id,
       st.staff_id, 'active'
FROM class_list c
JOIN sections sec ON sec.section = c.section_name
JOIN _demo_staff st ON st.staff_no = 'DEMO-ST-' || lpad(c.class_no::text, 2, '0')
ON CONFLICT (academic_year, grade, section_id) DO NOTHING;

WITH grade_list(grade_name, grade_order) AS (
    VALUES ('8-Demo',1), ('9-Demo',2), ('1-Demo',3), ('2-Demo',4),
           ('3-Demo',5), ('4-Demo',6), ('5-Demo',7), ('6-Demo',8),
           ('7-Demo',9), ('10-Demo',10)
), class_list AS (
    SELECT row_number() OVER (ORDER BY g.grade_order, s.section_order)::integer AS class_no,
           g.grade_name, s.section_name
    FROM grade_list g
    CROSS JOIN (VALUES ('DEMO-A',1), ('DEMO-B',2)) AS s(section_name, section_order)
)
INSERT INTO _demo_classes (class_no, grade_name, section_name, section_id, grade_id, staff_id)
SELECT c.class_no, c.grade_name, c.section_name, sec.id, g.id, g.staff_id
FROM class_list c
JOIN sections sec ON sec.section = c.section_name
JOIN grades g ON g.academic_year = '2026-2027'
              AND g.grade = c.grade_name AND g.section_id = sec.id;

-- Create staff accounts, using the app's Argon2 format for DemoAccess123!.
INSERT INTO users (email, username, password_hash, person_id, role_id, is_active)
SELECT 'staff' || lpad(substring(ds.staff_no from '[0-9]+'), 2, '0') || '@example.com',
       'demo_staff' || lpad(substring(ds.staff_no from '[0-9]+'), 2, '0'),
       '$argon2id$v=19$m=65536,t=3,p=4$ifTQTQMQ2ZTXc6mmyvB+pQ$qD7mLpfvXG2NUj/CxTmNDooQZo6RFLuS41k3gWLPl3M',
       ds.staff_id, r.role_id, TRUE
FROM _demo_staff ds
JOIN roles r ON lower(r.role_name) = 'staff'
ON CONFLICT DO NOTHING;

INSERT INTO _demo_staff_users (staff_no, staff_id, user_id, full_name, email)
SELECT s.number, s.id, u.id, s.name, u.email
FROM staff s
JOIN users u ON u.person_id = s.id
JOIN roles r ON r.role_id = u.role_id AND lower(r.role_name) = 'staff'
WHERE s.number LIKE 'DEMO-ST-%';

INSERT INTO user_details (
    user_id, full_name, gender, date_of_birth, nationality, mother_tongue,
    mobile_number, email_address, present_village_town_city,
    present_district, present_state, present_pin_code, present_country,
    same_as_present_address, permanent_village_town_city,
    permanent_district, permanent_state, permanent_pin_code, permanent_country
)
SELECT su.user_id, su.full_name,
       CASE WHEN substring(su.staff_no from '[0-9]+')::integer % 2 = 1 THEN 'Female' ELSE 'Male' END,
       make_date(1990 - substring(su.staff_no from '[0-9]+')::integer % 10, 4, 12),
       'Indian', 'English', '+91 90000 001' || substring(su.staff_no from '[0-9]+'),
       su.email, 'Hyderabad', 'Hyderabad', 'Telangana', '500001', 'India', TRUE,
       'Hyderabad', 'Hyderabad', 'Telangana', '500001', 'India'
FROM _demo_staff_users su
ON CONFLICT (user_id) DO UPDATE SET
    full_name = COALESCE(user_details.full_name, EXCLUDED.full_name),
    email_address = COALESCE(user_details.email_address, EXCLUDED.email_address),
    mobile_number = COALESCE(user_details.mobile_number, EXCLUDED.mobile_number);

-- Generate exactly 20 students per demo class. Account numbers 1-16 match
-- the already committed seeder's existing accounts and are reused.
WITH student_rows AS (
    SELECT c.class_no, c.grade_name, c.section_name, seat.seat,
           CASE
             WHEN c.class_no <= 4 AND seat.seat <= 4
               THEN (c.class_no - 1) * 4 + seat.seat
             WHEN c.class_no <= 4
               THEN 17 + (c.class_no - 1) * 16 + (seat.seat - 5)
             ELSE 81 + (c.class_no - 5) * 20 + (seat.seat - 1)
           END AS account_no,
           ((c.class_no - 1) * 20 + seat.seat) AS student_seq,
           c.grade_id, c.section_id
    FROM _demo_classes c
    CROSS JOIN generate_series(1, 20) AS seat(seat)
), student_names(name, guardian) AS (
    VALUES
      ('Aarav Sharma','Ishita Sharma'), ('Aditi Kapoor','Sanjay Kapoor'),
      ('Arjun Verma','Neha Verma'), ('Diya Patel','Kiran Patel'),
      ('Kabir Reddy','Suma Reddy'), ('Mira Iyer','Anil Iyer'),
      ('Reyansh Das','Pooja Das'), ('Sara Khan','Imran Khan'),
      ('Vihaan Joshi','Ritu Joshi'), ('Anaya Menon','Suresh Menon'),
      ('Dev Malhotra','Nisha Malhotra'), ('Tara Bose','Amit Bose'),
      ('Neil Thomas','Grace Thomas'), ('Zoya Ali','Farah Ali'),
      ('Ishaan Kulkarni','Manoj Kulkarni'), ('Myra Chawla','Rakesh Chawla')
), generated AS (
    SELECT sr.*, sn.name, sn.guardian
    FROM student_rows sr
    JOIN student_names sn ON sn.name = (ARRAY[
      'Aarav Sharma','Aditi Kapoor','Arjun Verma','Diya Patel',
      'Kabir Reddy','Mira Iyer','Reyansh Das','Sara Khan',
      'Vihaan Joshi','Anaya Menon','Dev Malhotra','Tara Bose',
      'Neil Thomas','Zoya Ali','Ishaan Kulkarni','Myra Chawla'
    ])[((sr.student_seq - 1) % 16) + 1]
)
INSERT INTO students (name, roll_number, admission_date, parent_name, mobile_number, grade, section, status)
SELECT CASE WHEN account_no <= 16 THEN name ELSE name || ' ' || lpad(student_seq::text, 3, '0') END,
       'D-' || grade_name || '-' || section_name || '-' || lpad(seat::text, 2, '0'),
       make_date(EXTRACT(YEAR FROM CURRENT_DATE)::integer - 2, 6, 1),
       guardian, '+91 90000 002' || student_seq::text,
       grade_name, section_name, 'active'
FROM generated
ON CONFLICT DO NOTHING;

WITH student_rows AS (
    SELECT c.class_no, c.grade_name, c.section_name, seat.seat,
           CASE
             WHEN c.class_no <= 4 AND seat.seat <= 4 THEN (c.class_no - 1) * 4 + seat.seat
             WHEN c.class_no <= 4 THEN 17 + (c.class_no - 1) * 16 + (seat.seat - 5)
             ELSE 81 + (c.class_no - 5) * 20 + (seat.seat - 1)
           END AS account_no,
           ((c.class_no - 1) * 20 + seat.seat) AS student_seq
    FROM _demo_classes c CROSS JOIN generate_series(1,20) AS seat(seat)
), student_names(name, guardian) AS (
    VALUES ('Aarav Sharma','Ishita Sharma'),('Aditi Kapoor','Sanjay Kapoor'),
      ('Arjun Verma','Neha Verma'),('Diya Patel','Kiran Patel'),
      ('Kabir Reddy','Suma Reddy'),('Mira Iyer','Anil Iyer'),
      ('Reyansh Das','Pooja Das'),('Sara Khan','Imran Khan'),
      ('Vihaan Joshi','Ritu Joshi'),('Anaya Menon','Suresh Menon'),
      ('Dev Malhotra','Nisha Malhotra'),('Tara Bose','Amit Bose'),
      ('Neil Thomas','Grace Thomas'),('Zoya Ali','Farah Ali'),
      ('Ishaan Kulkarni','Manoj Kulkarni'),('Myra Chawla','Rakesh Chawla')
), generated AS (
    SELECT sr.*, sn.name, sn.guardian
    FROM student_rows sr
    JOIN student_names sn ON sn.name = (ARRAY[
      'Aarav Sharma','Aditi Kapoor','Arjun Verma','Diya Patel',
      'Kabir Reddy','Mira Iyer','Reyansh Das','Sara Khan',
      'Vihaan Joshi','Anaya Menon','Dev Malhotra','Tara Bose',
      'Neil Thomas','Zoya Ali','Ishaan Kulkarni','Myra Chawla'
    ])[((sr.student_seq - 1) % 16) + 1]
)
INSERT INTO _demo_students (class_no, grade_name, section_name, seat, account_no, student_id, full_name, guardian_name)
SELECT g.class_no, g.grade_name, g.section_name, g.seat, g.account_no, s.id,
       CASE WHEN g.account_no <= 16 THEN g.name ELSE g.name || ' ' || lpad(g.student_seq::text,3,'0') END,
       g.guardian
FROM generated g
JOIN students s ON lower(trim(s.roll_number)) = lower(trim(
    'D-' || g.grade_name || '-' || g.section_name || '-' || lpad(g.seat::text,2,'0')
)) AND lower(trim(s.grade)) = lower(trim(g.grade_name))
    AND lower(trim(s.section)) = lower(trim(g.section_name));

INSERT INTO users (email, username, password_hash, person_id, role_id, is_active)
SELECT 'student' || CASE WHEN account_no < 10 THEN '0' || account_no::text ELSE account_no::text END || '@example.com',
       'demo_student' || CASE WHEN account_no < 10 THEN '0' || account_no::text ELSE account_no::text END,
       '$argon2id$v=19$m=65536,t=3,p=4$ifTQTQMQ2ZTXc6mmyvB+pQ$qD7mLpfvXG2NUj/CxTmNDooQZo6RFLuS41k3gWLPl3M',
       ds.student_id, r.role_id, TRUE
FROM _demo_students ds
JOIN roles r ON lower(r.role_name) = 'student'
ON CONFLICT DO NOTHING;

UPDATE _demo_students ds
SET user_id = u.id
FROM users u
JOIN roles r ON r.role_id = u.role_id AND lower(r.role_name) = 'student'
WHERE u.person_id = ds.student_id;

INSERT INTO user_details (
    user_id, full_name, gender, date_of_birth, nationality, mother_tongue,
    mobile_number, email_address, father_name, father_mobile_number,
    present_village_town_city, present_district, present_state,
    present_pin_code, present_country, same_as_present_address,
    permanent_village_town_city, permanent_district, permanent_state,
    permanent_pin_code, permanent_country
)
SELECT ds.user_id, ds.full_name,
       CASE WHEN ds.account_no % 2 = 0 THEN 'Female' ELSE 'Male' END,
       make_date(2020 - split_part(ds.grade_name, '-', 1)::integer, 6, 15),
       'Indian', 'English', '+91 90000 002' || ds.account_no::text,
       u.email, ds.guardian_name, '+91 90000 003' || ds.account_no::text,
       'Hyderabad', 'Hyderabad', 'Telangana', '500001', 'India', TRUE,
       'Hyderabad', 'Hyderabad', 'Telangana', '500001', 'India'
FROM _demo_students ds JOIN users u ON u.id = ds.user_id
WHERE ds.user_id IS NOT NULL
ON CONFLICT (user_id) DO UPDATE SET
    full_name = COALESCE(user_details.full_name, EXCLUDED.full_name),
    email_address = COALESCE(user_details.email_address, EXCLUDED.email_address),
    mobile_number = COALESCE(user_details.mobile_number, EXCLUDED.mobile_number),
    father_name = COALESCE(user_details.father_name, EXCLUDED.father_name),
    father_mobile_number = COALESCE(user_details.father_mobile_number, EXCLUDED.father_mobile_number);

-- Weekly schedule: weekdays, four periods. The 20 staff are randomized as
-- subject teachers; each class's class teacher remains its distinct grade staff.
INSERT INTO timetables (
    grade_id, section_id, day_of_week, period_number, start_time, end_time,
    room, status, default_subject_id, default_staff_id, valid_from, valid_to
)
SELECT c.grade_id, c.section_id, d.weekday, p.period,
       p.start_time, p.end_time, 'Room ' || (100 + c.class_no), 'active',
       subj.id, teacher.id, CURRENT_DATE - 30, NULL
FROM _demo_classes c
CROSS JOIN generate_series(1,5) AS d(weekday)
CROSS JOIN (VALUES
    (1, TIME '08:30', TIME '09:15'), (2, TIME '09:15', TIME '10:00'),
    (3, TIME '10:15', TIME '11:00'), (4, TIME '11:00', TIME '11:45')
) AS p(period, start_time, end_time)
CROSS JOIN LATERAL (
    SELECT id FROM subjects WHERE code IN ('DEMO-MATH','DEMO-ENG','DEMO-SCI','DEMO-SOC')
    ORDER BY code OFFSET ((c.class_no + d.weekday + p.period) % 4) LIMIT 1
) subj
CROSS JOIN LATERAL (
    SELECT id FROM staff
    WHERE number = 'DEMO-ST-' || lpad((floor(random() * 20)::integer + 1)::text,2,'0')
    LIMIT 1
) teacher
ON CONFLICT DO NOTHING;

-- Save the schedules to a mapping table for dated sessions and attendance.
CREATE TEMP TABLE _demo_timetables ON COMMIT DROP AS
SELECT t.id AS timetable_id, c.class_no, c.grade_id, c.section_id,
       t.day_of_week, t.period_number, t.default_subject_id, t.default_staff_id
FROM timetables t JOIN _demo_classes c
  ON c.grade_id = t.grade_id AND c.section_id = t.section_id
WHERE t.day_of_week BETWEEN 1 AND 5 AND t.period_number BETWEEN 1 AND 4;

WITH school_dates AS (
    SELECT day::date AS session_date, TRUE AS is_conducted
    FROM generate_series(CURRENT_DATE - 30, CURRENT_DATE, INTERVAL '1 day') AS days(day)
    WHERE EXTRACT(ISODOW FROM day) BETWEEN 1 AND 5
    ORDER BY day DESC LIMIT 10
), upcoming_dates AS (
    SELECT day::date AS session_date, FALSE AS is_conducted
    FROM generate_series(CURRENT_DATE + 1, CURRENT_DATE + 21, INTERVAL '1 day') AS days(day)
    WHERE EXTRACT(ISODOW FROM day) BETWEEN 1 AND 5
    ORDER BY day LIMIT 5
), dates AS (
    SELECT * FROM school_dates UNION ALL SELECT * FROM upcoming_dates
)
INSERT INTO class_sessions (timetable_id, subject_id, staff_id, session_date, is_conducted, remarks)
SELECT tt.timetable_id, tt.default_subject_id, tt.default_staff_id, d.session_date,
       d.is_conducted, CASE WHEN d.is_conducted THEN 'Demo lesson completed' ELSE 'Upcoming demo lesson' END
FROM _demo_timetables tt CROSS JOIN dates d
WHERE EXTRACT(ISODOW FROM d.session_date) = tt.day_of_week
ON CONFLICT DO NOTHING;

INSERT INTO attendance (session_id, student_id, academic_year, status, remarks)
SELECT cs.id, ds.student_id, '2026-2027',
       CASE mod(ds.seat + EXTRACT(DOY FROM cs.session_date)::integer, 6)
         WHEN 0 THEN 'ABSENT' WHEN 1 THEN 'LATE' WHEN 2 THEN 'EXCUSED' ELSE 'PRESENT'
       END,
       CASE WHEN mod(ds.seat + EXTRACT(DOY FROM cs.session_date)::integer, 6) IN (1,2) THEN 'Demo attendance note' ELSE NULL END
FROM class_sessions cs
JOIN _demo_timetables tt ON tt.timetable_id = cs.timetable_id
JOIN _demo_students ds ON ds.class_no = tt.class_no
WHERE cs.is_conducted
ON CONFLICT DO NOTHING;

-- One published assessment per class, with roster, subjects, sample marks,
-- and audit entries. Use the existing admin as the record owner.
CREATE TEMP TABLE _demo_admin ON COMMIT DROP AS
SELECT u.id AS user_id FROM users u JOIN roles r ON r.role_id = u.role_id
WHERE lower(r.role_name) = 'admin' ORDER BY u.id LIMIT 1;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM _demo_admin) THEN
        RAISE EXCEPTION 'No admin user exists. Start the API once to run its admin bootstrap, then rerun this SQL.';
    END IF;
END $$;

INSERT INTO exams (
    name, academic_year, grade_id, grade_name, section_id, section_name,
    description, start_date, end_date, status, created_by
)
SELECT 'Demo Term 1 Assessment - Grade ' || c.grade_name || ' ' || c.section_name,
       '2026-2027', c.grade_id, c.grade_name, c.section_id, c.section_name,
       'Published demo assessment with sample marks.', CURRENT_DATE - 14,
       CURRENT_DATE - 12, 'published', a.user_id
FROM _demo_classes c CROSS JOIN _demo_admin a
WHERE NOT EXISTS (
    SELECT 1 FROM exams e WHERE e.name = 'Demo Term 1 Assessment - Grade ' || c.grade_name || ' ' || c.section_name
      AND e.academic_year = '2026-2027' AND e.grade_id = c.grade_id AND e.section_id = c.section_id
);

CREATE TEMP TABLE _demo_exams ON COMMIT DROP AS
SELECT e.id AS exam_id, c.class_no, c.grade_id, c.grade_name, c.section_id, c.section_name
FROM exams e JOIN _demo_classes c ON c.grade_id = e.grade_id AND c.section_id = e.section_id
WHERE e.academic_year = '2026-2027'
  AND e.name = 'Demo Term 1 Assessment - Grade ' || c.grade_name || ' ' || c.section_name;

INSERT INTO exam_students (exam_id, student_id)
SELECT e.exam_id, ds.student_id FROM _demo_exams e JOIN _demo_students ds USING (class_no)
ON CONFLICT DO NOTHING;

WITH exam_subject_rows AS (
    SELECT e.exam_id, s.id AS subject_id, s.code,
           row_number() OVER (PARTITION BY e.exam_id ORDER BY s.code)::integer AS subject_no
    FROM _demo_exams e CROSS JOIN subjects s
    WHERE s.code IN ('DEMO-MATH','DEMO-ENG','DEMO-SCI','DEMO-SOC')
)
INSERT INTO exam_subjects (exam_id, subject_id, max_marks, pass_marks, exam_date, evaluator_staff_id, evaluation_status)
SELECT es.exam_id, es.subject_id, 100, 40, CURRENT_DATE - 14 + es.subject_no - 1,
       st.id, 'completed'
FROM exam_subject_rows es
JOIN staff st ON st.number = 'DEMO-ST-' || lpad(es.subject_no::text,2,'0')
ON CONFLICT DO NOTHING;

INSERT INTO student_marks (exam_subject_id, student_id, marks_obtained, is_absent, remarks, created_by, updated_by)
SELECT es.id, ds.student_id,
       68 + mod(e.class_no * 11 + ds.seat * 5 +
          CASE s.code WHEN 'DEMO-MATH' THEN 1 WHEN 'DEMO-ENG' THEN 2 WHEN 'DEMO-SCI' THEN 3 ELSE 4 END * 7, 29),
       FALSE, 'Demo result', a.user_id, a.user_id
FROM _demo_exams e
JOIN exam_subjects es ON es.exam_id = e.exam_id
JOIN subjects s ON s.id = es.subject_id AND s.code IN ('DEMO-MATH','DEMO-ENG','DEMO-SCI','DEMO-SOC')
JOIN _demo_students ds ON ds.class_no = e.class_no
CROSS JOIN _demo_admin a
ON CONFLICT DO NOTHING;

INSERT INTO student_marks_audit (student_mark_id, action, new_marks, new_is_absent, new_remarks, changed_by)
SELECT sm.id, 'created', sm.marks_obtained, sm.is_absent, sm.remarks, sm.created_by
FROM student_marks sm
JOIN _demo_exams e ON EXISTS (
    SELECT 1 FROM exam_subjects es WHERE es.id = sm.exam_subject_id AND es.exam_id = e.exam_id
)
JOIN _demo_students ds ON ds.student_id = sm.student_id AND ds.class_no = e.class_no
WHERE NOT EXISTS (SELECT 1 FROM student_marks_audit a WHERE a.student_mark_id = sm.id);

INSERT INTO access_logs (user_id, action)
SELECT su.user_id, 'Demo account created' FROM _demo_staff_users su
WHERE NOT EXISTS (SELECT 1 FROM access_logs l WHERE l.user_id = su.user_id AND l.action = 'Demo account created');
INSERT INTO access_logs (user_id, action)
SELECT ds.user_id, 'Demo account created' FROM _demo_students ds
WHERE ds.user_id IS NOT NULL
  AND NOT EXISTS (SELECT 1 FROM access_logs l WHERE l.user_id = ds.user_id AND l.action = 'Demo account created');
INSERT INTO access_logs (user_id, action)
SELECT user_id, 'DEMO_DATA_SEED_V2' FROM _demo_admin a
WHERE NOT EXISTS (SELECT 1 FROM access_logs l WHERE l.action = 'DEMO_DATA_SEED_V2');

COMMIT;
