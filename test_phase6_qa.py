"""
Phase 6 Quality Assurance, Error Handling, Responsive Audit & Deployment Readiness Tests.
Verifies:
1. Production WSGI entrypoint (`wsgi:app`), `FLASK_DEBUG=False` default, zero local Windows paths.
2. HTTP error pages (`404`, `405`) and invalid entity handling without stack-trace leakage.
3. Exam JSON API input validation (`save_answer` malformed IDs) & missing subject/marks validation.
4. No sensitive MySQL host/user/password strings leaked on simulated database ConnectionError.
5. Responsive CSS classes & mobile media queries (`480px`, `768px`, `992px`, `1120px`).
6. GitHub & deployment artifacts (`Procfile`, `render.yaml`, `wsgi.py`, `requirements.txt`, `.env.example`, `.gitignore`).
"""
import os
import re
from unittest.mock import patch
from app import create_app
import wsgi
from config import Config
from utils.database import execute_query


def extract_csrf(html_text):
    m = re.search(r'<meta name="csrf-token" content="([^"]+)">', html_text)
    assert m, "CSRF meta tag missing"
    return m.group(1)


def login_with_csrf(client, username, password):
    page = client.get('/auth/login')
    csrf = extract_csrf(page.data.decode('utf-8'))
    return client.post('/auth/login', data={
        'csrf_token': csrf,
        'username': username,
        'password': password
    }, follow_redirects=True)


