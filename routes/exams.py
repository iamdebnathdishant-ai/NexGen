"""
Live Examination Engine & Server-Side Automatic Evaluation.
Enforces:
- Strict student role & eligibility (approved + published + schedule window)
- Server-computed countdown timer (immune to client tampering / refresh)
- AJAX auto-save to MySQL student_answers (without exposing is_correct)
- Automatic submission on timer expiration & idempotent evaluation into results
"""
from datetime import datetime, timedelta
from flask import Blueprint, render_template, request, session, redirect, url_for, flash, jsonify
from utils.helpers import student_required, calculate_percentage, group_options_by_question, log_and_safe_message
from utils.database import execute_query

exams_bp = Blueprint('exams', __name__, url_prefix='/exams')

PASSING_PERCENTAGE = 40.0


def _compute_remaining_seconds(attempt, exam):
    """
    Calculate remaining exam time strictly from server timestamps.
    Respects both attempt duration (started_at + duration_minutes) and exam end_time.
    """
    now_dt = datetime.now()
    started_at = attempt['started_at']
    duration_deadline = started_at + timedelta(minutes=int(exam['duration_minutes']))

    if exam.get('end_time'):
        effective_deadline = min(duration_deadline, exam['end_time'])
    else:
        effective_deadline = duration_deadline

    remaining = int((effective_deadline - now_dt).total_seconds())
    return max(0, remaining)


def finalize_and_evaluate_attempt(attempt_id, submission_status='submitted'):
    """
    Evaluate all saved student answers against correct options on the server,
    update student_answers (is_correct, marks_obtained), mark attempt submitted,
    and persist the final score into results (idempotent).
    """
    attempt = execute_query("SELECT * FROM exam_attempts WHERE attempt_id = %s;", (attempt_id,), fetch='one')
    if not attempt:
        return None

    # Idempotency: if already evaluated, return existing result
    existing_result = execute_query("SELECT * FROM results WHERE attempt_id = %s;", (attempt_id,), fetch='one')
    if existing_result and attempt['status'] in ('submitted', 'auto_submitted'):
        return existing_result

    exam_id = attempt['exam_id']

    # Fetch all questions for this exam
    questions = execute_query(
        "SELECT question_id, marks FROM questions WHERE exam_id = %s;",
        (exam_id,),
        fetch='all'
    ) or []

    # Fetch correct option_ids server-side ONLY during evaluation
    correct_rows = execute_query(
        """
        SELECT o.question_id, o.option_id
        FROM options o
        JOIN questions q ON o.question_id = q.question_id
        WHERE q.exam_id = %s AND o.is_correct = 1;
        """,
        (exam_id,),
        fetch='all'
    ) or []
    correct_map = {r['question_id']: r['option_id'] for r in correct_rows}

    # Fetch student's saved answers
    saved_rows = execute_query(
        "SELECT answer_id, question_id, selected_option_id FROM student_answers WHERE attempt_id = %s;",
        (attempt_id,),
        fetch='all'
    ) or []
    saved_map = {r['question_id']: r for r in saved_rows}

    total_marks = 0.0
    obtained_marks = 0.0

    for q in questions:
        q_id = q['question_id']
        q_marks = float(q['marks'])
        total_marks += q_marks

        ans = saved_map.get(q_id)
        if ans and ans.get('selected_option_id') is not None:
            is_corr = 1 if ans['selected_option_id'] == correct_map.get(q_id) else 0
            awarded = q_marks if is_corr == 1 else 0.0
            obtained_marks += awarded

            execute_query(
                "UPDATE student_answers SET is_correct = %s, marks_obtained = %s WHERE answer_id = %s;",
                (is_corr, awarded, ans['answer_id']),
                commit=True
            )

    percentage = calculate_percentage(obtained_marks, total_marks)
    result_status = 'pass' if percentage >= PASSING_PERCENTAGE else 'fail'

    # Finalize attempt status
    if attempt['status'] == 'in_progress':
        final_status = 'auto_submitted' if submission_status == 'auto_submitted' else 'submitted'
        execute_query(
            "UPDATE exam_attempts SET submitted_at = NOW(), status = %s WHERE attempt_id = %s;",
            (final_status, attempt_id),
            commit=True
        )

    # Insert or update result record
    execute_query(
        """
        INSERT INTO results (attempt_id, total_marks, obtained_marks, percentage, result_status)
        VALUES (%s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
            total_marks = VALUES(total_marks),
            obtained_marks = VALUES(obtained_marks),
            percentage = VALUES(percentage),
            result_status = VALUES(result_status);
        """,
        (attempt_id, round(total_marks, 2), round(obtained_marks, 2), percentage, result_status),
        commit=True
    )

    # Clear temporary UI state from session
    session.pop(f'exam_ui_{attempt_id}', None)

    return execute_query("SELECT * FROM results WHERE attempt_id = %s;", (attempt_id,), fetch='one')


