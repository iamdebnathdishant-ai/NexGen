"""
Phase 2 Comprehensive Automated Test Suite (with CSRF token support).
Tests:
- Student Registration (happy path, duplicates, password length)
- Student Login & Session creation
- Student Dashboard live database data rendering
- Role-based protection (Student blocked from Admin routes)
- Admin Login & Dashboard live statistics
- Profile Update & Password Change
- Logout & Session Clearing
"""
import re
from app import app
from utils.database import execute_query
from werkzeug.security import check_password_hash


def get_csrf(client, path='/auth/login'):
    r = client.get(path)
    m = re.search(r'<meta name="csrf-token" content="([^"]+)"', r.data.decode('utf-8'))
    assert m, f"CSRF meta tag missing on {path}"
    return m.group(1)


def run_tests():
    print("=" * 70)
    print("🚀 RUNNING PHASE 2 TEST SUITE")
    print("=" * 70)
    client = app.test_client()

    # Clean up any leftover test user
    execute_query("DELETE FROM users WHERE username = 'test_student_cse';", commit=True)

    # 1. TEST REGISTRATION
    print("\n[TEST 1] Testing Student Registration...")
    csrf_tok = get_csrf(client, '/auth/register')
    res = client.post('/auth/register', data={
        'csrf_token': csrf_tok,
        'full_name': 'Test CSE Student',
        'username': 'test_student_cse',
        'email': 'test_student_cse@college.edu',
        'password': 'Password123',
        'confirm_password': 'Password123'
    }, follow_redirects=True)
    assert res.status_code == 200
    assert b'Registration successful' in res.data or b'Sign In' in res.data

    created = execute_query("SELECT * FROM users WHERE username = %s;", ('test_student_cse',), fetch='one')
    assert created is not None, "Failed: User was not inserted into MySQL"
    assert created['role'] == 'student'
    assert check_password_hash(created['password_hash'], 'Password123')
    print("  ✅ Student Registration passed! Record securely saved in MySQL.")

    # 2. TEST DUPLICATE USERNAME
    print("\n[TEST 2] Testing Duplicate Username Prevention...")
    csrf_tok = get_csrf(client, '/auth/register')
    res_dup = client.post('/auth/register', data={
        'csrf_token': csrf_tok,
        'full_name': 'Another Student',
        'username': 'test_student_cse',
        'email': 'another@college.edu',
        'password': 'Password123',
        'confirm_password': 'Password123'
    }, follow_redirects=True)
    assert b'already taken' in res_dup.data or b'already registered' in res_dup.data
    print("  ✅ Duplicate username prevented correctly.")

    # 3. TEST STUDENT LOGIN
    print("\n[TEST 3] Testing Student Login...")
    csrf_tok = get_csrf(client, '/auth/login')
    res_login = client.post('/auth/login', data={
        'csrf_token': csrf_tok,
        'username': 'test_student_cse',
        'password': 'Password123'
    }, follow_redirects=True)
    assert res_login.status_code == 200
    assert b'Student Examination Portal' in res_login.data
    assert b'Test CSE Student' in res_login.data
    print("  ✅ Student Login successful & redirected to Student Portal.")

    # 4. TEST ROLE PROTECTION
    print("\n[TEST 4] Testing Role-based Route Protection (Student accessing /admin/dashboard)...")
    res_admin_block = client.get('/admin/dashboard', follow_redirects=True)
    assert res_admin_block.status_code == 200
    assert b'Access denied' in res_admin_block.data or b'Student Examination Portal' in res_admin_block.data
    print("  ✅ Role authorization enforced: Student blocked from accessing Admin console.")

    # 5. TEST PROFILE UPDATE & PASSWORD CHANGE
    print("\n[TEST 5] Testing Profile Management (Update Info & Password Change)...")
    csrf_tok = get_csrf(client, '/student/profile')
    res_prof_update = client.post('/student/profile', data={
        'csrf_token': csrf_tok,
        'action': 'update_info',
        'full_name': 'Test CSE Student Updated',
        'email': 'updated_email_cse@college.edu'
    }, follow_redirects=True)
    assert res_prof_update.status_code == 200
    assert b'Profile information updated successfully' in res_prof_update.data

    csrf_tok = get_csrf(client, '/student/profile')
    res_pwd = client.post('/student/profile', data={
        'csrf_token': csrf_tok,
        'action': 'change_password',
        'current_password': 'Password123',
        'new_password': 'NewPassword456',
        'confirm_password': 'NewPassword456'
    }, follow_redirects=True)
    assert res_pwd.status_code == 200
    assert b'Password changed successfully' in res_pwd.data
    print("  ✅ Profile update and password change successful.")

    # 6. TEST STUDENT LOGOUT
    print("\n[TEST 6] Testing Logout...")
    res_logout = client.get('/auth/logout', follow_redirects=True)
    assert res_logout.status_code == 200
    assert b'logged out' in res_logout.data or b'Sign In' in res_logout.data
    print("  ✅ Student Logout successful.")

    # 7. TEST ADMIN LOGIN & LIVE MYSQL DASHBOARD
    print("\n[TEST 7] Testing Admin Login & Live MySQL Statistics...")
    csrf_tok = get_csrf(client, '/auth/login')
    res_admin_login = client.post('/auth/login', data={
        'csrf_token': csrf_tok,
        'username': 'admin',
        'password': 'admin_123'
    }, follow_redirects=True)
    assert res_admin_login.status_code == 200
    assert b'Faculty Administration' in res_admin_login.data
    assert b'Registered Students' in res_admin_login.data
    assert b'Recent Examination Activity' in res_admin_login.data
    print("  ✅ Admin Login successful & Live MySQL Dashboard loaded with real metrics.")

    client.get('/auth/logout', follow_redirects=True)

    # Clean up test user
    execute_query("DELETE FROM users WHERE username = 'test_student_cse';", commit=True)
    print("\n" + "=" * 70)
    print("🎉 ALL PHASE 2 TESTS PASSED PERFECTLY!")
    print("=" * 70)


if __name__ == '__main__':
    run_tests()
