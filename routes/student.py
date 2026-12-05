"""
Student Portal, Official Date Sheet, and Profile Management Routes.
Loads approved & published examinations, upcoming/active/completed counts,
official examination date sheet, results history, and profile updates.
"""
import re
from datetime import datetime
from flask import Blueprint, render_template, request, session, redirect, url_for, flash
from werkzeug.security import generate_password_hash, check_password_hash
from utils.helpers import login_required, student_required, log_and_safe_message
from utils.database import execute_query

student_bp = Blueprint('student', __name__, url_prefix='/student')


def _classify_exam_for_student(exam, now_dt):
    """Determine live availability state for an approved & published exam."""
    attempt_status = exam.get('my_attempt_status')
    if attempt_status in ('submitted', 'auto_submitted'):
        return 'completed'
    if attempt_status == 'in_progress':
        # Check if window already passed
        if exam.get('end_time') and now_dt > exam['end_time']:
            return 'in_progress_expired'
        return 'in_progress'

    start_time = exam.get('start_time')
    end_time = exam.get('end_time')

    if start_time and now_dt < start_time:
        return 'upcoming'
    if end_time and now_dt > end_time:
        return 'closed'
    return 'active'


@student_bp.route('/dashboard')
@student_required
def dashboard():
    student_id = session.get('user_id')
    now_dt = datetime.now()
    try:
        # 1. Performance Overview from real MySQL records
        perf = execute_query(
            """
            SELECT 
                COUNT(DISTINCT ea.attempt_id) AS total_attempts,
                SUM(CASE WHEN ea.status IN ('submitted', 'auto_submitted') THEN 1 ELSE 0 END) AS completed_exams,
                SUM(CASE WHEN r.result_status = 'pass' THEN 1 ELSE 0 END) AS passed_exams,
                AVG(r.percentage) AS avg_percentage
            FROM exam_attempts ea
            LEFT JOIN results r ON ea.attempt_id = r.attempt_id
            WHERE ea.student_id = %s;
            """,
            (student_id,),
            fetch='one'
        )

        # 2. Strictly Approved & Published Examinations ONLY
        published_exams = execute_query(
            """
            SELECT e.*, s.subject_name, s.subject_code,
                   (SELECT COUNT(*) FROM questions q WHERE q.exam_id = e.exam_id) AS question_count,
                   (SELECT ea.status FROM exam_attempts ea WHERE ea.exam_id = e.exam_id AND ea.student_id = %s LIMIT 1) AS my_attempt_status,
                   (SELECT ea.attempt_id FROM exam_attempts ea WHERE ea.exam_id = e.exam_id AND ea.student_id = %s LIMIT 1) AS my_attempt_id
            FROM exams e
            LEFT JOIN subjects s ON e.subject_id = s.subject_id
            WHERE e.status = 'approved' AND e.is_datesheet_published = 1
            ORDER BY e.start_time ASC, e.created_at DESC;
            """,
            (student_id, student_id),
            fetch='all'
        ) or []

        upcoming_count = 0
        active_count = 0
        for ex in published_exams:
            state = _classify_exam_for_student(ex, now_dt)
            ex['portal_state'] = state
            if state == 'upcoming':
                upcoming_count += 1
            elif state in ('active', 'in_progress'):
                active_count += 1

        stats = {
            'total_available': len(published_exams),
            'upcoming_exams': upcoming_count,
            'active_exams': active_count,
            'total_attempts': perf['total_attempts'] if perf else 0,
            'completed_exams': int(perf['completed_exams'] or 0) if perf else 0,
            'passed_exams': int(perf['passed_exams'] or 0) if perf else 0,
            'avg_percentage': round(float(perf['avg_percentage']), 1) if perf and perf['avg_percentage'] else 0.0
        }

        # 3. Student's Past Attempts & Results History
        my_results = execute_query(
            """
            SELECT ea.*, e.exam_title, e.duration_minutes, e.total_marks AS exam_total_marks,
                   s.subject_name, s.subject_code,
                   r.result_id, r.obtained_marks, r.percentage, r.result_status, r.generated_at
            FROM exam_attempts ea
            JOIN exams e ON ea.exam_id = e.exam_id
            LEFT JOIN subjects s ON e.subject_id = s.subject_id
            LEFT JOIN results r ON ea.attempt_id = r.attempt_id
            WHERE ea.student_id = %s
            ORDER BY ea.started_at DESC;
            """,
            (student_id,),
            fetch='all'
        ) or []

        recent_results = [r for r in my_results if r.get('result_id') is not None][:4]

        return render_template(
            'student_dashboard.html',
            stats=stats,
            available_exams=published_exams,
            recent_results=recent_results,
            my_results=my_results
        )

    except Exception as e:
        flash(log_and_safe_message(e, "Unable to load student dashboard data right now."), "danger")
        return render_template('student_dashboard.html', stats={}, available_exams=[], recent_results=[], my_results=[])