def _get_published_exam_or_redirect(exam_id):
    """Load exam only if approved and published on the official date sheet."""
    exam = execute_query(
        """
        SELECT e.*, s.subject_name, s.subject_code,
               (SELECT COUNT(*) FROM questions q WHERE q.exam_id = e.exam_id) AS question_count
        FROM exams e
        LEFT JOIN subjects s ON e.subject_id = s.subject_id
        WHERE e.exam_id = %s AND e.status = 'approved' AND e.is_datesheet_published = 1;
        """,
        (exam_id,),
        fetch='one'
    )
    return exam


@exams_bp.route('/')
@student_required
def exam_list():
    return redirect(url_for('student.dashboard'))


@exams_bp.route('/<int:exam_id>/instructions')
@student_required
def instructions(exam_id):
    student_id = session.get('user_id')
    now_dt = datetime.now()

    exam = _get_published_exam_or_redirect(exam_id)
    if not exam:
        flash("This examination is not available or has not been published yet.", "danger")
        return redirect(url_for('student.dashboard'))

    # Check existing attempt
    attempt = execute_query(
        "SELECT * FROM exam_attempts WHERE exam_id = %s AND student_id = %s LIMIT 1;",
        (exam_id, student_id),
        fetch='one'
    )
    if attempt and attempt['status'] in ('submitted', 'auto_submitted'):
        flash("You have already completed this examination. Viewing your result.", "info")
        return redirect(url_for('results.view_result', attempt_id=attempt['attempt_id']))

    # Eligibility check
    eligible = True
    eligibility_reason = None

    if exam['question_count'] == 0:
        eligible = False
        eligibility_reason = "This examination has no questions configured."
    elif attempt and attempt['status'] == 'in_progress':
        if _compute_remaining_seconds(attempt, exam) <= 0:
            finalize_and_evaluate_attempt(attempt['attempt_id'], 'auto_submitted')
            flash("Your examination time has expired. Your responses have been automatically submitted.", "warning")
            return redirect(url_for('results.view_result', attempt_id=attempt['attempt_id']))
        eligible = True
    else:
        if exam.get('start_time') and now_dt < exam['start_time']:
            eligible = False
            eligibility_reason = f"This examination opens on {exam['start_time'].strftime('%d %b %Y at %I:%M %p')}."
        elif exam.get('end_time') and now_dt > exam['end_time']:
            eligible = False
            eligibility_reason = "The scheduled examination window has closed."

    return render_template(
        'instructions.html',
        exam=exam,
        exam_id=exam_id,
        attempt=attempt,
        eligible=eligible,
        eligibility_reason=eligibility_reason
    )


@exams_bp.route('/<int:exam_id>/start', methods=['POST'])
@student_required
def start_exam(exam_id):
    return redirect(url_for('exams.take_exam', exam_id=exam_id))


