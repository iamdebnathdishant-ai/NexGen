"""
Administrator Governance Routes:
- Dashboard analytics & live metrics
- Question Paper Review Center (Approve / Reject with mandatory feedback)
- Examination Scheduling & Date Sheet Publication (separate from approval)
- Results & Performance Analytics
- Student & Teacher User Management
"""
import re
from datetime import datetime
from flask import Blueprint, render_template, request, session, redirect, url_for, flash
from werkzeug.security import generate_password_hash
from utils.helpers import admin_required, group_options_by_question, log_and_safe_message
from utils.database import execute_query

admin_bp = Blueprint('admin', __name__, url_prefix='/admin')


@admin_bp.route('/dashboard')
@admin_required
def dashboard():
    try:
        # 1. User counts (students & teachers)
        users_res = execute_query(
            """
            SELECT
                SUM(CASE WHEN role = 'student' THEN 1 ELSE 0 END) AS total_students,
                SUM(CASE WHEN role = 'teacher' THEN 1 ELSE 0 END) AS total_teachers
            FROM users;
            """,
            fetch='one'
        )
        total_students = int(users_res['total_students'] or 0) if users_res else 0
        total_teachers = int(users_res['total_teachers'] or 0) if users_res else 0

        # 2. Exam counts by workflow stage
        exams_res = execute_query(
            """
            SELECT 
                COUNT(*) AS total_exams,
                SUM(CASE WHEN status = 'pending' THEN 1 ELSE 0 END) AS pending_reviews,
                SUM(CASE WHEN status = 'approved' THEN 1 ELSE 0 END) AS approved_exams,
                SUM(CASE WHEN status = 'approved' AND is_datesheet_published = 1 THEN 1 ELSE 0 END) AS published_exams
            FROM exams;
            """,
            fetch='one'
        )
        total_exams = int(exams_res['total_exams'] or 0) if exams_res else 0
        pending_reviews = int(exams_res['pending_reviews'] or 0) if exams_res else 0
        approved_exams = int(exams_res['approved_exams'] or 0) if exams_res else 0
        published_exams = int(exams_res['published_exams'] or 0) if exams_res else 0

        # 3. Total questions count
        questions_res = execute_query("SELECT COUNT(*) AS count FROM questions;", fetch='one')
        total_questions = questions_res['count'] if questions_res else 0

        # 4. Attempts & Performance overview
        attempts_res = execute_query(
            """
            SELECT 
                COUNT(*) AS total_attempts,
                SUM(CASE WHEN status IN ('submitted', 'auto_submitted') THEN 1 ELSE 0 END) AS completed_attempts
            FROM exam_attempts;
            """,
            fetch='one'
        )
        total_attempts = attempts_res['total_attempts'] if attempts_res else 0
        completed_attempts = int(attempts_res['completed_attempts'] or 0) if attempts_res else 0

        perf_res = execute_query(
            """
            SELECT 
                COUNT(*) AS total_results,
                SUM(CASE WHEN result_status = 'pass' THEN 1 ELSE 0 END) AS passed_results,
                AVG(percentage) AS avg_percentage
            FROM results;
            """,
            fetch='one'
        )
        total_results = perf_res['total_results'] if perf_res else 0
        passed_results = int(perf_res['passed_results'] or 0) if perf_res else 0
        avg_percentage = round(float(perf_res['avg_percentage']), 1) if perf_res and perf_res['avg_percentage'] else 0.0
        pass_rate = round((passed_results / total_results) * 100, 1) if total_results > 0 else 0.0

        # 5. Pending question papers waiting for review
        pending_papers = execute_query(
            """
            SELECT e.*, s.subject_name, s.subject_code, u.full_name AS teacher_name,
                   (SELECT COUNT(*) FROM questions q WHERE q.exam_id = e.exam_id) AS question_count
            FROM exams e
            LEFT JOIN subjects s ON e.subject_id = s.subject_id
            LEFT JOIN users u ON e.teacher_id = u.user_id
            WHERE e.status = 'pending'
            ORDER BY e.created_at DESC
            LIMIT 5;
            """,
            fetch='all'
        ) or []

        # 6. Recent examinations list
        recent_exams = execute_query(
            """
            SELECT e.*, s.subject_name, s.subject_code, u.full_name AS teacher_name,
                   (SELECT COUNT(*) FROM questions q WHERE q.exam_id = e.exam_id) AS question_count,
                   (SELECT COUNT(*) FROM exam_attempts ea WHERE ea.exam_id = e.exam_id) AS attempt_count
            FROM exams e
            LEFT JOIN subjects s ON e.subject_id = s.subject_id
            LEFT JOIN users u ON e.teacher_id = u.user_id
            ORDER BY e.created_at DESC
            LIMIT 6;
            """,
            fetch='all'
        ) or []

        # 7. Recent examination activity
        recent_activity = execute_query(
            """
            SELECT ea.*, u.full_name, u.username, u.email, e.exam_title, s.subject_code,
                   r.obtained_marks, r.total_marks AS result_total, r.percentage, r.result_status
            FROM exam_attempts ea
            JOIN users u ON ea.student_id = u.user_id
            JOIN exams e ON ea.exam_id = e.exam_id
            LEFT JOIN subjects s ON e.subject_id = s.subject_id
            LEFT JOIN results r ON ea.attempt_id = r.attempt_id
            ORDER BY ea.started_at DESC
            LIMIT 8;
            """,
            fetch='all'
        ) or []

        # 8. Registered students preview
        registered_students = execute_query(
            """
            SELECT u.user_id, u.full_name, u.username, u.email, u.created_at,
                   (SELECT COUNT(*) FROM exam_attempts ea WHERE ea.student_id = u.user_id) AS student_attempts
            FROM users u
            WHERE u.role = 'student'
            ORDER BY u.created_at DESC
            LIMIT 6;
            """,
            fetch='all'
        ) or []

        stats = {
            'total_students': total_students,
            'total_teachers': total_teachers,
            'total_exams': total_exams,
            'active_exams': approved_exams,
            'pending_reviews': pending_reviews,
            'published_exams': published_exams,
            'total_questions': total_questions,
            'total_attempts': total_attempts,
            'completed_attempts': completed_attempts,
            'avg_percentage': avg_percentage,
            'pass_rate': pass_rate
        }

        return render_template(
            'admin_dashboard.html',
            stats=stats,
            pending_papers=pending_papers,
            recent_exams=recent_exams,
            recent_activity=recent_activity,
            registered_students=registered_students
        )

    except Exception as e:
        flash(log_and_safe_message(e, "Unable to load administrator dashboard metrics."), "danger")
        return render_template(
            'admin_dashboard.html',
            stats={},
            pending_papers=[],
            recent_exams=[],
            recent_activity=[],
            registered_students=[]
        )


