"""
Results & Evaluation Breakdown Routes.
Enforces strict ownership/role checks and never exposes answers prior to submission.
"""
from flask import Blueprint, render_template, session, redirect, url_for, flash
from utils.helpers import login_required, group_options_by_question, log_and_safe_message
from utils.database import execute_query

results_bp = Blueprint('results', __name__, url_prefix='/results')


@results_bp.route('/<int:attempt_id>')
@login_required
def view_result(attempt_id):
    user_id = session.get('user_id')
    role = session.get('role')

    try:
        record = execute_query(
            """
            SELECT ea.*, e.exam_title, e.duration_minutes, e.teacher_id, e.total_marks AS exam_total_marks,
                   s.subject_name, s.subject_code,
                   u.full_name AS student_name, u.username AS student_username, u.email AS student_email,
                   r.result_id, r.total_marks, r.obtained_marks, r.percentage, r.result_status, r.generated_at
            FROM exam_attempts ea
            JOIN exams e ON ea.exam_id = e.exam_id
            JOIN users u ON ea.student_id = u.user_id
            LEFT JOIN subjects s ON e.subject_id = s.subject_id
            LEFT JOIN results r ON ea.attempt_id = r.attempt_id
            WHERE ea.attempt_id = %s;
            """,
            (attempt_id,),
            fetch='one'
        )

        if not record:
            flash("Examination result not found.", "danger")
            return redirect(url_for('student.dashboard' if role == 'student' else f'{role}.dashboard'))

        # Strict authorization check
        if role == 'student' and record['student_id'] != user_id:
            flash("Access denied. You can only view your own examination results.", "danger")
            return redirect(url_for('student.dashboard'))
        if role == 'teacher' and record['teacher_id'] != user_id:
            flash("Access denied. You can only view results for your own examinations.", "danger")
            return redirect(url_for('teacher.dashboard'))

        # Never reveal question review or answer key if attempt is not submitted
        if record['status'] == 'in_progress':
            flash("This examination is still in progress. Submit your exam to view results.", "warning")
            if role == 'student':
                return redirect(url_for('exams.take_exam', exam_id=record['exam_id']))
            return redirect(url_for('admin.dashboard' if role == 'admin' else 'teacher.dashboard'))

        # Fetch question-by-question breakdown (safe ONLY after submission)
        questions = execute_query(
            "SELECT * FROM questions WHERE exam_id = %s ORDER BY question_id ASC;",
            (record['exam_id'],),
            fetch='all'
        ) or []

        answers_rows = execute_query(
            "SELECT * FROM student_answers WHERE attempt_id = %s;",
            (attempt_id,),
            fetch='all'
        ) or []
        answers_map = {a['question_id']: a for a in answers_rows}
        options_by_q = group_options_by_question(record['exam_id'], include_correct=True)

        correct_count = 0
        incorrect_count = 0
        unanswered_count = 0

        breakdown = []
        for idx, q in enumerate(questions, start=1):
            opts = options_by_q.get(q['question_id'], [])
            ans = answers_map.get(q['question_id'])
            selected_opt_id = ans['selected_option_id'] if ans else None

            if selected_opt_id is None:
                unanswered_count += 1
                state = 'unanswered'
            elif ans and ans['is_correct'] == 1:
                correct_count += 1
                state = 'correct'
            else:
                incorrect_count += 1
                state = 'incorrect'

            breakdown.append({
                'number': idx,
                'question_text': q['question_text'],
                'marks': float(q['marks']),
                'marks_obtained': float(ans['marks_obtained']) if ans else 0.0,
                'selected_option_id': selected_opt_id,
                'state': state,
                'options': opts
            })

        summary = {
            'total_questions': len(questions),
            'correct_count': correct_count,
            'incorrect_count': incorrect_count,
            'unanswered_count': unanswered_count
        }

        return render_template(
            'results.html',
            record=record,
            breakdown=breakdown,
            summary=summary
        )

    except Exception as e:
        flash(log_and_safe_message(e, "Unable to retrieve the examination result right now."), "danger")
        return redirect(url_for('student.dashboard' if role == 'student' else 'index'))
