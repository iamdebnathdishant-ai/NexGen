# NexGen – Online Examination Platform

**NexGen** is a full-stack, role-governed Online Examination System built with **Python (Flask)**, **MySQL**, **HTML5**, **CSS3**, and **JavaScript**. Designed as an academic college examination platform for Diploma in Computer Science & Engineering, it models a realistic three-tier examination workflow involving Administrators, Faculty/Teachers, and Student Candidates.

---

## 1. Project Introduction

Conducting departmental MCQ assessments manually consumes significant faculty time and introduces grading delays and paper-leakage risks. **NexGen** streamlines the complete assessment lifecycle in one web application:

- **Teachers** author question papers, configure multiple-choice questions, and submit completed papers for review.
- **Administrators** inspect submitted question papers, approve or reject them with constructive feedback, schedule examination windows, publish the official Date Sheet, and manage student and faculty accounts.
- **Students** view approved, published examinations on their portal and official Date Sheet, complete server-timed assessments in a distraction-free workspace, and receive instant automatically evaluated report cards.

---

## 2. Project Objectives

1. Digitize departmental MCQ examinations with reliable server-side timer enforcement and automatic submission.
2. Enforce strict three-role governance (`Admin`, `Teacher`, `Student`) on the backend rather than relying on frontend checks.
3. Prevent paper tampering by locking submitted papers during administrative review and concealing answer keys until after submission.
4. Separate question paper approval from official Date Sheet publication.
5. Provide accessible **Light Mode** (Warm Ivory & Forest Green) and **Dark Mode** (Charcoal & Forest Emerald) themes across desktop, tablet, and mobile devices.

---

## 3. Features

- **Three-Role Authentication & Profile Management**: Secure registration, sign-in, Werkzeug `scrypt` password hashing, session validation, and self-service profile/password updates.
- **Teacher Question Paper & MCQ Builder**: Create drafts, edit paper metadata, add/edit/delete 4-option MCQs with per-question marks, auto-calculate total marks, submit for approval (locks editing), revise rejected papers using Admin feedback, and monitor student scores.
- **Admin Governance Console**:
  - Live MySQL dashboard statistics (students, teachers, pending reviews, pass rate).
  - Question Paper Review Center (inspect full question papers, approve or reject with mandatory feedback).
  - Scheduling & Date Sheet Management (assign start/end windows and explicitly toggle publication).
  - Student & Teacher User Management (create accounts, update roles, safe deletion).
  - Filterable Results & Performance Analytics.
- **Student Portal & Live Examination Engine**:
  - Official printable Date Sheet with subject and schedule filters.
  - Strict eligibility enforcement (`status = 'approved' AND is_datesheet_published = 1` within schedule window).
  - Distraction-free exam screen with 5-state numbered Question Navigation Palette (`Not Visited`, `Not Answered`, `Answered`, `Marked for Review`, `Answered & Marked`).
  - Real-time AJAX auto-save (`student_answers`), browser-refresh persistence, server-truth countdown timer, confirmation modal, and automatic evaluation (`40%` pass threshold) into `results`.

---

## 4. Technologies Used

| Layer | Technology |
| :--- | :--- |
| **Backend Framework** | Python 3.13, Flask 3.1 |
| **Production WSGI** | Gunicorn (Linux/PaaS) & Waitress (Windows/Cross-Platform) |
| **Security & CSRF** | Flask-WTF (`CSRFProtect`), Werkzeug (`scrypt` hashing), `ProxyFix` |
| **Database** | MySQL 8.0 (`mysql-connector-python` with connection pooling) |
| **Configuration** | `python-dotenv` (`.env` environment isolation) |
| **Frontend** | HTML5, Semantic CSS3 (Custom Variables), Vanilla JavaScript (ES6+), FontAwesome 6, SVG Brand Assets |

---

## 5. System Requirements

- **Operating System**: Windows 10/11, macOS, or Linux
- **Python**: Python 3.10 or higher (tested on Python 3.13)
- **Database Server**: MySQL Server 8.0+
- **Browser**: Modern web browser (Chrome, Edge, Firefox, Safari)

---

## 6. Project Folder Structure