# =====================================================================
# 1. QUESTION PAPER REVIEW & APPROVAL WORKFLOW
# =====================================================================
@admin_bp.route('/review-papers')
@admin_required
def review_papers():
    status_filter = request.args.get('status', 'all').strip()
    search_q = request.args.get('q', '').strip()

    try:
        query = """
            SELECT e.*, s.subject_name, s.subject_code, u.full_name AS teacher_name, u.username AS teacher_username,
                   (SELECT COUNT(*) FROM questions q WHERE q.exam_id = e.exam_id) AS question_count
            FROM exams e
            LEFT JOIN subjects s ON e.subject_id = s.subject_id
            LEFT JOIN users u ON e.teacher_id = u.user_id
            WHERE 1=1
        """
        params = []

        if status_filter in ['draft', 'pending', 'approved', 'rejected', 'completed']:
            query += " AND e.status = %s"
            params.append(status_filter)

        if search_q:
            query += " AND (e.exam_title LIKE %s OR s.subject_name LIKE %s OR s.subject_code LIKE %s OR u.full_name LIKE %s)"
            like_val = f"%{search_q}%"
            params.extend([like_val, like_val, like_val, like_val])

        query += " ORDER BY FIELD(e.status, 'pending', 'rejected', 'approved', 'draft', 'completed'), e.created_at DESC;"

        papers = execute_query(query, tuple(params), fetch='all') or []

        counts_row = execute_query(
            """
            SELECT
                COUNT(*) AS all_count,
                SUM(CASE WHEN status = 'pending' THEN 1 ELSE 0 END) AS pending_count,
                SUM(CASE WHEN status = 'approved' THEN 1 ELSE 0 END) AS approved_count,
                SUM(CASE WHEN status = 'rejected' THEN 1 ELSE 0 END) AS rejected_count,
                SUM(CASE WHEN status = 'draft' THEN 1 ELSE 0 END) AS draft_count
            FROM exams;
            """,
            fetch='one'
        )
        counts = {
            'all': counts_row['all_count'] if counts_row else 0,
            'pending': int(counts_row['pending_count'] or 0) if counts_row else 0,
            'approved': int(counts_row['approved_count'] or 0) if counts_row else 0,
            'rejected': int(counts_row['rejected_count'] or 0) if counts_row else 0,
            'draft': int(counts_row['draft_count'] or 0) if counts_row else 0,
        }

        return render_template(
            'admin_review_papers.html',
            papers=papers,
            counts=counts,
            status_filter=status_filter,
            search_q=search_q
        )
    except Exception as e:
        flash(log_and_safe_message(e, "Unable to load question papers right now."), "danger")
        return render_template('admin_review_papers.html', papers=[], counts={}, status_filter='all', search_q='')


