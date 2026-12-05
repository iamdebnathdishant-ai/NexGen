"""
Application factory and main entry point for NexGen – Online Examination Platform.
Configures Flask-WTF CSRF protection, security headers, blueprints, ProxyFix, and error handlers.
"""
import os
from flask import Flask, render_template, jsonify, session, request, redirect, url_for, flash
from flask_wtf.csrf import CSRFProtect, CSRFError
from werkzeug.middleware.proxy_fix import ProxyFix
from config import Config
from utils.database import test_db_connection

csrf = CSRFProtect()


def _is_api_or_ajax_request():
    return (
        request.is_json
        or request.headers.get('X-Requested-With') == 'XMLHttpRequest'
        or request.path.startswith('/api/')
        or request.path.endswith('/save-answer')
        or request.path.endswith('/time')
    )


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    if Config.USE_PROXY_FIX:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)

    # Enable global CSRF protection across POST, PUT, PATCH, DELETE
    csrf.init_app(app)

    # Register blueprints
    from routes.auth import auth_bp
    from routes.admin import admin_bp
    from routes.teacher import teacher_bp
    from routes.student import student_bp
    from routes.exams import exams_bp
    from routes.results import results_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(teacher_bp)
    app.register_blueprint(student_bp)
    app.register_blueprint(exams_bp)
    app.register_blueprint(results_bp)

    # Context Processor for Global Template Variables
    @app.context_processor
    def inject_global_vars():
        return {
            'app_name': Config.APP_NAME,
            'app_tagline': Config.APP_TAGLINE,
            'college_name': Config.COLLEGE_NAME,
            'current_user': {
                'id': session.get('user_id'),
                'username': session.get('username'),
                'full_name': session.get('full_name'),
                'role': session.get('role')
            } if 'user_id' in session else None
        }

    # Security Headers on all responses
    @app.after_request
    def apply_security_headers(response):
        response.headers.setdefault('X-Content-Type-Options', 'nosniff')
        response.headers.setdefault('X-Frame-Options', 'SAMEORIGIN')
        response.headers.setdefault('Referrer-Policy', 'strict-origin-when-cross-origin')
        if 'user_id' in session:
            response.headers.setdefault('Cache-Control', 'no-store, no-cache, must-revalidate, max-age=0')
        return response

    # Landing Page Route
    @app.route('/')
    def index():
        return render_template('index.html')

    # System Status / Health Check API (sanitized — never exposes credentials)
    @app.route('/api/status')
    def api_status():
        db_ok, _ = test_db_connection()
        return jsonify({
            'status': 'healthy' if db_ok else 'attention_needed',
            'app_name': Config.APP_NAME,
            'database_connected': db_ok,
            'database_message': 'Connected' if db_ok else 'Database connection unavailable'
        })

    # CSRF Error Handler
    @app.errorhandler(CSRFError)
    def handle_csrf_error(e):
        if _is_api_or_ajax_request():
            return jsonify({'success': False, 'error': 'Security token missing or expired. Please refresh the page.'}), 400
        flash("Security validation failed (missing or expired CSRF token). Please try submitting the form again.", "danger")
        return redirect(request.referrer or url_for('index')), 400

    # HTTP & Service Error Handlers (never expose internal stack traces or DB credentials)
    @app.errorhandler(400)
    def bad_request(e):
        if _is_api_or_ajax_request():
            return jsonify({'success': False, 'error': 'Invalid request parameters.'}), 400
        return render_template('base.html', error_title="400 - Invalid Request",
                               error_msg="The submitted request could not be processed. Please verify your inputs and try again."), 400

    @app.errorhandler(403)
    def forbidden(e):
        if _is_api_or_ajax_request():
            return jsonify({'success': False, 'error': 'You do not have permission to perform this action.'}), 403
        return render_template('base.html', error_title="403 - Access Denied",
                               error_msg="You do not have permission to view or modify this resource."), 403

    @app.errorhandler(404)
    def page_not_found(e):
        if _is_api_or_ajax_request():
            return jsonify({'success': False, 'error': 'Requested resource was not found.'}), 404
        return render_template('base.html', error_title="404 - Page Not Found",
                               error_msg="The requested page could not be found. Please check the URL or return to your portal."), 404

    @app.errorhandler(405)
    def method_not_allowed(e):
        if _is_api_or_ajax_request():
            return jsonify({'success': False, 'error': 'HTTP method not allowed.'}), 405
        return render_template('base.html', error_title="405 - Action Not Permitted",
                               error_msg="That request method is not supported on this page."), 405

    @app.errorhandler(ConnectionError)
    def database_unavailable(e):
        app.logger.error(f"Database ConnectionError: {e}")
        if _is_api_or_ajax_request():
            return jsonify({'success': False, 'error': 'Database service is temporarily unavailable. Please retry shortly.'}), 503
        return render_template('base.html', error_title="Service Temporarily Unavailable",
                               error_msg="The system cannot connect to the database right now. Please try again shortly or notify the administrator."), 503

    @app.errorhandler(500)
    def server_error(e):
        app.logger.error(f"Unhandled Server Error: {e}")
        if _is_api_or_ajax_request():
            return jsonify({'success': False, 'error': 'An unexpected server error occurred.'}), 500
        return render_template('base.html', error_title="500 - Unexpected Server Error",
                               error_msg="Something went wrong while processing your request. Please return home and try again."), 500

    return app


app = create_app()

if __name__ == '__main__':
    host = os.environ.get('HOST', '127.0.0.1')
    port = int(os.environ.get('PORT', 5000))
    print("==================================================================")
    print(f"Starting {Config.APP_TAGLINE}")
    print(f"Server running on http://{host}:{port} (debug={Config.FLASK_DEBUG})")
    print("==================================================================")
    app.run(host=host, port=port, debug=Config.FLASK_DEBUG)
