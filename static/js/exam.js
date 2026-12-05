/**
 * NexGen – Live Examination Engine Script
 * Handles:
 * - Distraction-free MCQ navigation & direct palette switching
 * - 5-state question palette indicators (Not Visited, Not Answered, Answered, Marked, Answered & Marked)
 * - AJAX auto-save & restore across browser refreshes
 * - Server-synchronized countdown timer & automatic expiry submission
 * - Final confirmation modal with duplicate-submission protection
 */

document.addEventListener('DOMContentLoaded', () => {
    const configEl = document.getElementById('exam-bootstrap-data');
    if (!configEl) return;

    const csrfMeta = document.querySelector('meta[name="csrf-token"]');
    const csrfToken = csrfMeta ? csrfMeta.getAttribute('content') : '';

    const payload = JSON.parse(configEl.textContent);
    const examId = payload.exam_id;
    const questions = payload.questions || [];
    const answersMap = Object.assign({}, payload.saved_answers || {}); // { questionIdStr: optionId }
    const markedSet = new Set((payload.ui_state && payload.ui_state.marked ? payload.ui_state.marked : []).map(Number));
    const visitedSet = new Set((payload.ui_state && payload.ui_state.visited ? payload.ui_state.visited : []).map(Number));

    let currentIndex = 0;
    let remainingSeconds = Number(payload.remaining_seconds || 0);
    let isSubmitting = false;

    // DOM Elements
    const qNumberEl = document.getElementById('exam-q-number');
    const qMarksEl = document.getElementById('exam-q-marks');
    const qTextEl = document.getElementById('exam-q-text');
    const optionsContainer = document.getElementById('exam-options-container');
    const progressTextEl = document.getElementById('exam-progress-text');
    const timerDisplayEl = document.getElementById('exam-timer-display');
    const timerBoxEl = document.getElementById('exam-timer-box');
    const saveStatusEl = document.getElementById('exam-save-status');

    const prevBtn = document.getElementById('btn-prev-q');
    const nextBtn = document.getElementById('btn-next-q');
    const saveNextBtn = document.getElementById('btn-save-next');
    const markReviewBtn = document.getElementById('btn-mark-review');
    const clearRespBtn = document.getElementById('btn-clear-response');
    const openSubmitBtn = document.getElementById('btn-open-submit-modal');

    const modalEl = document.getElementById('submit-confirm-modal');
    const cancelSubmitBtn = document.getElementById('btn-cancel-submit');
    const confirmSubmitBtn = document.getElementById('btn-confirm-submit');
    const modalAnsweredEl = document.getElementById('modal-answered-count');
    const modalUnansweredEl = document.getElementById('modal-unanswered-count');
    const modalMarkedEl = document.getElementById('modal-marked-count');

    const paletteButtons = document.querySelectorAll('.palette-btn');

    if (questions.length === 0) return;

    // -------------------------------------------------------------------
    // 1. Helper: Format seconds as HH:MM:SS or MM:SS
    // -------------------------------------------------------------------
    function formatTime(totalSec) {
        const sec = Math.max(0, Math.floor(totalSec));
        const h = Math.floor(sec / 3600);
        const m = Math.floor((sec % 3600) / 60);
        const s = sec % 60;
        if (h > 0) {
            return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
        }
        return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
    }

    function updateTimerDisplay() {
        if (!timerDisplayEl) return;
        timerDisplayEl.textContent = formatTime(remainingSeconds);
        if (timerBoxEl) {
            if (remainingSeconds <= 300 && remainingSeconds > 60) {
                timerBoxEl.classList.add('timer-warning');
                timerBoxEl.classList.remove('timer-critical');
            } else if (remainingSeconds <= 60) {
                timerBoxEl.classList.remove('timer-warning');
                timerBoxEl.classList.add('timer-critical');
            } else {
                timerBoxEl.classList.remove('timer-warning', 'timer-critical');
            }
        }
    }

    // -------------------------------------------------------------------
    // 2. Question State & Palette Rendering
    // -------------------------------------------------------------------
    function getQuestionState(qId) {
        const qKey = String(qId);
        const isAnswered = answersMap[qKey] !== undefined && answersMap[qKey] !== null;
        const isMarked = markedSet.has(Number(qId));
        const isVisited = visitedSet.has(Number(qId));

        if (isAnswered && isMarked) return 'answered-marked';
        if (isMarked) return 'marked';
        if (isAnswered) return 'answered';
        if (isVisited) return 'not-answered';
        return 'not-visited';
    }

    function refreshPalette() {
        let answeredCount = 0;
        let markedCount = 0;

        questions.forEach(q => {
            const qKey = String(q.question_id);
            if (answersMap[qKey] !== undefined && answersMap[qKey] !== null) {
                answeredCount++;
            }
            if (markedSet.has(Number(q.question_id))) {
                markedCount++;
            }
        });

        if (progressTextEl) {
            progressTextEl.textContent = `${answeredCount} / ${questions.length} Answered`;
        }

        paletteButtons.forEach((btn, idx) => {
            const q = questions[idx];
            if (!q) return;
            const state = getQuestionState(q.question_id);
            btn.className = `palette-btn state-${state}` + (idx === currentIndex ? ' is-current' : '');
        });

        // Update legend summary counters if present
        const cntAnswered = document.getElementById('legend-cnt-answered');
        const cntUnanswered = document.getElementById('legend-cnt-unanswered');
        const cntMarked = document.getElementById('legend-cnt-marked');
        if (cntAnswered) cntAnswered.textContent = answeredCount;
        if (cntUnanswered) cntUnanswered.textContent = questions.length - answeredCount;
        if (cntMarked) cntMarked.textContent = markedCount;
    }

    // -------------------------------------------------------------------
    // 3. Render Current Question
    // -------------------------------------------------------------------
    function renderQuestion(index) {
        if (index < 0 || index >= questions.length) return;
        currentIndex = index;
        const q = questions[currentIndex];
        visitedSet.add(Number(q.question_id));

        qNumberEl.textContent = `Question ${q.number} of ${questions.length}`;
        qMarksEl.textContent = `${q.marks} ${q.marks === 1 ? 'Mark' : 'Marks'}`;
        qTextEl.textContent = q.question_text;

        const savedOptId = answersMap[String(q.question_id)];
        const labels = ['A', 'B', 'C', 'D'];
        optionsContainer.innerHTML = '';

        q.options.forEach((opt, optIdx) => {
            const isSelected = Number(savedOptId) === Number(opt.option_id);
            const btn = document.createElement('button');
            btn.type = 'button';
            btn.className = 'exam-option-card' + (isSelected ? ' selected' : '');
            btn.dataset.optionId = opt.option_id;

            const tagSpan = document.createElement('span');
            tagSpan.className = 'exam-opt-tag';
            tagSpan.textContent = labels[optIdx] || String(optIdx + 1);

            const textSpan = document.createElement('span');
            textSpan.className = 'exam-opt-text';
            textSpan.textContent = opt.option_text;

            const checkSpan = document.createElement('span');
            checkSpan.className = 'exam-opt-check';
            checkSpan.innerHTML = isSelected ? '<i class="fa-solid fa-circle-check"></i>' : '<i class="fa-regular fa-circle"></i>';

            btn.appendChild(tagSpan);
            btn.appendChild(textSpan);
            btn.appendChild(checkSpan);

            btn.addEventListener('click', () => selectOption(q.question_id, opt.option_id));
            optionsContainer.appendChild(btn);
        });

        // Update Mark for Review button label
        if (markReviewBtn) {
            const isMarked = markedSet.has(Number(q.question_id));
            markReviewBtn.innerHTML = isMarked
                ? '<i class="fa-solid fa-bookmark"></i> Unmark Review'
                : '<i class="fa-regular fa-bookmark"></i> Mark for Review';
            markReviewBtn.classList.toggle('btn-primary', isMarked);
            markReviewBtn.classList.toggle('btn-secondary', !isMarked);
        }

        // Prev / Next button states
        if (prevBtn) prevBtn.disabled = currentIndex === 0;
        if (nextBtn) nextBtn.disabled = currentIndex === questions.length - 1;

        refreshPalette();
    }

    // -------------------------------------------------------------------
    // 4. Persist Answer & Palette State to Server (AJAX)
    // -------------------------------------------------------------------
    function setSaveStatus(text, isError = false) {
        if (!saveStatusEl) return;
        saveStatusEl.textContent = text;
        saveStatusEl.style.color = isError ? 'var(--danger)' : 'var(--text-muted)';
    }

    async function persistToServer(questionId, selectedOptionId) {
        setSaveStatus('Saving...');
        try {
            const res = await fetch(`/exams/${examId}/save-answer`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': csrfToken
                },
                body: JSON.stringify({
                    question_id: questionId,
                    selected_option_id: selectedOptionId,
                    marked: Array.from(markedSet),
                    visited: Array.from(visitedSet)
                })
            });

            const data = await res.json();
            if (data.expired && data.redirect_url) {
                window.location.href = data.redirect_url;
                return;
            }
            if (data.success) {
                if (typeof data.remaining_seconds === 'number') {
                    remainingSeconds = data.remaining_seconds;
                    updateTimerDisplay();
                }
                setSaveStatus('All answers saved');
            } else {
                setSaveStatus(data.error || 'Sync warning', true);
            }
        } catch (err) {
            setSaveStatus('Connection issue - retrying on next action', true);
        }
    }

    function selectOption(questionId, optionId) {
        answersMap[String(questionId)] = optionId;
        renderQuestion(currentIndex);
        persistToServer(questionId, optionId);
    }

    // -------------------------------------------------------------------
    // 5. Button Event Handlers
    // -------------------------------------------------------------------
    if (prevBtn) {
        prevBtn.addEventListener('click', () => {
            if (currentIndex > 0) renderQuestion(currentIndex - 1);
        });
    }

    if (nextBtn) {
        nextBtn.addEventListener('click', () => {
            if (currentIndex < questions.length - 1) renderQuestion(currentIndex + 1);
        });
    }

    if (saveNextBtn) {
        saveNextBtn.addEventListener('click', () => {
            const q = questions[currentIndex];
            const val = answersMap[String(q.question_id)] ?? null;
            persistToServer(q.question_id, val);
            if (currentIndex < questions.length - 1) {
                renderQuestion(currentIndex + 1);
            }
        });
    }

    if (markReviewBtn) {
        markReviewBtn.addEventListener('click', () => {
            const q = questions[currentIndex];
            const qId = Number(q.question_id);
            if (markedSet.has(qId)) {
                markedSet.delete(qId);
            } else {
                markedSet.add(qId);
            }
            renderQuestion(currentIndex);
            const val = answersMap[String(q.question_id)] ?? null;
            persistToServer(q.question_id, val);
        });
    }

    if (clearRespBtn) {
        clearRespBtn.addEventListener('click', () => {
            const q = questions[currentIndex];
            delete answersMap[String(q.question_id)];
            renderQuestion(currentIndex);
            persistToServer(q.question_id, null);
        });
    }

    paletteButtons.forEach((btn, idx) => {
        btn.addEventListener('click', () => {
            renderQuestion(idx);
            const q = questions[idx];
            if (q) {
                persistToServer(null, null); // Sync visited state cleanly
            }
            if (window.innerWidth <= 960 && qNumberEl) {
                qNumberEl.scrollIntoView({ behavior: 'smooth', block: 'center' });
            }
        });
    });

    // -------------------------------------------------------------------
    // 6. Submission Confirmation Modal & Auto-Submit
    // -------------------------------------------------------------------
    async function submitExamination(isAuto = false) {
        if (isSubmitting) return;
        isSubmitting = true;

        if (confirmSubmitBtn) {
            confirmSubmitBtn.disabled = true;
            confirmSubmitBtn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Submitting...';
        }

        try {
            const res = await fetch(`/exams/${examId}/submit`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': csrfToken
                },
                body: JSON.stringify({ auto: isAuto ? 1 : 0 })
            });
            const data = await res.json();
            if (data.redirect_url) {
                window.location.href = data.redirect_url;
                return;
            }
        } catch (err) {
            // Fallback traditional form POST if fetch fails
            const fallbackForm = document.getElementById('exam-fallback-submit-form');
            if (fallbackForm) fallbackForm.submit();
        }
    }

    if (openSubmitBtn) {
        openSubmitBtn.addEventListener('click', () => {
            let answered = 0;
            questions.forEach(q => {
                if (answersMap[String(q.question_id)] !== undefined && answersMap[String(q.question_id)] !== null) {
                    answered++;
                }
            });
            if (modalAnsweredEl) modalAnsweredEl.textContent = answered;
            if (modalUnansweredEl) modalUnansweredEl.textContent = questions.length - answered;
            if (modalMarkedEl) modalMarkedEl.textContent = markedSet.size;
            if (modalEl) modalEl.classList.add('open');
        });
    }

    if (cancelSubmitBtn) {
        cancelSubmitBtn.addEventListener('click', () => {
            if (modalEl) modalEl.classList.remove('open');
        });
    }

    if (confirmSubmitBtn) {
        confirmSubmitBtn.addEventListener('click', () => submitExamination(false));
    }

    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape' && modalEl && modalEl.classList.contains('open')) {
            modalEl.classList.remove('open');
        }
    });

    // -------------------------------------------------------------------
    // 7. Server-Synced Countdown Loop
    // -------------------------------------------------------------------
    updateTimerDisplay();

    setInterval(() => {
        if (isSubmitting) return;
        if (remainingSeconds > 0) {
            remainingSeconds--;
            updateTimerDisplay();
        }
        if (remainingSeconds <= 0) {
            submitExamination(true);
        }
    }, 1000);

    async function syncWithServerClock() {
        if (isSubmitting) return;
        try {
            const res = await fetch(`/exams/${examId}/time`);
            const data = await res.json();
            if (data.expired && data.redirect_url) {
                window.location.href = data.redirect_url;
                return;
            }
            if (typeof data.remaining_seconds === 'number') {
                remainingSeconds = data.remaining_seconds;
                updateTimerDisplay();
                if (remainingSeconds <= 0) {
                    submitExamination(true);
                }
            }
        } catch (e) {}
    }

    // Sync with server clock every 20 seconds and whenever student returns to tab
    setInterval(syncWithServerClock, 20000);
    document.addEventListener('visibilitychange', () => {
        if (document.visibilityState === 'visible') {
            syncWithServerClock();
        }
    });

    // Initial render
    renderQuestion(0);
    persistToServer(null, null);
});