@admin_bp.route('/review-paper/<int:exam_id>')
@admin_required
def review_paper_detail(exam_id):
    try:
        paper = execute_query(
            """
            SELECT e.*, s.subject_name, s.subject_code,
                   t.full_name AS teacher_name, t.email AS teacher_email, t.username AS teacher_username,
                   a.full_name AS reviewed_by_name
            FROM exams e
            LEFT JOIN subjects s ON e.subject_id = s.subject_id
            LEFT JOIN users t ON e.teacher_id = t.user_id
            LEFT JOIN users a ON e.admin_id = a.user_id
            WHERE e.exam_id = %s;
            """,
            (exam_id,),
            fetch='one'
        )
        if not paper:
            flash("Question paper not found.", "danger")
            return redirect(url_for('admin.review_papers'))

        questions = execute_query(
            "SELECT * FROM questions WHERE exam_id = %s ORDER BY question_id ASC;",
            (exam_id,),
            fetch='all'
        ) or []
        options_by_q = group_options_by_question(exam_id, include_correct=True)

        for q in questions:
            q['options'] = options_by_q.get(q['question_id'], [])

        attempts_count = execute_query(
            "SELECT COUNT(*) AS cnt FROM exam_attempts WHERE exam_id = %s;",
            (exam_id,),
            fetch='one'
        )['cnt']

        return render_template(
            'admin_review_paper.html',
            paper=paper,
            questions=questions,
            attempts_count=attempts_count
        )
    except Exception as e:
        flash(log_and_safe_message(e, "Unable to load question paper details right now."), "danger")
        return redirect(url_for('admin.review_papers'))


@admin_bp.route('/paper/<int:exam_id>/approve', methods=['POST'])
@admin_required
def approve_paper(exam_id):
    admin_id = session.get('user_id')
    try:
        paper = execute_query("SELECT * FROM exams WHERE exam_id = %s;", (exam_id,), fetch='one')
        if not paper:
            flash("Question paper not found.", "danger")
            return redirect(url_for('admin.review_papers'))

        q_count = execute_query("SELECT COUNT(*) AS cnt FROM questions WHERE exam_id = %s;", (exam_id,), fetch='one')['cnt']
        if q_count == 0:
            flash("Cannot approve a question paper with zero questions.", "danger")
            return redirect(url_for('admin.review_paper_detail', exam_id=exam_id))

        # Approve paper (keep date sheet publication as a separate explicit step)
        execute_query(
            "UPDATE exams SET status = 'approved', admin_id = %s, admin_feedback = NULL WHERE exam_id = %s;",
            (admin_id, exam_id),
            commit=True
        )
        flash(f"Question paper '{paper['exam_title']}' has been approved! You can now schedule and publish it on the Date Sheet.", "success")
        return redirect(url_for('admin.review_paper_detail', exam_id=exam_id))
    except Exception as e:
        flash(log_and_safe_message(e, "Unable to approve this question paper right now."), "danger")
        return redirect(url_for('admin.review_paper_detail', exam_id=exam_id))


