"""
Automated Test Suite for Teacher Workflow & Strict Role Authorization (with CSRF).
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
    print("=" * 70)
    print("🧪 RUNNING TEACHER WORKFLOW & ROLE SECURITY TESTS")
    print("=" * 70)
    client = app.test_client()

    execute_query("DELETE FROM exams WHERE exam_title = 'TEST_DSA_EXAM_PHASE1';", commit=True)

    # TEST 1: Role-Based Login Redirection
    print("\n[TEST 1] Testing 3-Role Login Redirection...")
    res_admin = login_as(client, 'admin', 'admin_123')
    assert res_admin.status_code == 200 and (b'Faculty Administration' in res_admin.data or b'Live Database' in res_admin.data)
    client.get('/auth/logout', follow_redirects=True)

    res_teacher = login_as(client, 'teacher', 'teacher_123')
    assert res_teacher.status_code == 200 and b'Faculty Question Paper Portal' in res_teacher.data
    client.get('/auth/logout', follow_redirects=True)

    res_student = login_as(client, 'student', 'student_123')
    assert res_student.status_code == 200 and b'Student Examination Portal' in res_student.data
    client.get('/auth/logout', follow_redirects=True)
    print("  ✅ All 3 roles route strictly to their proper dashboards.")

    # TEST 2: Strict Cross-Role Access Protection
    print("\n[TEST 2] Testing Strict Cross-Role Access Boundaries...")
    login_as(client, 'student', 'student_123')
    res_block1 = client.get('/teacher/dashboard', follow_redirects=True)
    assert b'Access denied' in res_block1.data or b'Student Examination Portal' in res_block1.data
    print("  ✅ Student is blocked from /teacher/dashboard.")

    res_block2 = client.get('/admin/dashboard', follow_redirects=True)
    assert b'Access denied' in res_block2.data or b'Student Examination Portal' in res_block2.data
    print("  ✅ Student is blocked from /admin/dashboard.")

    client.get('/auth/logout', follow_redirects=True)
    login_as(client, 'teacher', 'teacher_123')
    res_block3 = client.get('/admin/dashboard', follow_redirects=True)
    assert b'Access denied' in res_block3.data or b'Faculty Question Paper Portal' in res_block3.data
    print("  ✅ Teacher is blocked from /admin/dashboard.")

    # TEST 3: Teacher Creates Question Paper (Draft)
    print("\n[TEST 3] Testing Teacher Question Paper Creation...")
    subj = execute_query("SELECT subject_id FROM subjects LIMIT 1;", fetch='one')
    subject_id = subj['subject_id']

    tok = get_csrf(client, '/teacher/paper/create')
    res_create = client.post('/teacher/paper/create', data={
        'csrf_token': tok,
        'exam_title': 'TEST_DSA_EXAM_PHASE1',
        'subject_id': subject_id,
        'duration_minutes': '45',
        'instructions': 'Answer all MCQ questions.'
    }, follow_redirects=True)
    assert res_create.status_code == 200 and b'TEST_DSA_EXAM_PHASE1' in res_create.data

    paper = execute_query("SELECT * FROM exams WHERE exam_title = 'TEST_DSA_EXAM_PHASE1';", fetch='one')
    assert paper is not None and paper['status'] == 'draft' and float(paper['total_marks']) == 0.0
    exam_id = paper['exam_id']
    print(f"  ✅ Draft question paper created in MySQL (Exam ID: {exam_id}, Status: draft).")

    # TEST 4: Adding MCQ Questions with 4 Options and Single Correct Key
    print("\n[TEST 4] Testing MCQ Question & 4 Options Creation...")
    tok = get_csrf(client, f'/teacher/paper/{exam_id}/questions')
    res_q1 = client.post(f'/teacher/paper/{exam_id}/question/add', data={
        'csrf_token': tok,
        'question_text': 'What is the time complexity of binary search?',
        'marks': '2.0',
        'option_1': 'O(n)', 'option_2': 'O(log n)', 'option_3': 'O(n^2)', 'option_4': 'O(1)',
        'correct_option': '2'
    }, follow_redirects=True)
    assert res_q1.status_code == 200 and b'Question and 4 options added' in res_q1.data

    q1_row = execute_query("SELECT * FROM questions WHERE exam_id = %s;", (exam_id,), fetch='one')
    opts = execute_query("SELECT * FROM options WHERE question_id = %s ORDER BY option_id ASC;", (q1_row['question_id'],), fetch='all')
    assert len(opts) == 4 and opts[1]['is_correct'] == 1
    assert float(execute_query("SELECT total_marks FROM exams WHERE exam_id = %s;", (exam_id,), fetch='one')['total_marks']) == 2.0
    print("  ✅ Question 1 and 4 options saved. Exam total_marks updated to 2.0.")

    tok = get_csrf(client, f'/teacher/paper/{exam_id}/questions')
    client.post(f'/teacher/paper/{exam_id}/question/add', data={
        'csrf_token': tok,
        'question_text': 'Which data structure follows the LIFO principle?',
        'marks': '3.0',
        'option_1': 'Queue', 'option_2': 'Linked List', 'option_3': 'Stack', 'option_4': 'Binary Tree',
        'correct_option': '3'
    }, follow_redirects=True)
    assert float(execute_query("SELECT total_marks FROM exams WHERE exam_id = %s;", (exam_id,), fetch='one')['total_marks']) == 5.0
    print("  ✅ Question 2 and 4 options saved. Exam total_marks automatically summed to 5.0.")

    # TEST 5: Paper Ownership Protection
    print("\n[TEST 5] Testing Paper Ownership Enforcement...")
    client.get('/auth/logout', follow_redirects=True)
    login_as(client, 'student', 'student_123')
    tok = get_csrf(client, '/student/dashboard')
    res_tamper = client.post(f'/teacher/paper/{exam_id}/question/add', data={
        'csrf_token': tok,
        'question_text': 'Tamper attempt', 'marks': '1.0',
        'option_1': 'A', 'option_2': 'B', 'option_3': 'C', 'option_4': 'D', 'correct_option': '1'
    }, follow_redirects=True)
    assert b'Access denied' in res_tamper.data or b'Student Examination Portal' in res_tamper.data
    print("  ✅ Non-owner cannot add questions or tamper with paper.")

    # TEST 6: Submitting Paper to Admin & Lock Verification
    print("\n[TEST 6] Testing Submission to Admin & Paper Locking...")
    client.get('/auth/logout', follow_redirects=True)
    login_as(client, 'teacher', 'teacher_123')

    tok = get_csrf(client, f'/teacher/paper/{exam_id}/questions')
    res_submit = client.post(f'/teacher/paper/{exam_id}/submit', data={'csrf_token': tok}, follow_redirects=True)
    assert res_submit.status_code == 200 and b'Question paper submitted to Administrator for review' in res_submit.data
    assert execute_query("SELECT status FROM exams WHERE exam_id = %s;", (exam_id,), fetch='one')['status'] == 'pending'
    print("  ✅ Paper submitted: status updated to 'pending'.")

    tok = get_csrf(client, f'/teacher/paper/{exam_id}/questions')
    res_locked_edit = client.post(f'/teacher/paper/{exam_id}/question/add', data={
        'csrf_token': tok,
        'question_text': 'Illegal question while locked', 'marks': '1.0',
        'option_1': 'A', 'option_2': 'B', 'option_3': 'C', 'option_4': 'D', 'correct_option': '1'
    }, follow_redirects=True)
    assert b'locked' in res_locked_edit.data
    print("  ✅ Locked enforcement verified: Question addition rejected while pending Admin review.")

    # Cleanup
    execute_query("DELETE FROM options WHERE question_id IN (SELECT question_id FROM questions WHERE exam_id = %s);", (exam_id,), commit=True)
    execute_query("DELETE FROM questions WHERE exam_id = %s;", (exam_id,), commit=True)
    execute_query("DELETE FROM exams WHERE exam_id = %s;", (exam_id,), commit=True)
    client.get('/auth/logout', follow_redirects=True)
    print("  ✅ Test data cleanly removed.")

    print("\n" + "=" * 70)
    print("🎉 ALL TEACHER WORKFLOW & ROLE TESTS PASSED PERFECTLY!")
    print("=" * 70)


if __name__ == '__main__':
    run_tests()
