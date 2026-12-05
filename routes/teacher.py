"""
Teacher Blueprint: Question Paper Creation, MCQ Builder, Editing, Workflow & Student Performance.
Strictly restricted to faculty/teachers. Enforces ownership and lock rules.
"""
import math
from flask import Blueprint, render_template, request, session, redirect, url_for, flash
from utils.helpers import teacher_required, group_options_by_question, log_and_safe_message
from utils.database import execute_query

teacher_bp = Blueprint('teacher', __name__, url_prefix='/teacher')


def _recalculate_exam_marks(exam_id):
    """Recalculate and persist total_marks on the exam from its questions."""
    execute_query(
        """
        UPDATE exams 
        SET total_marks = (SELECT COALESCE(SUM(marks), 0) FROM questions WHERE exam_id = %s)
        WHERE exam_id = %s;
        """,
        (exam_id, exam_id),
        commit=True
    )


@teacher_bp.route('/dashboard')
@teacher_required
def dashboard():
    teacher_id = session.get('user_id')
    status_filter = request.args.get('status', 'all').strip()
    search_q = request.args.get('q', '').strip()

    try:
        # 1. Teacher Metrics (always unfiltered totals for this teacher)
        stats_row = execute_query(
            """
            SELECT 
                COUNT(*) AS total_papers,
                SUM(CASE WHEN status = 'draft' THEN 1 ELSE 0 END) AS draft_count,
                SUM(CASE WHEN status = 'pending' THEN 1 ELSE 0 END) AS pending_count,
                SUM(CASE WHEN status = 'approved' THEN 1 ELSE 0 END) AS approved_count,
                SUM(CASE WHEN status = 'rejected' THEN 1 ELSE 0 END) AS rejected_count
            FROM exams
            WHERE teacher_id = %s;
            """,
            (teacher_id,),
            fetch='one'
        )
        
        stats = {
            'total_papers': stats_row['total_papers'] if stats_row else 0,
            'draft_count': int(stats_row['draft_count'] or 0) if stats_row else 0,
            'pending_count': int(stats_row['pending_count'] or 0) if stats_row else 0,
            'approved_count': int(stats_row['approved_count'] or 0) if stats_row else 0,
            'rejected_count': int(stats_row['rejected_count'] or 0) if stats_row else 0,
        }

        # 2. Filtered My Question Papers List
        query = """
            SELECT e.*, s.subject_name, s.subject_code,
                   (SELECT COUNT(*) FROM questions q WHERE q.exam_id = e.exam_id) AS question_count
            FROM exams e
            LEFT JOIN subjects s ON e.subject_id = s.subject_id
            WHERE e.teacher_id = %s
        """
        params = [teacher_id]

        if status_filter in ['draft', 'pending', 'approved', 'rejected', 'completed']:
            query += " AND e.status = %s"
            params.append(status_filter)

        if search_q:
            query += " AND (e.exam_title LIKE %s OR s.subject_name LIKE %s OR s.subject_code LIKE %s)"
            like_val = f"%{search_q}%"
            params.extend([like_val, like_val, like_val])

        query += " ORDER BY e.created_at DESC;"

        my_papers = execute_query(query, tuple(params), fetch='all') or []

        return render_template(
            'teacher_dashboard.html',
            stats=stats,
            papers=my_papers,
            status_filter=status_filter,
            search_q=search_q
        )

    except Exception as e:
        flash(log_and_safe_message(e, "Unable to load teacher dashboard right now."), "danger")
        return render_template('teacher_dashboard.html', stats={}, papers=[], status_filter='all', search_q='')