@admin_bp.route('/paper/<int:exam_id>/reject', methods=['POST'])
@admin_required
def reject_paper(exam_id):
    admin_id = session.get('user_id')
    feedback = request.form.get('admin_feedback', '').strip()

    if not feedback or len(feedback) < 5:
        flash("Please provide clear feedback (at least 5 characters) explaining why the paper is being rejected or needs revision.", "warning")
        return redirect(url_for('admin.review_paper_detail', exam_id=exam_id))

    try:
        paper = execute_query("SELECT * FROM exams WHERE exam_id = %s;", (exam_id,), fetch='one')
        if not paper:
            flash("Question paper not found.", "danger")
            return redirect(url_for('admin.review_papers'))

        # Reject paper, record feedback, and unpublish from date sheet if previously published
        execute_query(
            """
            UPDATE exams
            SET status = 'rejected', admin_id = %s, admin_feedback = %s, is_datesheet_published = 0
            WHERE exam_id = %s;
            """,
            (admin_id, feedback, exam_id),
            commit=True
        )
        flash(f"Question paper '{paper['exam_title']}' returned to the teacher with revision feedback.", "info")
        return redirect(url_for('admin.review_paper_detail', exam_id=exam_id))
    except Exception as e:
        flash(log_and_safe_message(e, "Unable to reject this question paper right now."), "danger")
        return redirect(url_for('admin.review_paper_detail', exam_id=exam_id))


@admin_bp.route('/paper/<int:exam_id>/delete', methods=['POST'])
@admin_required
def delete_exam(exam_id):
    try:
        paper = execute_query("SELECT * FROM exams WHERE exam_id = %s;", (exam_id,), fetch='one')
        if not paper:
            flash("Examination not found.", "danger")
            return redirect(url_for('admin.review_papers'))

        attempts = execute_query("SELECT COUNT(*) AS cnt FROM exam_attempts WHERE exam_id = %s;", (exam_id,), fetch='one')['cnt']
        if attempts > 0:
            flash("Cannot delete this examination because student attempts and results already exist for it.", "danger")
            return redirect(url_for('admin.review_paper_detail', exam_id=exam_id))

        execute_query("DELETE FROM options WHERE question_id IN (SELECT question_id FROM questions WHERE exam_id = %s);", (exam_id,), commit=True)
        execute_query("DELETE FROM questions WHERE exam_id = %s;", (exam_id,), commit=True)
        execute_query("DELETE FROM exams WHERE exam_id = %s;", (exam_id,), commit=True)

        flash(f"Examination '{paper['exam_title']}' has been deleted.", "info")
        return redirect(url_for('admin.review_papers'))
    except Exception as e:
        flash(log_and_safe_message(e, "Unable to delete this examination right now."), "danger")
        return redirect(url_for('admin.review_papers'))


# =====================================================================
# 2. EXAMINATION SCHEDULING & DATE SHEET PUBLICATION
# =====================================================================
@admin_bp.route('/datesheet')
@admin_required
def datesheet():
    try:
        approved_exams = execute_query(
            """
            SELECT e.*, s.subject_name, s.subject_code, u.full_name AS teacher_name,
                   (SELECT COUNT(*) FROM questions q WHERE q.exam_id = e.exam_id) AS question_count
            FROM exams e
            LEFT JOIN subjects s ON e.subject_id = s.subject_id
            LEFT JOIN users u ON e.teacher_id = u.user_id
            WHERE e.status IN ('approved', 'completed')
            ORDER BY e.is_datesheet_published DESC, e.start_time ASC, e.created_at DESC;
            """,
            fetch='all'
        ) or []

        published_exams = [e for e in approved_exams if e['is_datesheet_published'] == 1]

        return render_template(
            'admin_datesheet.html',
            approved_exams=approved_exams,
            published_exams=published_exams
        )
    except Exception as e:
        flash(log_and_safe_message(e, "Unable to load examination date sheet manager right now."), "danger")
        return render_template('admin_datesheet.html', approved_exams=[], published_exams=[])