@exams_bp.route('/<int:exam_id>/take')
@student_required
def take_exam(exam_id):
    student_id = session.get('user_id')
    now_dt = datetime.now()

    exam = _get_published_exam_or_redirect(exam_id)
    if not exam:
        flash("Access denied. Examination is either unapproved, unpublished, or does not exist.", "danger")
        return redirect(url_for('student.dashboard'))

    if exam['question_count'] == 0:
        flash("Cannot start examination because it contains no questions.", "danger")
        return redirect(url_for('student.dashboard'))

    # Check existing attempt
    attempt = execute_query(
        "SELECT * FROM exam_attempts WHERE exam_id = %s AND student_id = %s LIMIT 1;",
        (exam_id, student_id),
        fetch='one'
    )

    if attempt:
        if attempt['status'] in ('submitted', 'auto_submitted'):
            flash("You have already submitted this examination.", "info")
            return redirect(url_for('results.view_result', attempt_id=attempt['attempt_id']))
    else:
        # Enforce schedule eligibility before creating a new attempt
        if exam.get('start_time') and now_dt < exam['start_time']:
            flash(f"Examination has not started yet. Scheduled for {exam['start_time'].strftime('%d %b %Y, %I:%M %p')}.", "warning")
            return redirect(url_for('exams.instructions', exam_id=exam_id))
        if exam.get('end_time') and now_dt > exam['end_time']:
            flash("Examination window has closed. You can no longer start this test.", "danger")
            return redirect(url_for('student.dashboard'))

    try:
        attempt_id = execute_query(
            "INSERT INTO exam_attempts (exam_id, student_id, started_at, status) VALUES (%s, %s, NOW(), 'in_progress');",
            (exam_id, student_id),
            commit=True
        )
        attempt = execute_query("SELECT * FROM exam_attempts WHERE attempt_id = %s;", (attempt_id,), fetch='one')
    except Exception:
        # Handle concurrent double-click race by loading existing attempt
        attempt = execute_query(
            "SELECT * FROM exam_attempts WHERE exam_id = %s AND student_id = %s LIMIT 1;",
            (exam_id, student_id),
            fetch='one'
        )
        if not attempt:
            flash("Unable to initialize examination session. Please try again.", "danger")
            return redirect(url_for('student.dashboard'))

    # Server-side countdown check
    remaining_seconds = _compute_remaining_seconds(attempt, exam)
    if remaining_seconds <= 0:
        finalize_and_evaluate_attempt(attempt['attempt_id'], 'auto_submitted')
        flash("Time expired! Your examination has been automatically submitted and evaluated.", "warning")
        return redirect(url_for('results.view_result', attempt_id=attempt['attempt_id']))

    # Fetch questions & options WITHOUT is_correct in 2 queries (strict security + no N+1)
    questions_rows = execute_query(
        "SELECT question_id, exam_id, question_text, marks FROM questions WHERE exam_id = %s ORDER BY question_id ASC;",
        (exam_id,),
        fetch='all'
    ) or []
    options_by_q = group_options_by_question(exam_id, include_correct=False)

    questions_payload = []
    for idx, q in enumerate(questions_rows, start=1):
        opts = options_by_q.get(q['question_id'], [])
        questions_payload.append({
            'number': idx,
            'question_id': q['question_id'],
            'question_text': q['question_text'],
            'marks': float(q['marks']),
            'options': [{'option_id': o['option_id'], 'option_text': o['option_text']} for o in opts]
        })

    # Load saved answers from MySQL
    saved_rows = execute_query(
        "SELECT question_id, selected_option_id FROM student_answers WHERE attempt_id = %s;",
        (attempt['attempt_id'],),
        fetch='all'
    ) or []
    saved_answers = {str(r['question_id']): r['selected_option_id'] for r in saved_rows if r['selected_option_id'] is not None}

    # Load UI palette state (marked & visited) from session
    ui_state = session.get(f"exam_ui_{attempt['attempt_id']}", {'marked': [], 'visited': []})

    return render_template(
        'exam.html',
        exam=exam,
        attempt=attempt,
        questions=questions_payload,
        saved_answers=saved_answers,
        ui_state=ui_state,
        remaining_seconds=remaining_seconds
    )


@exams_bp.route('/<int:exam_id>/time', methods=['GET'])
@student_required
def sync_time(exam_id):
    """Server-truth timer sync endpoint."""
    student_id = session.get('user_id')
    exam = _get_published_exam_or_redirect(exam_id)
    attempt = execute_query(
        "SELECT * FROM exam_attempts WHERE exam_id = %s AND student_id = %s LIMIT 1;",
        (exam_id, student_id),
        fetch='one'
    )
    if not exam or not attempt:
        return jsonify({'error': 'Active attempt not found.'}), 404

    if attempt['status'] in ('submitted', 'auto_submitted'):
        return jsonify({'expired': True, 'remaining_seconds': 0, 'redirect_url': url_for('results.view_result', attempt_id=attempt['attempt_id'])})

    remaining = _compute_remaining_seconds(attempt, exam)
    if remaining <= 0:
        finalize_and_evaluate_attempt(attempt['attempt_id'], 'auto_submitted')
        return jsonify({'expired': True, 'remaining_seconds': 0, 'redirect_url': url_for('results.view_result', attempt_id=attempt['attempt_id'])})

    return jsonify({'expired': False, 'remaining_seconds': remaining})


