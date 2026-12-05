"""
Phase 5 Security Hardening & Configuration Verification Suite.
Tests:
1. Database connectivity & schema integrity (all 8 tables).
2. .gitignore protection & zero credential exposure in login UI / README.
3. All 3 demo accounts login & logout (admin_123, teacher_123, student_123).
4. Flask-WTF CSRF protection on POST, PUT, PATCH, DELETE & AJAX JSON routes.
5. Unauthenticated & cross-role authorization boundaries.
6. HTTP security headers & sanitized /api/status endpoint.
"""
import os
import re
from app import app
from utils.database import test_db_connection, execute_query


def get_csrf(client, path='/auth/login'):
    r = client.get(path)
    m = re.search(r'<meta name="csrf-token" content="([^"]+)"', r.data.decode('utf-8'))
    assert m, f"CSRF token missing on {path}"
    return m.group(1)


def run_tests():
    print("=" * 74)
    print("🔐 RUNNING PHASE 5 SECURITY HARDENING & CONFIG TEST SUITE")
    print("=" * 74)

    # 1. Database Connectivity & Tables Check
    print("\n[TEST 1] Checking MySQL Connectivity & 8-Table Schema...")
    ok, msg = test_db_connection()
    assert ok, f"DB connection failed: {msg}"
    tables = [list(t.values())[0] for t in execute_query("SHOW TABLES;", fetch='all')]
    expected = {'users', 'subjects', 'exams', 'questions', 'options', 'exam_attempts', 'student_answers', 'results'}
    assert expected.issubset(set(tables)), f"Missing tables: {expected - set(tables)}"
    print("  ✅ MySQL connected and all 8 expected tables verified.")

    # 2. .gitignore & Credential Exposure Check
    print("\n[TEST 2] Checking .gitignore & Zero Credential Exposure...")
    gitignore = open('.gitignore', encoding='utf-8').read()
    assert '.env' in gitignore and '.env.*' in gitignore
    readme = open('README.md', encoding='utf-8').read()
    for secret in ['admin_123', 'teacher_123', 'student_123', 'admin123']:
        assert secret not in readme, f"Password '{secret}' exposed in README.md!"

    client = app.test_client()
    login_html = client.get('/auth/login').data.decode('utf-8')
    for secret in ['admin_123', 'teacher_123', 'student_123', 'admin123']:
        assert secret not in login_html, f"Default credential '{secret}' exposed on login page!"
    print("  ✅ .gitignore protects .env; zero credentials exposed in login UI or README.")

    # 3. Demo Accounts Login & Logout (admin, teacher, student)
    print("\n[TEST 3] Testing All 3 Demo Accounts Login & Logout...")
    demo_accounts = [
        ('admin', 'admin_123', b'Faculty Administration Console'),
        ('teacher', 'teacher_123', b'Faculty Question Paper Portal'),
        ('student', 'student_123', b'Student Examination Portal'),
    ]
    for uname, pwd, marker in demo_accounts:
        tok = get_csrf(client, '/auth/login')
        res = client.post('/auth/login', data={'csrf_token': tok, 'username': uname, 'password': pwd}, follow_redirects=True)
        assert res.status_code == 200 and marker in res.data, f"Login failed for {uname}"
        out = client.get('/auth/logout', follow_redirects=True)
        assert out.status_code == 200 and b'logged out' in out.data
        print(f"  ✅ '{uname}' login & logout verified.")

    # 4. CSRF Protection Enforcement
    print("\n[TEST 4] Testing Flask-WTF CSRF Protection on POST, PUT, PATCH, DELETE & AJAX...")
    # Unauthenticated POST without CSRF token -> 400
    r_no_csrf = client.post('/auth/login', data={'username': 'admin', 'password': 'admin_123'})
    assert r_no_csrf.status_code == 400, f"Expected 400 without CSRF, got {r_no_csrf.status_code}"

    # Invalid CSRF token -> 400
    r_bad_csrf = client.post('/auth/register', data={'csrf_token': 'invalid-token-123', 'username': 'x'})
    assert r_bad_csrf.status_code == 400

    # Verify CSRFProtect covers POST, PUT, PATCH, DELETE
    assert set(['POST', 'PUT', 'PATCH', 'DELETE']).issubset(set(app.config.get('WTF_CSRF_METHODS', [])))

    # PUT / PATCH / DELETE rejected cleanly (405 Method Not Allowed or 400 CSRF)
    for method in ['put', 'patch', 'delete']:
        r_m = getattr(client, method)('/auth/login')
        assert r_m.status_code in (400, 405), f"Unexpected status for {method.upper()}: {r_m.status_code}"

    # Authenticated AJAX POST without X-CSRFToken -> 400 JSON
    tok = get_csrf(client, '/auth/login')
    client.post('/auth/login', data={'csrf_token': tok, 'username': 'student', 'password': 'student_123'}, follow_redirects=True)
    r_ajax_no_csrf = client.post('/exams/1/save-answer', json={'question_id': 1, 'selected_option_id': 1})
    assert r_ajax_no_csrf.status_code == 400 and r_ajax_no_csrf.get_json()['success'] is False
    client.get('/auth/logout', follow_redirects=True)
    print("  ✅ CSRF protection blocks missing/invalid tokens on forms, AJAX JSON, PUT, PATCH, DELETE.")

    # 5. Unauthenticated & Cross-Role Authorization Boundaries
    print("\n[TEST 5] Testing Unauthenticated & Cross-Role Access Protection...")
    protected_urls = [
        '/admin/dashboard', '/admin/review-papers', '/admin/datesheet', '/admin/users', '/admin/results',
        '/teacher/dashboard', '/teacher/paper/create', '/teacher/results',
        '/student/dashboard', '/student/datesheet', '/student/profile',
        '/exams/1/instructions', '/exams/1/take', '/results/1'
    ]
    for url in protected_urls:
        r = client.get(url, follow_redirects=False)
        assert r.status_code == 302 and '/auth/login' in r.headers.get('Location', ''), f"Unauthenticated access allowed on {url}"

    # Admin blocked from Teacher-only and Student-only endpoints
    tok = get_csrf(client, '/auth/login')
    client.post('/auth/login', data={'csrf_token': tok, 'username': 'admin', 'password': 'admin_123'}, follow_redirects=True)
    assert b'Faculty/Teacher privileges are required' in client.get('/teacher/dashboard', follow_redirects=True).data
    assert b'Candidate examination area' in client.get('/student/dashboard', follow_redirects=True).data
    client.get('/auth/logout', follow_redirects=True)

    # Teacher blocked from Admin-only and Student-only endpoints
    tok = get_csrf(client, '/auth/login')
    client.post('/auth/login', data={'csrf_token': tok, 'username': 'teacher', 'password': 'teacher_123'}, follow_redirects=True)
    assert b'Administrator privileges are required' in client.get('/admin/users', follow_redirects=True).data
    assert b'Candidate examination area' in client.get('/student/dashboard', follow_redirects=True).data
    client.get('/auth/logout', follow_redirects=True)
    print("  ✅ All unauthenticated and cross-role boundaries strictly enforced.")

    # 6. HTTP Security Headers & Sanitized /api/status
    print("\n[TEST 6] Checking Security Headers & /api/status...")
    r_home = client.get('/')
    assert r_home.headers.get('X-Content-Type-Options') == 'nosniff'
    assert r_home.headers.get('X-Frame-Options') == 'SAMEORIGIN'
    assert r_home.headers.get('Referrer-Policy') == 'strict-origin-when-cross-origin'

    r_api = client.get('/api/status')
    assert r_api.status_code == 200
    api_data = r_api.get_json()
    assert api_data['database_connected'] is True and api_data['app_name'] == 'NexGen'
    assert 'root' not in str(api_data) and 'localhost' not in str(api_data)
    print("  ✅ Security headers and sanitized health endpoint verified.")

    print("\n" + "=" * 74)
    print("🎉 ALL PHASE 5 SECURITY HARDENING TESTS PASSED PERFECTLY!")
    print("=" * 74)


if __name__ == '__main__':
    run_tests()