@teacher_bp.route('/paper/create', methods=['GET', 'POST'])
@teacher_required
def create_paper():
    teacher_id = session.get('user_id')
    
    if request.method == 'POST':
        exam_title = request.form.get('exam_title', '').strip()
        subject_id = request.form.get('subject_id', '').strip()
        duration_minutes = request.form.get('duration_minutes', '30').strip()
        instructions = request.form.get('instructions', '').strip()

        if not exam_title or not subject_id:
            flash("Exam Title and Subject are required.", "danger")
            subjects = execute_query("SELECT * FROM subjects ORDER BY subject_name ASC;", fetch='all') or []
            return render_template('teacher_create_paper.html', subjects=subjects, exam_title=exam_title)

        try:
            duration_val = int(duration_minutes)
            if duration_val <= 0 or duration_val > 360:
                flash("Duration must be between 1 and 360 minutes.", "danger")
                subjects = execute_query("SELECT * FROM subjects ORDER BY subject_name ASC;", fetch='all') or []
                return render_template('teacher_create_paper.html', subjects=subjects, exam_title=exam_title)
        except ValueError:
            flash("Duration must be a valid number of minutes.", "danger")
            subjects = execute_query("SELECT * FROM subjects ORDER BY subject_name ASC;", fetch='all') or []
            return render_template('teacher_create_paper.html', subjects=subjects, exam_title=exam_title)

        try:
            subj_exists = execute_query("SELECT subject_id FROM subjects WHERE subject_id = %s;", (subject_id,), fetch='one')
            if not subj_exists:
                flash("Please choose a valid subject from the catalog.", "danger")
                subjects = execute_query("SELECT * FROM subjects ORDER BY subject_name ASC;", fetch='all') or []
                return render_template('teacher_create_paper.html', subjects=subjects, exam_title=exam_title)

            new_exam_id = execute_query(
                """
                INSERT INTO exams (exam_title, subject_id, teacher_id, duration_minutes, total_marks, status, instructions)
                VALUES (%s, %s, %s, %s, 0.00, 'draft', %s);
                """,
                (exam_title, subject_id, teacher_id, duration_val, instructions or "Answer all questions carefully."),
                commit=True
            )
            flash(f"Question paper '{exam_title}' created as Draft. Now add your MCQ questions.", "success")
            return redirect(url_for('teacher.paper_questions', exam_id=new_exam_id))

        except Exception as e:
            flash(log_and_safe_message(e, "Unable to create question paper right now."), "danger")
            subjects = execute_query("SELECT * FROM subjects ORDER BY subject_name ASC;", fetch='all') or []
            return render_template('teacher_create_paper.html', subjects=subjects)

    subjects = execute_query("SELECT * FROM subjects ORDER BY subject_name ASC;", fetch='all') or []
    return render_template('teacher_create_paper.html', subjects=subjects)


@teacher_bp.route('/paper/<int:exam_id>/edit', methods=['POST'])
@teacher_required
def edit_paper_info(exam_id):
    teacher_id = session.get('user_id')

    paper = execute_query("SELECT * FROM exams WHERE exam_id = %s;", (exam_id,), fetch='one')
    if not paper or paper['teacher_id'] != teacher_id:
        flash("Access denied. You can only manage your own question papers.", "danger")
        return redirect(url_for('teacher.dashboard'))

    if paper['status'] in ['pending', 'approved', 'completed']:
        flash("This question paper is locked and its details cannot be edited.", "warning")
        return redirect(url_for('teacher.paper_questions', exam_id=exam_id))

    exam_title = request.form.get('exam_title', '').strip()
    subject_id = request.form.get('subject_id', '').strip()
    duration_minutes = request.form.get('duration_minutes', '').strip()
    instructions = request.form.get('instructions', '').strip()

    if not exam_title or not subject_id:
        flash("Exam Title and Subject are required.", "danger")
        return redirect(url_for('teacher.paper_questions', exam_id=exam_id))

    try:
        duration_val = int(duration_minutes)
        if duration_val <= 0 or duration_val > 360:
            flash("Duration must be between 1 and 360 minutes.", "danger")
            return redirect(url_for('teacher.paper_questions', exam_id=exam_id))
    except ValueError:
        flash("Duration must be a valid integer.", "danger")
        return redirect(url_for('teacher.paper_questions', exam_id=exam_id))

    try:
        subj_exists = execute_query("SELECT subject_id FROM subjects WHERE subject_id = %s;", (subject_id,), fetch='one')
        if not subj_exists:
            flash("Please choose a valid subject from the catalog.", "danger")
            return redirect(url_for('teacher.paper_questions', exam_id=exam_id))

        execute_query(
            """
            UPDATE exams
            SET exam_title = %s, subject_id = %s, duration_minutes = %s, instructions = %s
            WHERE exam_id = %s AND teacher_id = %s;
            """,
            (exam_title, subject_id, duration_val, instructions, exam_id, teacher_id),
            commit=True
        )
        flash("Question paper details updated.", "success")
        return redirect(url_for('teacher.paper_questions', exam_id=exam_id))
    except Exception as e:
        flash(log_and_safe_message(e, "Unable to update paper details right now."), "danger")
        return redirect(url_for('teacher.paper_questions', exam_id=exam_id))


