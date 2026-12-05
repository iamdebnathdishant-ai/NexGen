"""
Phase 3 Automated Test Suite: Admin Governance & Teacher Enhancements (with CSRF).
"""
import re
from app import app
from utils.database import execute_query


def get_csrf(client, path='/auth/login'):
    r = client.get(path)
    m = re.search(r'<meta name="csrf-token" content="([^"]+)"', r.data.decode('utf-8'))
    assert m, f"CSRF meta tag missing on {path}"
    return m.group(1)


def login_as(client, username, password):
    tok = get_csrf(client, '/auth/login')
    return client.post('/auth/login', data={'csrf_token': tok, 'username': username, 'password': password}, follow_redirects=True)


def run_tests():
    print("=" * 72)
    print("🧪 RUNNING PHASE 3 ADMIN GOVERNANCE & TEACHER ENHANCEMENTS TEST SUITE")
    print("=" * 72)
    client = app.test_client()

    execute_query("DELETE FROM exams WHERE exam_title LIKE 'TEST_PHASE3%';", commit=True)
    execute_query("DELETE FROM users WHERE username = 'test_faculty_p3';", commit=True)

    # TEST 1: Role Access Boundaries on New Admin & Teacher Routes
    print("\n[TEST 1] Testing Role Security on New Endpoints...")
    login_as(client, 'student', 'student_123')
    for url in ['/admin/review-papers', '/admin/datesheet', '/admin/results', '/admin/users', '/teacher/results']:
        r = client.get(url, follow_redirects=True)
        assert b'Access denied' in r.data or b'Student Examination Portal' in r.data
    client.get('/auth/logout', follow_redirects=True)

    login_as(client, 'teacher', 'teacher_123')
    for url in ['/admin/review-papers', '/admin/datesheet', '/admin/results', '/admin/users']:
        r = client.get(url, follow_redirects=True)
        assert b'Access denied' in r.data or b'Faculty Question Paper Portal' in r.data
    print("  ✅ All new Admin and Teacher endpoints strictly enforce backend role guards.")

    # TEST 2: Teacher Creates, Edits Paper Details & Edits MCQ Question
    print("\n[TEST 2] Testing Teacher Paper Edit & Question Edit...")
    subj = execute_query("SELECT subject_id FROM subjects LIMIT 1;", fetch='one')
    subject_id = subj['subject_id']

    tok = get_csrf(client, '/teacher/paper/create')
    client.post('/teacher/paper/create', data={
        'csrf_token': tok,
        'exam_title': 'TEST_PHASE3_DRAFT',
        'subject_id': subject_id,
        'duration_minutes': '30',
        'instructions': 'Initial instructions'
    }, follow_redirects=True)

    paper = execute_query("SELECT * FROM exams WHERE exam_title = 'TEST_PHASE3_DRAFT';", fetch='one')
    exam_id = paper['exam_id']

    tok = get_csrf(client, f'/teacher/paper/{exam_id}/questions')
    r_edit_info = client.post(f'/teacher/paper/{exam_id}/edit', data={
        'csrf_token': tok,
        'exam_title': 'TEST_PHASE3_UPDATED',
        'subject_id': subject_id,
        'duration_minutes': '40',
        'instructions': 'Updated instructions'
    }, follow_redirects=True)
    assert r_edit_info.status_code == 200
    paper = execute_query("SELECT * FROM exams WHERE exam_id = %s;", (exam_id,), fetch='one')
    assert paper['exam_title'] == 'TEST_PHASE3_UPDATED' and paper['duration_minutes'] == 40

    tok = get_csrf(client, f'/teacher/paper/{exam_id}/questions')
    client.post(f'/teacher/paper/{exam_id}/question/add', data={
        'csrf_token': tok,
        'question_text': 'Old question text?',
        'marks': '2.0',
        'option_1': 'Old A', 'option_2': 'Old B', 'option_3': 'Old C', 'option_4': 'Old D',
        'correct_option': '1'
    }, follow_redirects=True)

    q_id = execute_query("SELECT question_id FROM questions WHERE exam_id = %s;", (exam_id,), fetch='one')['question_id']

    tok = get_csrf(client, f'/teacher/paper/{exam_id}/question/{q_id}/edit')
    r_qedit = client.post(f'/teacher/paper/{exam_id}/question/{q_id}/edit', data={
        'csrf_token': tok,
        'question_text': 'Updated question text?',
        'marks': '5.0',
        'option_1': 'New A', 'option_2': 'New B', 'option_3': 'New C', 'option_4': 'New D',
        'correct_option': '3'
    }, follow_redirects=True)
    assert r_qedit.status_code == 200 and b'Question updated successfully' in r_qedit.data

    q_updated = execute_query("SELECT * FROM questions WHERE question_id = %s;", (q_id,), fetch='one')
    opts_updated = execute_query("SELECT * FROM options WHERE question_id = %s ORDER BY option_id ASC;", (q_id,), fetch='all')
    exam_updated = execute_query("SELECT * FROM exams WHERE exam_id = %s;", (exam_id,), fetch='one')
    assert q_updated['question_text'] == 'Updated question text?' and float(q_updated['marks']) == 5.0
    assert opts_updated[2]['option_text'] == 'New C' and opts_updated[2]['is_correct'] == 1
    assert float(exam_updated['total_marks']) == 5.0
    print("  ✅ Teacher paper info & MCQ editing + mark recalculation passed.")

    tok = get_csrf(client, f'/teacher/paper/{exam_id}/questions')
    client.post(f'/teacher/paper/{exam_id}/submit', data={'csrf_token': tok}, follow_redirects=True)
    r_tres = client.get('/teacher/results')
    assert r_tres.status_code == 200 and b'Student Performance' in r_tres.data
    client.get('/auth/logout', follow_redirects=True)

    # TEST 3: Admin Reviews, Rejects with Feedback -> Teacher Revises & Resubmits
    print("\n[TEST 3] Testing Admin Rejection with Mandatory Feedback & Teacher Resubmission...")
    login_as(client, 'admin', 'admin_123')

    assert client.get('/admin/review-papers?status=pending').status_code == 200
    r_detail = client.get(f'/admin/review-paper/{exam_id}')
    assert r_detail.status_code == 200 and b'Updated question text?' in r_detail.data

    tok = get_csrf(client, f'/admin/review-paper/{exam_id}')
    r_empty_fb = client.post(f'/admin/paper/{exam_id}/reject', data={'csrf_token': tok, 'admin_feedback': ''}, follow_redirects=True)
    assert b'provide clear feedback' in r_empty_fb.data

    tok = get_csrf(client, f'/admin/review-paper/{exam_id}')
    client.post(f'/admin/paper/{exam_id}/reject', data={'csrf_token': tok, 'admin_feedback': 'Please add 2 more MCQs.'}, follow_redirects=True)
    rej_row = execute_query("SELECT status, admin_feedback, is_datesheet_published FROM exams WHERE exam_id = %s;", (exam_id,), fetch='one')
    assert rej_row['status'] == 'rejected' and rej_row['admin_feedback'] == 'Please add 2 more MCQs.' and rej_row['is_datesheet_published'] == 0
    client.get('/auth/logout', follow_redirects=True)

    login_as(client, 'teacher', 'teacher_123')
    assert b'Please add 2 more MCQs.' in client.get('/teacher/dashboard').data
    tok = get_csrf(client, f'/teacher/paper/{exam_id}/questions')
    client.post(f'/teacher/paper/{exam_id}/submit', data={'csrf_token': tok}, follow_redirects=True)
    resub_row = execute_query("SELECT status, admin_feedback FROM exams WHERE exam_id = %s;", (exam_id,), fetch='one')
    assert resub_row['status'] == 'pending' and resub_row['admin_feedback'] is None
    client.get('/auth/logout', follow_redirects=True)
    print("  ✅ Rejection feedback, unlock, edit, and resubmission verified.")

    # TEST 4: Admin Approval & Separate Date Sheet Publication
    print("\n[TEST 4] Testing Admin Approval & Separate Date Sheet Scheduling/Publication...")
    login_as(client, 'admin', 'admin_123')

    tok = get_csrf(client, f'/admin/review-paper/{exam_id}')
    client.post(f'/admin/paper/{exam_id}/approve', data={'csrf_token': tok}, follow_redirects=True)
    app_row = execute_query("SELECT status, admin_id, is_datesheet_published FROM exams WHERE exam_id = %s;", (exam_id,), fetch='one')
    assert app_row['status'] == 'approved' and app_row['is_datesheet_published'] == 0

    tok = get_csrf(client, '/admin/datesheet')
    r_pub_nosched = client.post(f'/admin/datesheet/{exam_id}/toggle-publish', data={'csrf_token': tok}, follow_redirects=True)
    assert b'set both Start Time and End Time' in r_pub_nosched.data

    tok = get_csrf(client, '/admin/datesheet')
    r_sched = client.post(f'/admin/datesheet/{exam_id}/schedule', data={
        'csrf_token': tok,
        'start_time': '2026-12-10T10:00',
        'end_time': '2026-12-10T11:00',
        'duration_minutes': '45'
    }, follow_redirects=True)
    assert r_sched.status_code == 200 and b'Schedule updated' in r_sched.data

    tok = get_csrf(client, '/admin/datesheet')
    r_pub = client.post(f'/admin/datesheet/{exam_id}/toggle-publish', data={'csrf_token': tok}, follow_redirects=True)
    assert r_pub.status_code == 200 and b'PUBLISHED on the official Date Sheet' in r_pub.data
    assert execute_query("SELECT is_datesheet_published FROM exams WHERE exam_id = %s;", (exam_id,), fetch='one')['is_datesheet_published'] == 1
    print("  ✅ Separate Approval -> Scheduling -> Date Sheet Publication workflow passed.")

    # TEST 5: Admin Results Analytics & User Management
    print("\n[TEST 5] Testing Admin Results Analytics & User Management...")
    assert client.get('/admin/results').status_code == 200
    assert client.get('/admin/users').status_code == 200

    tok = get_csrf(client, '/admin/users')
    r_cu = client.post('/admin/users/create', data={
        'csrf_token': tok,
        'full_name': 'Prof Phase3 Test',
        'username': 'test_faculty_p3',
        'email': 'faculty_p3@college.edu',
        'role': 'teacher',
        'password': 'Password123'
    }, follow_redirects=True)
    assert r_cu.status_code == 200 and b'created successfully' in r_cu.data
    new_u = execute_query("SELECT * FROM users WHERE username = 'test_faculty_p3';", fetch='one')
    assert new_u is not None and new_u['role'] == 'teacher'

    tok = get_csrf(client, '/admin/users')
    client.post(f"/admin/users/{new_u['user_id']}/update-role", data={'csrf_token': tok, 'role': 'student'}, follow_redirects=True)
    assert execute_query("SELECT role FROM users WHERE user_id = %s;", (new_u['user_id'],), fetch='one')['role'] == 'student'

    tok = get_csrf(client, '/admin/users')
    client.post(f"/admin/users/{new_u['user_id']}/delete", data={'csrf_token': tok}, follow_redirects=True)
    assert execute_query("SELECT * FROM users WHERE user_id = %s;", (new_u['user_id'],), fetch='one') is None
    print("  ✅ Admin user provisioning, role update, and safe deletion passed.")

    tok = get_csrf(client, f'/admin/review-paper/{exam_id}')
    client.post(f'/admin/paper/{exam_id}/delete', data={'csrf_token': tok}, follow_redirects=True)
    assert execute_query("SELECT * FROM exams WHERE exam_id = %s;", (exam_id,), fetch='one') is None
    client.get('/auth/logout', follow_redirects=True)
    print("  ✅ Cleanup complete.")

    print("\n" + "=" * 72)
    print("🎉 ALL PHASE 3 GOVERNANCE & WORKFLOW TESTS PASSED PERFECTLY!")
    print("=" * 72)


if __name__ == '__main__':
    run_tests()