@admin_bp.route('/datesheet/<int:exam_id>/schedule', methods=['POST'])
@admin_required
def schedule_exam(exam_id):
    start_str = request.form.get('start_time', '').strip()
    end_str = request.form.get('end_time', '').strip()
    duration_str = request.form.get('duration_minutes', '').strip()

    if not start_str or not end_str:
        flash("Both Start Date/Time and End Date/Time are required to schedule an examination.", "danger")
        return redirect(url_for('admin.datesheet'))

    try:
        start_dt = datetime.strptime(start_str, '%Y-%m-%dT%H:%M')
        end_dt = datetime.strptime(end_str, '%Y-%m-%dT%H:%M')
        if end_dt <= start_dt:
            flash("End time must be strictly after Start time.", "danger")
            return redirect(url_for('admin.datesheet'))

        paper = execute_query("SELECT * FROM exams WHERE exam_id = %s;", (exam_id,), fetch='one')
        if not paper or paper['status'] not in ['approved', 'completed']:
            flash("Only approved examinations can be scheduled on the date sheet.", "danger")
            return redirect(url_for('admin.datesheet'))

        duration_val = int(duration_str) if duration_str else paper['duration_minutes']
        if duration_val <= 0 or duration_val > 360:
            flash("Duration must be between 1 and 360 minutes.", "danger")
            return redirect(url_for('admin.datesheet'))

        execute_query(
            """
            UPDATE exams
            SET start_time = %s, end_time = %s, duration_minutes = %s
            WHERE exam_id = %s;
            """,
            (start_dt.strftime('%Y-%m-%d %H:%M:%S'), end_dt.strftime('%Y-%m-%d %H:%M:%S'), duration_val, exam_id),
            commit=True
        )
        flash(f"Schedule updated for '{paper['exam_title']}'.", "success")
        return redirect(url_for('admin.datesheet'))
    except ValueError:
        flash("Invalid date/time or duration format.", "danger")
        return redirect(url_for('admin.datesheet'))
    except Exception as e:
        flash(log_and_safe_message(e, "Unable to save the examination schedule right now."), "danger")
        return redirect(url_for('admin.datesheet'))


@admin_bp.route('/datesheet/<int:exam_id>/toggle-publish', methods=['POST'])
@admin_required
def toggle_publish_datesheet(exam_id):
    try:
        paper = execute_query("SELECT * FROM exams WHERE exam_id = %s;", (exam_id,), fetch='one')
        if not paper:
            flash("Examination not found.", "danger")
            return redirect(url_for('admin.datesheet'))

        if paper['status'] != 'approved':
            flash("Only approved examinations can be published to the student date sheet.", "danger")
            return redirect(url_for('admin.datesheet'))

        new_state = 0 if paper['is_datesheet_published'] == 1 else 1

        if new_state == 1 and (not paper['start_time'] or not paper['end_time']):
            flash("Please set both Start Time and End Time before publishing this examination to the Date Sheet.", "warning")
            return redirect(url_for('admin.datesheet'))

        execute_query(
            "UPDATE exams SET is_datesheet_published = %s WHERE exam_id = %s;",
            (new_state, exam_id),
            commit=True
        )
        if new_state == 1:
            flash(f"'{paper['exam_title']}' is now PUBLISHED on the official Date Sheet and visible to students.", "success")
        else:
            flash(f"'{paper['exam_title']}' has been unpublished from the Date Sheet.", "info")

        return redirect(url_for('admin.datesheet'))
    except Exception as e:
        flash(log_and_safe_message(e, "Unable to update publication status right now."), "danger")
        return redirect(url_for('admin.datesheet'))