@teacher_bp.route('/paper/<int:exam_id>/questions', methods=['GET'])
@teacher_required
def paper_questions(exam_id):
    teacher_id = session.get('user_id')
    
    paper = execute_query(
        """
        SELECT e.*, s.subject_name, s.subject_code
        FROM exams e
        LEFT JOIN subjects s ON e.subject_id = s.subject_id
        WHERE e.exam_id = %s;
        """,
        (exam_id,),
        fetch='one'
    )
    
    if not paper:
        flash("Question paper not found.", "danger")
        return redirect(url_for('teacher.dashboard'))
        
    if paper['teacher_id'] != teacher_id:
        flash("Access denied. You can only manage question papers created by you.", "danger")
        return redirect(url_for('teacher.dashboard'))

    is_locked = paper['status'] in ['pending', 'approved', 'completed']

    questions = execute_query(
        "SELECT * FROM questions WHERE exam_id = %s ORDER BY question_id ASC;",
        (exam_id,),
        fetch='all'
    ) or []
    options_by_q = group_options_by_question(exam_id, include_correct=True)

    for q in questions:
        q['options'] = options_by_q.get(q['question_id'], [])

    subjects = execute_query("SELECT * FROM subjects ORDER BY subject_name ASC;", fetch='all') or []

    return render_template(
        'teacher_exam_editor.html',
        paper=paper,
        questions=questions,
        subjects=subjects,
        is_locked=is_locked
    )


@teacher_bp.route('/paper/<int:exam_id>/question/add', methods=['POST'])
@teacher_required
def add_question(exam_id):
    teacher_id = session.get('user_id')

    paper = execute_query("SELECT * FROM exams WHERE exam_id = %s;", (exam_id,), fetch='one')
    if not paper or paper['teacher_id'] != teacher_id:
        flash("Access denied. You can only manage your own question papers.", "danger")
        return redirect(url_for('teacher.dashboard'))

    if paper['status'] in ['pending', 'approved', 'completed']:
        flash("This question paper is currently locked and cannot be modified.", "warning")
        return redirect(url_for('teacher.paper_questions', exam_id=exam_id))

    question_text = request.form.get('question_text', '').strip()
    marks_str = request.form.get('marks', '1').strip()
    opt1 = request.form.get('option_1', '').strip()
    opt2 = request.form.get('option_2', '').strip()
    opt3 = request.form.get('option_3', '').strip()
    opt4 = request.form.get('option_4', '').strip()
    correct_opt_str = request.form.get('correct_option', '1').strip()

    if not question_text or not opt1 or not opt2 or not opt3 or not opt4:
        flash("Question text and all 4 options (A, B, C, D) are required.", "danger")
        return redirect(url_for('teacher.paper_questions', exam_id=exam_id))

    try:
        marks = float(marks_str)
        if not math.isfinite(marks) or marks <= 0 or marks > 100:
            flash("Marks must be a finite number between 0.5 and 100.", "danger")
            return redirect(url_for('teacher.paper_questions', exam_id=exam_id))
    except ValueError:
        flash("Please enter a valid numeric value for marks.", "danger")
        return redirect(url_for('teacher.paper_questions', exam_id=exam_id))

    try:
        correct_opt = int(correct_opt_str)
        if correct_opt not in [1, 2, 3, 4]:
            flash("Please designate one option (1, 2, 3, or 4) as the correct answer.", "danger")
            return redirect(url_for('teacher.paper_questions', exam_id=exam_id))
    except ValueError:
        flash("Invalid correct option selection.", "danger")
        return redirect(url_for('teacher.paper_questions', exam_id=exam_id))

    try:
        question_id = execute_query(
            "INSERT INTO questions (exam_id, question_text, marks, question_type) VALUES (%s, %s, %s, 'MCQ');",
            (exam_id, question_text, marks),
            commit=True
        )

        options_data = [
            (question_id, opt1, 1 if correct_opt == 1 else 0),
            (question_id, opt2, 1 if correct_opt == 2 else 0),
            (question_id, opt3, 1 if correct_opt == 3 else 0),
            (question_id, opt4, 1 if correct_opt == 4 else 0),
        ]
        for q_id, text, is_corr in options_data:
            execute_query(
                "INSERT INTO options (question_id, option_text, is_correct) VALUES (%s, %s, %s);",
                (q_id, text, is_corr),
                commit=True
            )

        _recalculate_exam_marks(exam_id)
        flash("Question and 4 options added successfully!", "success")
        return redirect(url_for('teacher.paper_questions', exam_id=exam_id))

    except Exception as e:
        flash(log_and_safe_message(e, "Unable to add question right now."), "danger")
        return redirect(url_for('teacher.paper_questions', exam_id=exam_id))


