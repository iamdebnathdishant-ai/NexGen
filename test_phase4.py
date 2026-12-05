"""
Phase 4 Automated Test Suite: Student Portal, Date Sheet, Live Exam Engine & Auto-Evaluation (with CSRF).
"""
import re
from datetime import datetime, timedelta
from app import app
from utils.database import execute_query
from werkzeug.security import generate_password_hash


def get_csrf(client, path='/auth/login'):
    r = client.get(path)
    m = re.search(r'<meta name="csrf-token" content="([^"]+)"', r.data.decode('utf-8'))
    assert m, f"CSRF meta tag missing on {path}"
    return m.group(1)


def login_as(client, username, password):
    tok = get_csrf(client, '/auth/login')
    return client.post('/auth/login', data={'csrf_token': tok, 'username': username, 'password': password}, follow_redirects=True)


def run_tests():
    print("=" * 74)
    print("🧪 RUNNING PHASE 4 STUDENT PORTAL, LIVE EXAM ENGINE & EVALUATION TESTS")
    print("=" * 74)
    client = app.test_client()

    execute_query("DELETE FROM exams WHERE exam_title LIKE 'TEST_PHASE4%';", commit=True)
    execute_query("DELETE FROM users WHERE username IN ('p4_student_a', 'p4_student_b');", commit=True)

    pw_hash = generate_password_hash('Password123')
    sa_id = execute_query(
        "INSERT INTO users (full_name, username, email, password_hash, role) VALUES ('Phase4 Student A', 'p4_student_a', 'p4a@college.edu', %s, 'student');",
        (pw_hash,), commit=True
    )
    sb_id = execute_query(
        "INSERT INTO users (full_name, username, email, password_hash, role) VALUES ('Phase4 Student B', 'p4_student_b', 'p4b@college.edu', %s, 'student');",
        (pw_hash,), commit=True
    )

    subj = execute_query("SELECT subject_id FROM subjects LIMIT 1;", fetch='one')
    subject_id = subj['subject_id']
    teacher_id = execute_query("SELECT user_id FROM users WHERE role = 'teacher' LIMIT 1;", fetch='one')['user_id']
    admin_id = execute_query("SELECT user_id FROM users WHERE role = 'admin' LIMIT 1;", fetch='one')['user_id']

    now = datetime.now()
    unpub_id = execute_query(
        """
        INSERT INTO exams (exam_title, subject_id, teacher_id, admin_id, duration_minutes, total_marks, start_time, end_time, status, is_datesheet_published)
        VALUES ('TEST_PHASE4_UNPUBLISHED', %s, %s, %s, 30, 2.00, %s, %s, 'approved', 0);
        """,
        (subject_id, teacher_id, admin_id, now - timedelta(minutes=10), now + timedelta(minutes=50)), commit=True
    )

    upcom_id = execute_query(
        """
        INSERT INTO exams (exam_title, subject_id, teacher_id, admin_id, duration_minutes, total_marks, start_time, end_time, status, is_datesheet_published)
        VALUES ('TEST_PHASE4_UPCOMING', %s, %s, %s, 30, 2.00, %s, %s, 'approved', 1);
        """,
        (subject_id, teacher_id, admin_id, now + timedelta(days=1), now + timedelta(days=1, hours=1)), commit=True
    )
    q_up = execute_query("INSERT INTO questions (exam_id, question_text, marks) VALUES (%s, 'Upcoming Q?', 2.00);", (upcom_id,), commit=True)
    for idx in range(4):
        execute_query("INSERT INTO options (question_id, option_text, is_correct) VALUES (%s, %s, %s);", (q_up, f'UpOpt {idx}', 1 if idx == 0 else 0), commit=True)

    live_id = execute_query(
        """
        INSERT INTO exams (exam_title, subject_id, teacher_id, admin_id, duration_minutes, total_marks, start_time, end_time, status, is_datesheet_published, instructions)
        VALUES ('TEST_PHASE4_LIVE_EXAM', %s, %s, %s, 20, 5.00, %s, %s, 'approved', 1, 'Attempt all.');
        """,
        (subject_id, teacher_id, admin_id, now - timedelta(minutes=10), now + timedelta(minutes=50)), commit=True
    )
    q1_id = execute_query("INSERT INTO questions (exam_id, question_text, marks) VALUES (%s, 'Live Q1 (2 marks)?', 2.00);", (live_id,), commit=True)
    q1_opts = []
    for idx in range(4):
        oid = execute_query("INSERT INTO options (question_id, option_text, is_correct) VALUES (%s, %s, %s);", (q1_id, f'Q1 Opt {idx}', 1 if idx == 1 else 0), commit=True)
        q1_opts.append(oid)

    q2_id = execute_query("INSERT INTO questions (exam_id, question_text, marks) VALUES (%s, 'Live Q2 (3 marks)?', 3.00);", (live_id,), commit=True)
    q2_opts = []
    for idx in range(4):
        oid = execute_query("INSERT INTO options (question_id, option_text, is_correct) VALUES (%s, %s, %s);", (q2_id, f'Q2 Opt {idx}', 1 if idx == 2 else 0), commit=True)
        q2_opts.append(oid)

    try:
        # TEST 1
        print("\n[TEST 1] Testing Student Dashboard & Official Date Sheet Filtering...")
        login_as(client, 'p4_student_a', 'Password123')
        rd = client.get('/student/dashboard')
        assert rd.status_code == 200 and b'TEST_PHASE4_LIVE_EXAM' in rd.data and b'TEST_PHASE4_UNPUBLISHED' not in rd.data
        rds = client.get('/student/datesheet')
        assert rds.status_code == 200 and b'TEST_PHASE4_LIVE_EXAM' in rds.data and b'TEST_PHASE4_UNPUBLISHED' not in rds.data
        print("  ✅ Students only see approved AND published examinations.")

        # TEST 2
        print("\n[TEST 2] Testing Backend Eligibility Enforcement...")
        r_unpub = client.get(f'/exams/{unpub_id}/take', follow_redirects=True)
        assert b'Access denied' in r_unpub.data or b'Student Examination Portal' in r_unpub.data
        r_upcom = client.get(f'/exams/{upcom_id}/take', follow_redirects=True)
        assert b'has not started yet' in r_upcom.data
        assert execute_query("SELECT * FROM exam_attempts WHERE exam_id = %s AND student_id = %s;", (upcom_id, sa_id), fetch='one') is None
        print("  ✅ Unpublished and upcoming exams strictly blocked on backend.")

        # TEST 3
        print("\n[TEST 3] Testing Live Exam Start & Answer Key Security...")
        assert client.get(f'/exams/{live_id}/instructions').status_code == 200
        r_take = client.get(f'/exams/{live_id}/take')
        assert r_take.status_code == 200
        html_take = r_take.data.decode('utf-8')
        assert 'Live Q1 (2 marks)?' in html_take
        assert 'is_correct' not in html_take, "CRITICAL SECURITY BREACH: is_correct exposed!"
        csrf_exam = re.search(r'<meta name="csrf-token" content="([^"]+)"', html_take).group(1)

        attempt = execute_query("SELECT * FROM exam_attempts WHERE exam_id = %s AND student_id = %s;", (live_id, sa_id), fetch='one')
        attempt_id = attempt['attempt_id']
        assert b'still in progress' in client.get(f'/results/{attempt_id}', follow_redirects=True).data
        print("  ✅ Live exam launched cleanly; is_correct strictly concealed; in-progress result blocked.")

        # TEST 4
        print("\n[TEST 4] Testing AJAX Auto-Save, Cross-Question Validation & Clear Response...")
        headers = {'X-CSRFToken': csrf_exam}
        assert client.post(f'/exams/{live_id}/save-answer', json={'question_id': q1_id, 'selected_option_id': q2_opts[0]}, headers=headers).status_code == 400
        assert client.post(f'/exams/{live_id}/save-answer', json={'question_id': q_up, 'selected_option_id': q1_opts[0]}, headers=headers).status_code == 400

        assert client.post(f'/exams/{live_id}/save-answer', json={'question_id': q1_id, 'selected_option_id': q1_opts[0]}, headers=headers).status_code == 200
        r_s2 = client.post(f'/exams/{live_id}/save-answer', json={'question_id': q1_id, 'selected_option_id': q1_opts[1]}, headers=headers)
        assert r_s2.status_code == 200 and r_s2.get_json()['answered_count'] == 1
        assert execute_query("SELECT COUNT(*) AS c FROM student_answers WHERE attempt_id = %s AND question_id = %s;", (attempt_id, q1_id), fetch='one')['c'] == 1

        client.post(f'/exams/{live_id}/save-answer', json={'question_id': q2_id, 'selected_option_id': q2_opts[2]}, headers=headers)
        assert client.post(f'/exams/{live_id}/save-answer', json={'question_id': q2_id, 'selected_option_id': None}, headers=headers).get_json()['answered_count'] == 1
        client.post(f'/exams/{live_id}/save-answer', json={'question_id': q2_id, 'selected_option_id': q2_opts[0]}, headers=headers)

        assert str(q1_opts[1]).encode() in client.get(f'/exams/{live_id}/take').data
        print("  ✅ AJAX auto-save, overwrite, clear response, validation & refresh restore passed.")

        # TEST 5
        print("\n[TEST 5] Testing Manual Submission, Automatic Evaluation & Result Access...")
        r_sub = client.post(f'/exams/{live_id}/submit', json={'auto': 0}, headers=headers)
        assert r_sub.status_code == 200 and f'/results/{attempt_id}' in r_sub.get_json()['redirect_url']
        assert client.post(f'/exams/{live_id}/submit', json={'auto': 0}, headers=headers).status_code == 200

        res_row = execute_query("SELECT * FROM results WHERE attempt_id = %s;", (attempt_id,), fetch='one')
        assert float(res_row['total_marks']) == 5.0 and float(res_row['obtained_marks']) == 2.0 and float(res_row['percentage']) == 40.0 and res_row['result_status'] == 'pass'

        r_res_view = client.get(f'/results/{attempt_id}')
        assert r_res_view.status_code == 200 and b'PASSED' in r_res_view.data and b'40.00%' in r_res_view.data

        client.get('/auth/logout', follow_redirects=True)
        login_as(client, 'p4_student_b', 'Password123')
        assert b'Access denied' in client.get(f'/results/{attempt_id}', follow_redirects=True).data
        print("  ✅ Automatic evaluation, 40% pass logic, idempotency & strict result ownership verified.")

        # TEST 6
        print("\n[TEST 6] Testing Server-Side Timer Expiration & Auto-Submission...")
        csrf_b = get_csrf(client, f'/exams/{live_id}/take')
        att_b_id = execute_query("SELECT attempt_id FROM exam_attempts WHERE exam_id = %s AND student_id = %s;", (live_id, sb_id), fetch='one')['attempt_id']

        client.post(f'/exams/{live_id}/save-answer', json={'question_id': q2_id, 'selected_option_id': q2_opts[2]}, headers={'X-CSRFToken': csrf_b})
        execute_query("UPDATE exam_attempts SET started_at = DATE_SUB(NOW(), INTERVAL 25 MINUTE) WHERE attempt_id = %s;", (att_b_id,), commit=True)

        t_json = client.get(f'/exams/{live_id}/time').get_json()
        assert t_json['expired'] is True and t_json['remaining_seconds'] == 0

        att_b_after = execute_query("SELECT status FROM exam_attempts WHERE attempt_id = %s;", (att_b_id,), fetch='one')
        res_b = execute_query("SELECT * FROM results WHERE attempt_id = %s;", (att_b_id,), fetch='one')
        assert att_b_after['status'] == 'auto_submitted' and float(res_b['obtained_marks']) == 3.0 and res_b['result_status'] == 'pass'
        print("  ✅ Server timer expiry auto-submitted & graded Student B accurately.")

        client.get('/auth/logout', follow_redirects=True)

    finally:
        for eid in [unpub_id, upcom_id, live_id]:
            execute_query("DELETE FROM results WHERE attempt_id IN (SELECT attempt_id FROM exam_attempts WHERE exam_id = %s);", (eid,), commit=True)
            execute_query("DELETE FROM student_answers WHERE attempt_id IN (SELECT attempt_id FROM exam_attempts WHERE exam_id = %s);", (eid,), commit=True)
            execute_query("DELETE FROM exam_attempts WHERE exam_id = %s;", (eid,), commit=True)
            execute_query("DELETE FROM options WHERE question_id IN (SELECT question_id FROM questions WHERE exam_id = %s);", (eid,), commit=True)
            execute_query("DELETE FROM questions WHERE exam_id = %s;", (eid,), commit=True)
            execute_query("DELETE FROM exams WHERE exam_id = %s;", (eid,), commit=True)
        execute_query("DELETE FROM users WHERE user_id IN (%s, %s);", (sa_id, sb_id), commit=True)
        print("\n  ✅ Test data cleaned up cleanly.")

    print("\n" + "=" * 74)
    print("🎉 ALL PHASE 4 LIVE EXAM ENGINE & AUTOMATIC EVALUATION TESTS PASSED!")
    print("=" * 74)


if __name__ == '__main__':
    run_tests()
