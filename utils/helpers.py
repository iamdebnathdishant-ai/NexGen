"""
Helper functions, strict role decorators, session validation, and calculation utilities.
Provides backend authorization checks for students, teachers, and administrators.
"""
from collections import defaultdict
from functools import wraps
from flask import session, redirect, url_for, flash, request, current_app
from utils.database import execute_query


def _validate_active_session():
    """
    Verify the session user_id still exists in MySQL and keep role synced.
    Returns the user's current role if valid, else None (after clearing invalid session).
    """
    user_id = session.get('user_id')
    if not user_id:
        return None
    try:
        user = execute_query(
            "SELECT user_id, username, full_name, email, role FROM users WHERE user_id = %s LIMIT 1;",
            (user_id,),
            fetch='one'
        )
        if not user:
            session.clear()
            return None
        # Keep session identity synchronized with database
        session['role'] = user['role']
        session['username'] = user['username']
        session['full_name'] = user['full_name']
        session['email'] = user['email']
        return user['role']
    except Exception:
        return session.get('role')


def log_and_safe_message(exc, fallback_message):
    """Log full server exception internally and return a safe user-facing message."""
    try:
        current_app.logger.error(f"{fallback_message} | {type(exc).__name__}: {exc}")
    except Exception:
        print(f"[Server Error] {fallback_message}: {type(exc).__name__}")
    if isinstance(exc, ConnectionError):
        return "Service is temporarily unable to reach the database. Please try again in a moment."
    return fallback_message


def group_options_by_question(exam_id, include_correct=False):
    """
    Fetch all options for an exam in a single query and group by question_id.
    Eliminates N+1 option queries while isolating is_correct when include_correct is False.
    """
    cols = "o.option_id, o.question_id, o.option_text, o.is_correct" if include_correct else "o.option_id, o.question_id, o.option_text"
    rows = execute_query(
        f"""
        SELECT {cols}
        FROM options o
        JOIN questions q ON o.question_id = q.question_id
        WHERE q.exam_id = %s
        ORDER BY o.option_id ASC;
        """,
        (exam_id,),
        fetch='all'
    ) or []
    grouped = defaultdict(list)
    for row in rows:
        grouped[row['question_id']].append(row)
    return grouped


def login_required(f):
    """Ensure the user is logged into the system with a valid session."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        role = _validate_active_session()
        if not role:
            flash("Please sign in to access this page.", "warning")
            return redirect(url_for('auth.login', next=request.path))
        return f(*args, **kwargs)
    return decorated_function


def admin_required(f):
    """Strictly ensure the current user has the 'admin' role."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        role = _validate_active_session()
        if not role:
            flash("Please sign in with administrator credentials.", "warning")
            return redirect(url_for('auth.login', next=request.path))

        if role != 'admin':
            flash("Access denied. Administrator privileges are required to view that page.", "danger")
            if role == 'teacher':
                return redirect(url_for('teacher.dashboard'))
            return redirect(url_for('student.dashboard'))

        return f(*args, **kwargs)
    return decorated_function


def teacher_required(f):
    """Strictly ensure the current user has the 'teacher' role."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        role = _validate_active_session()
        if not role:
            flash("Please sign in with teacher credentials.", "warning")
            return redirect(url_for('auth.login', next=request.path))

        if role != 'teacher':
            flash("Access denied. Faculty/Teacher privileges are required for this section.", "danger")
            if role == 'admin':
                return redirect(url_for('admin.dashboard'))
            return redirect(url_for('student.dashboard'))

        return f(*args, **kwargs)
    return decorated_function


def student_required(f):
    """Strictly ensure the current user has the 'student' role."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        role = _validate_active_session()
        if not role:
            flash("Please sign in to access your student portal.", "warning")
            return redirect(url_for('auth.login', next=request.path))

        if role != 'student':
            flash("Candidate examination area. Faculty members are redirected to their portal.", "info")
            if role == 'admin':
                return redirect(url_for('admin.dashboard'))
            return redirect(url_for('teacher.dashboard'))

        return f(*args, **kwargs)
    return decorated_function


def calculate_percentage(obtained, total):
    """Calculate percentage safely rounded to 2 decimal places."""
    try:
        if not total or float(total) <= 0:
            return 0.0
        return round((float(obtained) / float(total)) * 100, 2)
    except (ValueError, TypeError, ZeroDivisionError):
        return 0.0