@teacher_bp.route('/paper/<int:exam_id>/question/<int:question_id>/edit', methods=['GET', 'POST'])
@teacher_required
def edit_question(exam_id, question_id):
    teacher_id = session.get('user_id')

    paper = execute_query(
        """
        SELECT e.*, s.subject_code, s.subject_name
        FROM exams e
        LEFT JOIN subjects s ON e.subject_id = s.subject_id
        WHERE e.exam_id = %s;
        """,
        (exam_id,),
        fetch='one'
    )
    if not paper or paper['teacher_id'] != teacher_id:
        flash("Access denied. You can only edit questions on your own papers.", "danger")
        return redirect(url_for('teacher.dashboard'))

    if paper['status'] in ['pending', 'approved', 'completed']:
        flash("This question paper is locked and questions cannot be edited.", "warning")
        return redirect(url_for('teacher.paper_questions', exam_id=exam_id))

    question = execute_query(
        "SELECT * FROM questions WHERE question_id = %s AND exam_id = %s;",
        (question_id, exam_id),
        fetch='one'
    )
    if not question:
        flash("Question not found.", "danger")
        return redirect(url_for('teacher.paper_questions', exam_id=exam_id))

    options = execute_query(
        "SELECT * FROM options WHERE question_id = %s ORDER BY option_id ASC;",
        (question_id,),
        fetch='all'
    ) or []

    if request.method == 'POST':
        question_text = request.form.get('question_text', '').strip()
        marks_str = request.form.get('marks', '1').strip()
        opt_texts = [
            request.form.get('option_1', '').strip(),
            request.form.get('option_2', '').strip(),
            request.form.get('option_3', '').strip(),
            request.form.get('option_4', '').strip(),
        ]
        correct_opt_str = request.form.get('correct_option', '1').strip()

        if not question_text or any(not t for t in opt_texts):
            flash("Question text and all 4 options are required.", "danger")
            return redirect(url_for('teacher.edit_question', exam_id=exam_id, question_id=question_id))

        try:
            marks = float(marks_str)
            correct_opt = int(correct_opt_str)
            if not math.isfinite(marks) or marks <= 0 or marks > 100 or correct_opt not in [1, 2, 3, 4]:
                flash("Marks must be between 0.5 and 100, and one correct option (1-4) must be chosen.", "danger")
                return redirect(url_for('teacher.edit_question', exam_id=exam_id, question_id=question_id))
        except ValueError:
            flash("Invalid marks or option selection.", "danger")
            return redirect(url_for('teacher.edit_question', exam_id=exam_id, question_id=question_id))

        try:
            execute_query(
                "UPDATE questions SET question_text = %s, marks = %s WHERE question_id = %s AND exam_id = %s;",
                (question_text, marks, question_id, exam_id),
                commit=True
            )

            # Update existing option rows in order to preserve option_id references
            if len(options) == 4:
                for idx, opt_row in enumerate(options):
                    execute_query(
                        "UPDATE options SET option_text = %s, is_correct = %s WHERE option_id = %s;",
                        (opt_texts[idx], 1 if correct_opt == (idx + 1) else 0, opt_row['option_id']),
                        commit=True
                    )
            else:
                execute_query("DELETE FROM options WHERE question_id = %s;", (question_id,), commit=True)
                for idx, text in enumerate(opt_texts):
                    execute_query(
                        "INSERT INTO options (question_id, option_text, is_correct) VALUES (%s, %s, %s);",
                        (question_id, text, 1 if correct_opt == (idx + 1) else 0),
                        commit=True
                    )

            _recalculate_exam_marks(exam_id)
            flash("Question updated successfully!", "success")
            return redirect(url_for('teacher.paper_questions', exam_id=exam_id))
        except Exception as e:
            flash(log_and_safe_message(e, "Unable to update this question right now."), "danger")
            return redirect(url_for('teacher.edit_question', exam_id=exam_id, question_id=question_id))

    return render_template(
        'teacher_edit_question.html',
        paper=paper,
        question=question,
        options=options
    )