@exams_bp.route('/<int:exam_id>/save-answer', methods=['POST'])
@student_required
def save_answer(exam_id):
    """AJAX endpoint to persist student answers and palette state cleanly in MySQL."""
    student_id = session.get('user_id')
    data = request.get_json(silent=True) or {}

    exam = _get_published_exam_or_redirect(exam_id)
    attempt = execute_query(
        "SELECT * FROM exam_attempts WHERE exam_id = %s AND student_id = %s LIMIT 1;",
        (exam_id, student_id),
        fetch='one'
    )
    if not exam or not attempt:
        return jsonify({'success': False, 'error': 'Active examination attempt not found.'}), 404

    if attempt['status'] in ('submitted', 'auto_submitted'):
        return jsonify({'success': False, 'expired': True, 'redirect_url': url_for('results.view_result', attempt_id=attempt['attempt_id'])})

    # Server timer validation BEFORE accepting answer
    remaining = _compute_remaining_seconds(attempt, exam)
    if remaining <= 0:
        finalize_and_evaluate_attempt(attempt['attempt_id'], 'auto_submitted')
        return jsonify({'success': False, 'expired': True, 'redirect_url': url_for('results.view_result', attempt_id=attempt['attempt_id'])})

    question_id = data.get('question_id')
    selected_option_id = data.get('selected_option_id')

    if question_id is not None:
        try:
            question_id = int(question_id)
        except (ValueError, TypeError):
            return jsonify({'success': False, 'error': 'Invalid question identifier.'}), 400

        # Validate question belongs to this exam
        q_valid = execute_query(
            "SELECT question_id FROM questions WHERE question_id = %s AND exam_id = %s;",
            (question_id, exam_id),
            fetch='one'
        )
        if not q_valid:
            return jsonify({'success': False, 'error': 'Invalid question for this examination.'}), 400

        if selected_option_id is None or selected_option_id == '':
            # Clear response
            execute_query(
                "DELETE FROM student_answers WHERE attempt_id = %s AND question_id = %s;",
                (attempt['attempt_id'], question_id),
                commit=True
            )
        else:
            try:
                selected_option_id = int(selected_option_id)
            except (ValueError, TypeError):
                return jsonify({'success': False, 'error': 'Invalid option selection.'}), 400

            # Validate option belongs to this question
            opt_valid = execute_query(
                "SELECT option_id FROM options WHERE option_id = %s AND question_id = %s;",
                (selected_option_id, question_id),
                fetch='one'
            )
            if not opt_valid:
                return jsonify({'success': False, 'error': 'Invalid option for this question.'}), 400

            # Upsert using unique key (attempt_id, question_id)
            execute_query(
                """
                INSERT INTO student_answers (attempt_id, question_id, selected_option_id)
                VALUES (%s, %s, %s)
                ON DUPLICATE KEY UPDATE
                    selected_option_id = VALUES(selected_option_id),
                    answered_at = NOW();
                """,
                (attempt['attempt_id'], question_id, selected_option_id),
                commit=True
            )

    # Persist marked & visited palette state in session
    if 'marked' in data or 'visited' in data:
        ui_key = f"exam_ui_{attempt['attempt_id']}"
        cur_ui = session.get(ui_key, {'marked': [], 'visited': []})
        if isinstance(data.get('marked'), list):
            cur_ui['marked'] = [int(x) for x in data['marked'] if str(x).isdigit()]
        if isinstance(data.get('visited'), list):
            cur_ui['visited'] = [int(x) for x in data['visited'] if str(x).isdigit()]
        session[ui_key] = cur_ui

    ans_count = execute_query(
        "SELECT COUNT(*) AS cnt FROM student_answers WHERE attempt_id = %s AND selected_option_id IS NOT NULL;",
        (attempt['attempt_id'],),
        fetch='one'
    )['cnt']

    return jsonify({
        'success': True,
        'remaining_seconds': remaining,
        'answered_count': ans_count
    })


@exams_bp.route('/<int:exam_id>/submit', methods=['POST'])
@student_required
def submit_exam(exam_id):
    """Finalize attempt (manual or auto-timeout) and trigger automatic evaluation."""
    student_id = session.get('user_id')
    is_json = request.is_json

    exam = _get_published_exam_or_redirect(exam_id)
    attempt = execute_query(
        "SELECT * FROM exam_attempts WHERE exam_id = %s AND student_id = %s LIMIT 1;",
        (exam_id, student_id),
        fetch='one'
    )
    if not exam or not attempt:
        if is_json:
            return jsonify({'success': False, 'error': 'Attempt not found.'}), 404
        flash("Examination attempt not found.", "danger")
        return redirect(url_for('student.dashboard'))

    result_url = url_for('results.view_result', attempt_id=attempt['attempt_id'])

    if attempt['status'] in ('submitted', 'auto_submitted'):
        if is_json:
            return jsonify({'success': True, 'redirect_url': result_url})
        return redirect(result_url)

    remaining = _compute_remaining_seconds(attempt, exam)
    req_auto = (request.get_json(silent=True) or {}).get('auto') if is_json else request.form.get('auto')
    submission_status = 'auto_submitted' if (remaining <= 0 or str(req_auto) == '1') else 'submitted'

    finalize_and_evaluate_attempt(attempt['attempt_id'], submission_status)

    if is_json:
        return jsonify({'success': True, 'redirect_url': result_url})

    if submission_status == 'auto_submitted':
        flash("Time expired! Your examination was automatically submitted and graded.", "warning")
    else:
        flash("Examination submitted successfully! Your result is ready.", "success")
    return redirect(result_url)