```text
Online Examination System/
│
├── app.py                        # Flask app factory, CSRF setup, security headers & error handlers
├── wsgi.py                       # Production WSGI entrypoint (Gunicorn / Waitress)
├── config.py                     # Environment-driven configuration, MySQL URL & cookie/CSRF settings
├── database.sql                  # Synchronized MySQL 8.0 schema & safe seed data
├── requirements.txt              # Python package dependencies (including WSGI servers)
├── Procfile                      # Cloud PaaS process declaration (Gunicorn)
├── render.yaml                   # Render deployment blueprint (environment secrets via dashboard)
├── .env.example                  # Sample environment configuration template
├── .gitignore                    # Excludes .env, caches, IDE files, and backups
├── README.md                     # Project documentation & deployment guide
│
├── routes/                       # Modular Flask Blueprints
│   ├── __init__.py
│   ├── auth.py                   # Login, student registration & logout
│   ├── admin.py                  # Paper review, datesheet scheduling, users & analytics
│   ├── teacher.py                # Paper drafting, MCQ builder/editor & student results
│   ├── student.py                # Student dashboard, official date sheet & profile
│   ├── exams.py                  # Live exam engine, server timer, AJAX save & auto-evaluation
│   └── results.py                # Authorized post-submission report cards & breakdown
│
├── templates/                    # Jinja2 HTML5 Templates
│   ├── base.html                 # Dual layout shell (Public navbar vs. Role-based Sidebar + Exam focus)
│   ├── index.html                # Landing page
│   ├── login.html                # Sign-in page
│   ├── register.html             # Student registration page
│   ├── profile.html              # Account profile & password management
│   ├── admin_dashboard.html      # Admin overview & pending review queue
│   ├── admin_review_papers.html  # Question paper review list
│   ├── admin_review_paper.html   # Question paper inspection & approve/reject controls
│   ├── admin_datesheet.html      # Exam scheduling & Date Sheet publication
│   ├── admin_results.html        # Department results & analytics
│   ├── admin_users.html          # Student & faculty user management
│   ├── teacher_dashboard.html    # Teacher paper management console
│   ├── teacher_create_paper.html # Draft paper creation form
│   ├── teacher_exam_editor.html  # Interactive MCQ builder & submission panel
│   ├── teacher_edit_question.html# Edit existing MCQ question & options
│   ├── teacher_results.html      # Teacher student performance monitor
│   ├── student_dashboard.html    # Candidate dashboard & exam history
│   ├── datesheet.html            # Printable official examination date sheet
│   ├── instructions.html         # Pre-exam rules & eligibility check
│   ├── exam.html                 # Distraction-free live examination workspace
│   └── results.html              # Report card & question-by-question answer review
│
├── static/
│   ├── css/
│   │   └── style.css             # Forest Green, Warm Ivory & Charcoal Light/Dark CSS system
│   ├── js/
│   │   ├── main.js               # Theme toggle, mobile sidebar drawer & UI helpers
│   │   └── exam.js               # Live exam navigation, AJAX auto-save & server-synced timer
│   └── images/
│       ├── favicon.svg           # Geometric NexGen SVG favicon
│       └── logo.svg              # NexGen brand lockup
│
├── utils/
│   ├── __init__.py
│   ├── database.py               # Parameterized MySQL query executor & connection tester
│   └── helpers.py                # Strict role decorators & active session validation
│
└── test_*.py                     # Automated verification & security test suites
```

---

## 7. Database Setup Instructions

1. Ensure **MySQL Server 8.0+** is running on your system.
2. Import `database.sql` using MySQL Workbench or the MySQL CLI from inside the project directory:
   ```sql
   SOURCE database.sql;
   ```
   This safely creates the `online_examination_system` database (if missing) along with all 8 relational tables (`users`, `subjects`, `exams`, `questions`, `options`, `exam_attempts`, `student_answers`, `results`), foreign keys, unique constraints, and starter subjects/accounts.

---

## 8. Python Environment Setup

Create and activate a virtual environment inside the project folder:

**Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**macOS / Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
```

---

## 9. Installation Instructions

1. **Install Python dependencies:**
   ```bash
   pip install -r requirements.txt
   ```
2. **Create your `.env` file** by copying `.env.example`:
   ```bash
   cp .env.example .env
   ```
   Update `.env` with your local MySQL credentials and a unique random `SECRET_KEY`:
   ```ini
   MYSQL_HOST=localhost
   MYSQL_PORT=3306
   MYSQL_USER=root
   MYSQL_PASSWORD=your_mysql_password
   MYSQL_DB=online_examination_system
   SECRET_KEY=replace_with_a_long_random_secret_key
   ```
3. **Verify database connectivity:**
   ```bash
   python test_connection.py
   ```

---

## 10. How to Run the Project

### Local Development
```bash
python app.py
```

### Production WSGI (Local Windows / Linux Verification)
```bash
# Windows or Cross-Platform:
waitress-serve --listen=127.0.0.1:8000 wsgi:app