@teacher_bp.route('/paper/<int:exam_id>/question/<int:question_id>/delete', methods=['POST'])
@teacher_required
def delete_question(exam_id, question_id):
    teacher_id = session.get('user_id')

    paper = execute_query("SELECT * FROM exams WHERE exam_id = %s;", (exam_id,), fetch='one')
    if not paper or paper['teacher_id'] != teacher_id:
        flash("Access denied.", "danger")
        return redirect(url_for('teacher.dashboard'))

    if paper['status'] in ['pending', 'approved', 'completed']:
        flash("This question paper is currently locked and questions cannot be deleted.", "warning")
        return redirect(url_for('teacher.paper_questions', exam_id=exam_id))

    try:
        execute_query("DELETE FROM options WHERE question_id = %s;", (question_id,), commit=True)
        execute_query("DELETE FROM questions WHERE question_id = %s AND exam_id = %s;", (question_id, exam_id), commit=True)
        _recalculate_exam_marks(exam_id)
        flash("Question removed successfully.", "info")
        return redirect(url_for('teacher.paper_questions', exam_id=exam_id))

    except Exception as e:
        flash(log_and_safe_message(e, "Unable to delete this question right now."), "danger")
        return redirect(url_for('teacher.paper_questions', exam_id=exam_id))


@teacher_bp.route('/paper/<int:exam_id>/submit', methods=['POST'])
@teacher_required
def submit_paper(exam_id):
    teacher_id = session.get('user_id')

    paper = execute_query("SELECT * FROM exams WHERE exam_id = %s;", (exam_id,), fetch='one')
    if not paper or paper['teacher_id'] != teacher_id:
        flash("Access denied.", "danger")
        return redirect(url_for('teacher.dashboard'))

    if paper['status'] == 'pending':
        flash("This paper is already submitted and pending Admin approval.", "info")
        return redirect(url_for('teacher.dashboard'))

    if paper['status'] == 'approved':
        flash("This paper is already approved by Admin.", "info")
        return redirect(url_for('teacher.dashboard'))

    q_count_res = execute_query("SELECT COUNT(*) AS count FROM questions WHERE exam_id = %s;", (exam_id,), fetch='one')
    q_count = q_count_res['count'] if q_count_res else 0
    if q_count == 0:
        flash("Cannot submit an empty question paper. Please add at least one MCQ question first.", "danger")
        return redirect(url_for('teacher.paper_questions', exam_id=exam_id))

    try:
        execute_query(
            "UPDATE exams SET status = 'pending', admin_feedback = NULL WHERE exam_id = %s;",
            (exam_id,),
            commit=True
        )
        flash("Question paper submitted to Administrator for review! It is now locked until Admin approves or provides feedback.", "success")
        return redirect(url_for('teacher.dashboard'))

    except Exception as e:
        flash(log_and_safe_message(e, "Unable to submit question paper right now."), "danger")
        return redirect(url_for('teacher.dashboard'))