# =====================================================================
# 3. RESULTS & PERFORMANCE ANALYTICS
# =====================================================================
@admin_bp.route('/results')
@admin_required
def results_overview():
    exam_filter = request.args.get('exam_id', 'all').strip()
    status_filter = request.args.get('status', 'all').strip()
    search_q = request.args.get('q', '').strip()

    try:
        exams_list = execute_query("SELECT exam_id, exam_title FROM exams ORDER BY created_at DESC;", fetch='all') or []

        query = """
            SELECT r.*, ea.started_at, ea.submitted_at, ea.status AS attempt_status,
                   u.full_name AS student_name, u.username AS student_username, u.email AS student_email,
                   e.exam_title, e.exam_id, s.subject_code, s.subject_name
            FROM results r
            JOIN exam_attempts ea ON r.attempt_id = ea.attempt_id
            JOIN users u ON ea.student_id = u.user_id
            JOIN exams e ON ea.exam_id = e.exam_id
            LEFT JOIN subjects s ON e.subject_id = s.subject_id
            WHERE 1=1
        """
        params = []

        if exam_filter != 'all' and exam_filter.isdigit():
            query += " AND e.exam_id = %s"
            params.append(int(exam_filter))

        if status_filter in ['pass', 'fail']:
            query += " AND r.result_status = %s"
            params.append(status_filter)

        if search_q:
            query += " AND (u.full_name LIKE %s OR u.username LIKE %s OR e.exam_title LIKE %s)"
            like_val = f"%{search_q}%"
            params.extend([like_val, like_val, like_val])

        query += " ORDER BY r.generated_at DESC;"
        results_rows = execute_query(query, tuple(params), fetch='all') or []

        # Aggregate analytics per exam
        exam_analytics = execute_query(
            """
            SELECT e.exam_id, e.exam_title, s.subject_code,
                   COUNT(r.result_id) AS total_evaluated,
                   SUM(CASE WHEN r.result_status = 'pass' THEN 1 ELSE 0 END) AS pass_count,
                   AVG(r.percentage) AS avg_percentage,
                   MAX(r.obtained_marks) AS highest_marks,
                   e.total_marks
            FROM exams e
            LEFT JOIN subjects s ON e.subject_id = s.subject_id
            LEFT JOIN exam_attempts ea ON e.exam_id = ea.exam_id
            LEFT JOIN results r ON ea.attempt_id = r.attempt_id
            GROUP BY e.exam_id, e.exam_title, s.subject_code, e.total_marks
            HAVING total_evaluated > 0
            ORDER BY total_evaluated DESC;
            """,
            fetch='all'
        ) or []

        return render_template(
            'admin_results.html',
            results_rows=results_rows,
            exam_analytics=exam_analytics,
            exams_list=exams_list,
            exam_filter=exam_filter,
            status_filter=status_filter,
            search_q=search_q
        )
    except Exception as e:
        flash(log_and_safe_message(e, "Unable to load results analytics right now."), "danger")
        return render_template('admin_results.html', results_rows=[], exam_analytics=[], exams_list=[], exam_filter='all', status_filter='all', search_q='')


# =====================================================================
# 4. USER MANAGEMENT (STUDENTS & TEACHERS)
# =====================================================================
@admin_bp.route('/users')
@admin_required
def manage_users():
    role_filter = request.args.get('role', 'all').strip()
    search_q = request.args.get('q', '').strip()

    try:
        query = """
            SELECT u.user_id, u.full_name, u.username, u.email, u.role, u.created_at,
                   (SELECT COUNT(*) FROM exams e WHERE e.teacher_id = u.user_id) AS authored_exams,
                   (SELECT COUNT(*) FROM exam_attempts ea WHERE ea.student_id = u.user_id) AS student_attempts
            FROM users u
            WHERE 1=1
        """
        params = []

        if role_filter in ['admin', 'teacher', 'student']:
            query += " AND u.role = %s"
            params.append(role_filter)

        if search_q:
            query += " AND (u.full_name LIKE %s OR u.username LIKE %s OR u.email LIKE %s)"
            like_val = f"%{search_q}%"
            params.extend([like_val, like_val, like_val])

        query += " ORDER BY FIELD(u.role, 'admin', 'teacher', 'student'), u.created_at DESC;"
        users_list = execute_query(query, tuple(params), fetch='all') or []

        role_counts_row = execute_query(
            """
            SELECT
                COUNT(*) AS all_count,
                SUM(CASE WHEN role = 'student' THEN 1 ELSE 0 END) AS student_count,
                SUM(CASE WHEN role = 'teacher' THEN 1 ELSE 0 END) AS teacher_count,
                SUM(CASE WHEN role = 'admin' THEN 1 ELSE 0 END) AS admin_count
            FROM users;
            """,
            fetch='one'
        )
        role_counts = {
            'all': role_counts_row['all_count'] if role_counts_row else 0,
            'student': int(role_counts_row['student_count'] or 0) if role_counts_row else 0,
            'teacher': int(role_counts_row['teacher_count'] or 0) if role_counts_row else 0,
            'admin': int(role_counts_row['admin_count'] or 0) if role_counts_row else 0,
        }

        return render_template(
            'admin_users.html',
            users_list=users_list,
            role_counts=role_counts,
            role_filter=role_filter,
            search_q=search_q
        )
    except Exception as e:
        flash(log_and_safe_message(e, "Unable to load user roster right now."), "danger")
        return render_template('admin_users.html', users_list=[], role_counts={}, role_filter='all', search_q='')