# Linux / macOS:
gunicorn wsgi:app --bind 0.0.0.0:8000 --workers 2 --threads 4
```

Open your browser and visit `http://127.0.0.1:5000` (dev) or `http://127.0.0.1:8000` (WSGI).

To run all automated verification & regression suites:
```bash
python test_connection.py
python test_phase2.py
python test_phase3.py
python test_phase4.py
python test_teacher_workflow.py
python test_phase5_security.py
python test_phase6_qa.py
```

---

## 10.1 Public Deployment Guide (Render / Railway / Cloud Hosting)

> **Important Security Notice**: Never run Flask's built-in development server (`debug=True`) in public production, never expose a local development MySQL port to the public internet, and never commit `.env` or real database credentials to GitHub.

1. **Provision Managed Remote MySQL 8.0**:
   - Create a managed MySQL instance on **Aiven**, **Railway**, **Clever Cloud**, or **DigitalOcean/AWS RDS**.
   - Import [database.sql](database.sql) into your cloud database.
2. **Deploy the Flask Web Service** (e.g., **Render** via [render.yaml](render.yaml) or **Railway** via [Procfile](Procfile)):
   - Connect your GitHub repository.
   - Build Command: `pip install -r requirements.txt`
   - Start Command: `gunicorn wsgi:app --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 60`
   - Health Check Path: `/api/status`
3. **Configure Cloud Environment Variables** (in your host dashboard):
   - `FLASK_DEBUG=False`
   - `SESSION_COOKIE_SECURE=True` *(requires HTTPS)*
   - `USE_PROXY_FIX=True`
   - `SECRET_KEY=<generate a long cryptographic random string>`
   - `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_DB` *(or `MYSQL_URL`)*
   - Optional: `MYSQL_SSL_CA` if your cloud MySQL provider enforces TLS certificate verification.

---

## 11. User Roles and Permissions

| Capability | Admin | Teacher | Student |
| :--- | :---: | :---: | :---: |
| Manage Students & Teachers | Yes | No | No |
| Create / Edit Draft Question Papers & MCQs | No | Yes (own drafts) | No |
| Submit Question Paper for Approval (Locks Paper) | No | Yes | No |
| Inspect, Approve, or Reject Papers with Feedback | Yes | No | No |
| Schedule Exams & Publish Official Date Sheet | Yes | No | No |
| View Official Published Date Sheet | Yes | Yes | Yes |
| Attempt Approved & Scheduled Examinations | No | No | Yes |
| View Results & Analytics | All Exams | Own Exams | Own Attempts |

---

## 12. Screenshots

> *Add project screenshots to `static/images/screenshots/` before publishing to your portfolio and update the links below:*

- **Landing Page (Light & Dark Themes)**: `![Landing Page](static/images/screenshots/landing.png)`
- **Admin Governance Console & Paper Review**: `![Admin Console](static/images/screenshots/admin_dashboard.png)`
- **Teacher Question Paper & MCQ Builder**: `![Teacher Builder](static/images/screenshots/teacher_editor.png)`
- **Student Live Examination Workspace**: `![Live Exam](static/images/screenshots/live_exam.png)`
- **Automated Evaluation Report Card**: `![Result Report](static/images/screenshots/results.png)`

---

## 13. Security Features

- **CSRF Protection**: Global Flask-WTF `CSRFProtect` across all `POST`, `PUT`, `PATCH`, and `DELETE` endpoints, including `X-CSRFToken` headers on AJAX exam requests.
- **Password Security**: Passwords hashed using Werkzeug `scrypt` (`generate_password_hash` / `check_password_hash`) with zero plain-text storage.
- **SQL Injection Prevention**: Every database operation uses parameterized `%s` queries via `utils/database.py`.
- **Server-Side RBAC & Session Validation**: `@admin_required`, `@teacher_required`, and `@student_required` verify active database user records and enforce role boundaries on every request.
- **Examination Integrity**:
  - `options.is_correct` is never queried or returned to students prior to final submission.
  - Remaining time is computed on the server from `exam_attempts.started_at`, `exams.duration_minutes`, and `exams.end_time`.
  - Expired attempts auto-submit cleanly; duplicate submissions are prevented idempotently.
- **HTTP Security Headers & Secret Isolation**: Sets `X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, `Referrer-Policy`, `Cache-Control: no-store` for authenticated pages, and excludes `.env` via `.gitignore`.

---

## 14. Future Enhancements

- Support for descriptive/short-answer questions alongside MCQs.
- Bulk question import via CSV / Excel templates for faculty.
- Exportable PDF mark sheets and department-level analytics charts.
- Optional question randomization and option shuffling per student attempt.
- Email notifications for Date Sheet publication and paper approval status.