@teacher_bp.route('/paper/<int:exam_id>/delete', methods=['POST'])
@teacher_required
def delete_paper(exam_id):
    teacher_id = session.get('user_id')

    paper = execute_query("SELECT * FROM exams WHERE exam_id = %s;", (exam_id,), fetch='one')
    if not paper or paper['teacher_id'] != teacher_id:
        flash("Access denied.", "danger")
        return redirect(url_for('teacher.dashboard'))

    if paper['status'] in ['pending', 'approved', 'completed']:
        flash("Only draft or rejected question papers can be deleted. Locked or approved exams cannot be deleted by teachers.", "danger")
        return redirect(url_for('teacher.dashboard'))

    try:
        execute_query("DELETE FROM options WHERE question_id IN (SELECT question_id FROM questions WHERE exam_id = %s);", (exam_id,), commit=True)
        execute_query("DELETE FROM questions WHERE exam_id = %s;", (exam_id,), commit=True)
        execute_query("DELETE FROM exams WHERE exam_id = %s;", (exam_id,), commit=True)
        flash("Draft question paper removed.", "info")
        return redirect(url_for('teacher.dashboard'))

    except Exception as e:
        flash(log_and_safe_message(e, "Unable to delete draft question paper right now."), "danger")
        return redirect(url_for('teacher.dashboard'))


@teacher_bp.route('/results')
@teacher_required
def student_results():
    teacher_id = session.get('user_id')
    exam_filter = request.args.get('exam_id', 'all').strip()
    search_q = request.args.get('q', '').strip()

    try:
        my_exams = execute_query(
            "SELECT exam_id, exam_title FROM exams WHERE teacher_id = %s ORDER BY created_at DESC;",
            (teacher_id,),
            fetch='all'
        ) or []

        # Per-exam summary for this teacher
        exam_summaries = execute_query(
            """
            SELECT e.exam_id, e.exam_title, s.subject_code, e.total_marks,
                   COUNT(r.result_id) AS attempts_count,
                   SUM(CASE WHEN r.result_status = 'pass' THEN 1 ELSE 0 END) AS pass_count,
                   AVG(r.percentage) AS avg_percentage
            FROM exams e
            LEFT JOIN subjects s ON e.subject_id = s.subject_id
            LEFT JOIN exam_attempts ea ON e.exam_id = ea.exam_id
            LEFT JOIN results r ON ea.attempt_id = r.attempt_id
            WHERE e.teacher_id = %s
            GROUP BY e.exam_id, e.exam_title, s.subject_code, e.total_marks
            ORDER BY e.created_at DESC;
            """,
            (teacher_id,),
            fetch='all'
        ) or []

        # Student results strictly for this teacher's exams
        query = """
            SELECT r.*, ea.started_at, ea.submitted_at, ea.status AS attempt_status,
                   u.full_name AS student_name, u.username AS student_username,
                   e.exam_title, e.exam_id, s.subject_code
            FROM results r
            JOIN exam_attempts ea ON r.attempt_id = ea.attempt_id
            JOIN users u ON ea.student_id = u.user_id
            JOIN exams e ON ea.exam_id = e.exam_id
            LEFT JOIN subjects s ON e.subject_id = s.subject_id
            WHERE e.teacher_id = %s
        """
        params = [teacher_id]

        if exam_filter != 'all' and exam_filter.isdigit():
            query += " AND e.exam_id = %s"
            params.append(int(exam_filter))

        if search_q:
            query += " AND (u.full_name LIKE %s OR u.username LIKE %s OR e.exam_title LIKE %s)"
            like_val = f"%{search_q}%"
            params.extend([like_val, like_val, like_val])

        query += " ORDER BY r.generated_at DESC;"
        results_rows = execute_query(query, tuple(params), fetch='all') or []

        return render_template(
            'teacher_results.html',
            my_exams=my_exams,
            exam_summaries=exam_summaries,
            results_rows=results_rows,
            exam_filter=exam_filter,
            search_q=search_q
        )
    except Exception as e:
        flash(log_and_safe_message(e, "Unable to load student results right now."), "danger")
        return render_template('teacher_results.html', my_exams=[], exam_summaries=[], results_rows=[], exam_filter='all', search_q='')