@admin_bp.route('/users/create', methods=['POST'])
@admin_required
def create_user():
    full_name = request.form.get('full_name', '').strip()
    username = request.form.get('username', '').strip()
    email = request.form.get('email', '').strip().lower()
    role = request.form.get('role', 'teacher').strip()
    password = request.form.get('password', '')

    if not full_name or not username or not email or not password:
        flash("All user fields are required.", "danger")
        return redirect(url_for('admin.manage_users'))

    if role not in ['teacher', 'student', 'admin']:
        flash("Invalid role selected.", "danger")
        return redirect(url_for('admin.manage_users'))

    if not re.match(r'^[a-zA-Z0-9_]{3,30}$', username):
        flash("Username must be 3-30 alphanumeric/underscore characters.", "danger")
        return redirect(url_for('admin.manage_users'))

    if not re.match(r'^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$', email):
        flash("Please enter a valid email address.", "danger")
        return redirect(url_for('admin.manage_users'))

    if len(password) < 6:
        flash("Password must be at least 6 characters long.", "danger")
        return redirect(url_for('admin.manage_users'))

    try:
        dup_u = execute_query("SELECT user_id FROM users WHERE username = %s;", (username,), fetch='one')
        if dup_u:
            flash(f"Username '{username}' already exists.", "warning")
            return redirect(url_for('admin.manage_users'))

        dup_e = execute_query("SELECT user_id FROM users WHERE email = %s;", (email,), fetch='one')
        if dup_e:
            flash(f"Email '{email}' is already registered.", "warning")
            return redirect(url_for('admin.manage_users'))

        pw_hash = generate_password_hash(password)
        execute_query(
            "INSERT INTO users (full_name, username, email, password_hash, role) VALUES (%s, %s, %s, %s, %s);",
            (full_name, username, email, pw_hash, role),
            commit=True
        )
        flash(f"{role.capitalize()} account '{username}' created successfully.", "success")
        return redirect(url_for('admin.manage_users'))
    except Exception as e:
        flash(log_and_safe_message(e, "Unable to create user account right now."), "danger")
        return redirect(url_for('admin.manage_users'))


@admin_bp.route('/users/<int:user_id>/update-role', methods=['POST'])
@admin_required
def update_user_role(user_id):
    new_role = request.form.get('role', '').strip()
    if new_role not in ['admin', 'teacher', 'student']:
        flash("Invalid role specified.", "danger")
        return redirect(url_for('admin.manage_users'))

    if user_id == session.get('user_id') and new_role != 'admin':
        flash("You cannot remove your own Administrator role while logged in.", "warning")
        return redirect(url_for('admin.manage_users'))

    try:
        target_user = execute_query("SELECT user_id FROM users WHERE user_id = %s;", (user_id,), fetch='one')
        if not target_user:
            flash("User account not found.", "danger")
            return redirect(url_for('admin.manage_users'))
        execute_query("UPDATE users SET role = %s WHERE user_id = %s;", (new_role, user_id), commit=True)
        flash("User role updated successfully.", "success")
        return redirect(url_for('admin.manage_users'))
    except Exception as e:
        flash(log_and_safe_message(e, "Unable to update user role right now."), "danger")
        return redirect(url_for('admin.manage_users'))


@admin_bp.route('/users/<int:user_id>/delete', methods=['POST'])
@admin_required
def delete_user(user_id):
    if user_id == session.get('user_id'):
        flash("You cannot delete your own active Administrator account.", "danger")
        return redirect(url_for('admin.manage_users'))

    try:
        user = execute_query("SELECT * FROM users WHERE user_id = %s;", (user_id,), fetch='one')
        if not user:
            flash("User not found.", "danger")
            return redirect(url_for('admin.manage_users'))

        exams_cnt = execute_query("SELECT COUNT(*) AS cnt FROM exams WHERE teacher_id = %s;", (user_id,), fetch='one')['cnt']
        attempts_cnt = execute_query("SELECT COUNT(*) AS cnt FROM exam_attempts WHERE student_id = %s;", (user_id,), fetch='one')['cnt']

        if exams_cnt > 0 or attempts_cnt > 0:
            flash(f"Cannot delete '{user['username']}' because they have existing examination records or attempts in the database.", "warning")
            return redirect(url_for('admin.manage_users'))

        execute_query("DELETE FROM users WHERE user_id = %s;", (user_id,), commit=True)
        flash(f"User '{user['username']}' removed.", "info")
        return redirect(url_for('admin.manage_users'))
    except Exception as e:
        flash(log_and_safe_message(e, "Unable to remove this user account right now."), "danger")
        return redirect(url_for('admin.manage_users'))