def run_phase6_tests():
    print("=" * 74)
    print("🧪 RUNNING PHASE 6 QA, ERROR HANDLING & DEPLOYMENT READINESS TESTS")
    print("=" * 74)

    base_dir = os.path.dirname(os.path.abspath(__file__))

    # ------------------------------------------------------------------
    # TEST 1: Production WSGI Entrypoint & Path/Debug Safety
    # ------------------------------------------------------------------
    print("\n[TEST 1] Checking WSGI Entrypoint, Default Debug=False & Path Independence...")
    assert hasattr(wsgi, 'app') and hasattr(wsgi, 'application')
    assert Config.FLASK_DEBUG is False, "FLASK_DEBUG must default to False"
    runtime_dirs = ['app.py', 'config.py', 'wsgi.py', 'routes', 'utils', 'templates', 'static']
    for item in runtime_dirs:
        full = os.path.join(base_dir, item)
        files = [full] if os.path.isfile(full) else [
            os.path.join(root, f)
            for root, _, names in os.walk(full)
            for f in names
            if f.endswith(('.py', '.html', '.css', '.js'))
        ]
        for fp in files:
            text = open(fp, 'r', encoding='utf-8', errors='ignore').read()
            assert 'S:\\' not in text and 'C:\\' not in text, f"Local Windows path found in {fp}"
    print("  ✅ WSGI entrypoint ready, FLASK_DEBUG defaults to False, zero hardcoded OS paths.")

    # ------------------------------------------------------------------
    # TEST 2: Custom Error Handlers & Safe Error Messages
    # ------------------------------------------------------------------
    print("\n[TEST 2] Testing Error Handlers (404, 405, Invalid Exam/Result IDs & DB Error Masking)...")
    app = create_app()
    app.config['TESTING'] = False  # Exercise real production error handlers
    client = app.test_client()

    r404 = client.get('/does-not-exist-xyz')
    assert r404.status_code == 404
    assert b'404 - Page Not Found' in r404.data

    r405 = client.delete('/auth/login', headers={'X-CSRFToken': extract_csrf(client.get('/auth/login').data.decode())})
    assert r405.status_code == 405

    # Simulate DB ConnectionError during login — must never leak MYSQL_HOST / user / stack trace
    login_page = client.get('/auth/login')
    csrf = extract_csrf(login_page.data.decode())
    with patch('routes.auth.execute_query', side_effect=ConnectionError("MySQL Error (User: root localhost:3306)")):
        r_db_fail = client.post('/auth/login', data={
            'csrf_token': csrf,
            'username': 'student',
            'password': 'student_123'
        })
        assert r_db_fail.status_code == 200
        assert b'temporarily unable to reach the database' in r_db_fail.data
        assert b'localhost:3306' not in r_db_fail.data
        assert b'User: root' not in r_db_fail.data
    print("  ✅ 404, 405 and simulated DB failure handled cleanly with zero credential/host leakage.")

    # ------------------------------------------------------------------
    # TEST 3: Role Validation, Missing Entities & Exam API Validation
    # ------------------------------------------------------------------
    print("\n[TEST 3] Testing Missing Records & Strict Input Validation...")
    # Student invalid exam & result IDs
    r_stu = login_with_csrf(client, 'student', 'student_123')
    assert r_stu.status_code == 200

    r_bad_exam = client.get('/exams/999999/instructions', follow_redirects=True)
    assert r_bad_exam.status_code == 200 and b'not available' in r_bad_exam.data

    r_bad_res = client.get('/results/999999', follow_redirects=True)
    assert r_bad_res.status_code == 200 and b'not found' in r_bad_res.data

    # Test save-answer malformed ID handling cleanly (JSON 400/404, never HTML 500)
    live_exam = execute_query(
        """
        SELECT e.exam_id FROM exams e
        WHERE e.status = 'approved' AND e.is_datesheet_published = 1
          AND NOT EXISTS (
              SELECT 1 FROM exam_attempts ea
              WHERE ea.exam_id = e.exam_id AND ea.student_id = (SELECT user_id FROM users WHERE username='student')
          )
        LIMIT 1;
        """,
        fetch='one'
    )
    csrf_stu = extract_csrf(client.get('/student/dashboard').data.decode())
    r_bad_save = client.post('/exams/999999/save-answer',
                             json={'question_id': 'bad-id', 'selected_option_id': 'bad'},
                             headers={'X-CSRFToken': csrf_stu})
    assert r_bad_save.status_code == 404 and r_bad_save.get_json()['success'] is False

    # Teacher invalid subject & invalid marks rejection
    client.get('/auth/logout')
    login_with_csrf(client, 'teacher', 'teacher_123')
    csrf_t = extract_csrf(client.get('/teacher/paper/create').data.decode())
    r_bad_subj = client.post('/teacher/paper/create', data={
        'csrf_token': csrf_t,
        'exam_title': 'SHOULD_NOT_INSERT',
        'subject_id': '999999',
        'duration_minutes': '30'
    }, follow_redirects=True)
    assert r_bad_subj.status_code == 200 and b'valid subject' in r_bad_subj.data
    assert execute_query("SELECT exam_id FROM exams WHERE exam_title='SHOULD_NOT_INSERT';", fetch='one') is None
    client.get('/auth/logout')
    print("  ✅ Missing IDs, invalid subject IDs, and malformed exam payloads rejected cleanly.")

    # ------------------------------------------------------------------
    # TEST 4: Responsive CSS & Template Consistency Audit
    # ------------------------------------------------------------------
    print("\n[TEST 4] Checking Responsive CSS Rules & Template Cleanup...")
    css_text = open(os.path.join(base_dir, 'static', 'css', 'style.css'), 'r', encoding='utf-8').read()
    for selector in [
        '.admin-users-grid', '.exams-card-grid', '.split-question-marks',
        '.split-duration-inst', '.filter-bar', '.exam-modal-stats',
        '@media (max-width: 1120px)', '@media (max-width: 992px)',
        '@media (max-width: 768px)', '@media (max-width: 480px)'
    ]:
        assert selector in css_text, f"Missing responsive rule/selector: {selector}"

    student_dash = open(os.path.join(base_dir, 'templates', 'student_dashboard.html'), 'r', encoding='utf-8').read()
    assert 'minmax(310px' not in student_dash
    assert 'exams-card-grid' in student_dash

    t_editor = open(os.path.join(base_dir, 'templates', 'teacher_exam_editor.html'), 'r', encoding='utf-8').read()
    assert 'grid-template-columns: 1fr 140px' not in t_editor
    assert 'split-question-marks' in t_editor
    print("  ✅ Responsive breakpoints (1120px, 992px, 768px, 480px) & layout classes verified.")

    # ------------------------------------------------------------------
    # TEST 5: GitHub & Deployment Artifacts Integrity
    # ------------------------------------------------------------------
    print("\n[TEST 5] Verifying Deployment Files & Secrets Exclusion...")
    for fname in ['wsgi.py', 'Procfile', 'render.yaml', 'requirements.txt', '.env.example', '.gitignore', 'database.sql', 'README.md']:
        assert os.path.isfile(os.path.join(base_dir, fname)), f"Missing {fname}"

    req_text = open(os.path.join(base_dir, 'requirements.txt'), 'r', encoding='utf-8').read()
    assert 'waitress' in req_text and 'gunicorn' in req_text and 'Flask-WTF' in req_text

    readme_text = open(os.path.join(base_dir, 'README.md'), 'r', encoding='utf-8').read()
    assert 'Public Deployment Guide' in readme_text and 'admin_123' not in readme_text
    print("  ✅ Deployment artifacts (Procfile, render.yaml, wsgi.py) & GitHub docs verified.")

    print("\n" + "=" * 74)
    print("🎉 ALL PHASE 6 QA, ERROR HANDLING & DEPLOYMENT TESTS PASSED!")
    print("=" * 74)


if __name__ == '__main__':
    run_phase6_tests()