@student_bp.route('/datesheet')
@login_required
def datesheet():
    """Official published examination date sheet with subject & status filters."""
    subject_filter = request.args.get('subject_id', 'all').strip()
    status_filter = request.args.get('state', 'all').strip()
    search_q = request.args.get('q', '').strip()
    user_id = session.get('user_id')
    now_dt = datetime.now()

    try:
        subjects = execute_query("SELECT * FROM subjects ORDER BY subject_name ASC;", fetch='all') or []

        query = """
            SELECT e.*, s.subject_name, s.subject_code,
                   (SELECT COUNT(*) FROM questions q WHERE q.exam_id = e.exam_id) AS question_count,
                   (SELECT ea.status FROM exam_attempts ea WHERE ea.exam_id = e.exam_id AND ea.student_id = %s LIMIT 1) AS my_attempt_status,
                   (SELECT ea.attempt_id FROM exam_attempts ea WHERE ea.exam_id = e.exam_id AND ea.student_id = %s LIMIT 1) AS my_attempt_id
            FROM exams e
            LEFT JOIN subjects s ON e.subject_id = s.subject_id
            WHERE e.status = 'approved' AND e.is_datesheet_published = 1
        """
        params = [user_id, user_id]

        if subject_filter != 'all' and subject_filter.isdigit():
            query += " AND e.subject_id = %s"
            params.append(int(subject_filter))

        if search_q:
            query += " AND (e.exam_title LIKE %s OR s.subject_name LIKE %s OR s.subject_code LIKE %s)"
            like_val = f"%{search_q}%"
            params.extend([like_val, like_val, like_val])

        query += " ORDER BY e.start_time ASC, e.created_at DESC;"
        exams = execute_query(query, tuple(params), fetch='all') or []

        filtered_exams = []
        for ex in exams:
            state = _classify_exam_for_student(ex, now_dt)
            ex['portal_state'] = state
            if status_filter == 'all' or (status_filter == 'active' and state in ('active', 'in_progress')) or status_filter == state:
                filtered_exams.append(ex)

        return render_template(
            'datesheet.html',
            exams=filtered_exams,
            subjects=subjects,
            subject_filter=subject_filter,
            status_filter=status_filter,
            search_q=search_q
        )
    except Exception as e:
        flash(log_and_safe_message(e, "Unable to load the examination date sheet right now."), "danger")
        return render_template('datesheet.html', exams=[], subjects=[], subject_filter='all', status_filter='all', search_q='')


@student_bp.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    user_id = session.get('user_id')
    
    if request.method == 'POST':
        action = request.form.get('action')
        
        if action == 'update_info':
            full_name = request.form.get('full_name', '').strip()
            email = request.form.get('email', '').strip().lower()
            
            if not full_name or not email:
                flash("Full name and email are required.", "danger")
                return redirect(url_for('student.profile'))
                
            if len(full_name) < 2:
                flash("Full name must be at least 2 characters long.", "danger")
                return redirect(url_for('student.profile'))
                
            if not re.match(r'^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$', email):
                flash("Please enter a valid email address.", "danger")
                return redirect(url_for('student.profile'))
                
            try:
                existing = execute_query(
                    "SELECT user_id FROM users WHERE email = %s AND user_id != %s LIMIT 1;",
                    (email, user_id),
                    fetch='one'
                )
                if existing:
                    flash(f"The email '{email}' is already in use by another account.", "warning")
                    return redirect(url_for('student.profile'))
                    
                execute_query(
                    "UPDATE users SET full_name = %s, email = %s WHERE user_id = %s;",
                    (full_name, email, user_id),
                    commit=True
                )
                
                session['full_name'] = full_name
                session['email'] = email
                flash("Profile information updated successfully!", "success")
                return redirect(url_for('student.profile'))
                
            except Exception as e:
                flash(log_and_safe_message(e, "Failed to update profile information. Please try again."), "danger")
                return redirect(url_for('student.profile'))
                
        elif action == 'change_password':
            current_password = request.form.get('current_password', '')
            new_password = request.form.get('new_password', '')
            confirm_password = request.form.get('confirm_password', '')
            
            if not current_password or not new_password or not confirm_password:
                flash("All password fields are required.", "danger")
                return redirect(url_for('student.profile'))
                
            if len(new_password) < 6:
                flash("New password must be at least 6 characters long.", "danger")
                return redirect(url_for('student.profile'))
                
            if new_password != confirm_password:
                flash("New password and confirmation do not match.", "danger")
                return redirect(url_for('student.profile'))
                
            try:
                user = execute_query(
                    "SELECT password_hash FROM users WHERE user_id = %s LIMIT 1;",
                    (user_id,),
                    fetch='one'
                )
                
                if not user or not check_password_hash(user['password_hash'], current_password):
                    flash("Your current password is incorrect.", "danger")
                    return redirect(url_for('student.profile'))
                    
                new_hash = generate_password_hash(new_password)
                execute_query(
                    "UPDATE users SET password_hash = %s WHERE user_id = %s;",
                    (new_hash, user_id),
                    commit=True
                )
                
                flash("Password changed successfully! Please keep it secure.", "success")
                return redirect(url_for('student.profile'))
                
            except Exception as e:
                flash(log_and_safe_message(e, "Failed to change password. Please try again."), "danger")
                return redirect(url_for('student.profile'))

    try:
        user_record = execute_query(
            "SELECT user_id, full_name, username, email, role, created_at FROM users WHERE user_id = %s;",
            (user_id,),
            fetch='one'
        )
        return render_template('profile.html', user=user_record)
    except Exception as e:
        flash(log_and_safe_message(e, "Unable to retrieve profile details right now."), "danger")
        return render_template('profile.html', user=None)
