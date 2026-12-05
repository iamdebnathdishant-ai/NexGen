"""
Authentication routes: Student Registration, Login, and Logout.
Uses Werkzeug security for scrypt password hashing and Flask session management.
Supports 3 distinct roles: Admin, Teacher, and Student.
"""
import re
from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from werkzeug.security import generate_password_hash, check_password_hash
from utils.database import execute_query
from utils.helpers import log_and_safe_message

auth_bp = Blueprint('auth', __name__, url_prefix='/auth')

@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    # If user is already logged in, redirect to their role-specific dashboard
    if 'user_id' in session:
        role = session.get('role')
        if role == 'admin':
            return redirect(url_for('admin.dashboard'))
        elif role == 'teacher':
            return redirect(url_for('teacher.dashboard'))
        return redirect(url_for('student.dashboard'))
    
    if request.method == 'POST':
        login_identifier = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        
        # Validation: Required fields
        if not login_identifier or not password:
            flash("Please enter both username/email and password.", "danger")
            return render_template('login.html', username=login_identifier)
        
        try:
            # Query user by username OR email
            user = execute_query(
                "SELECT * FROM users WHERE username = %s OR email = %s LIMIT 1;",
                (login_identifier, login_identifier),
                fetch='one'
            )
            
            if user and check_password_hash(user['password_hash'], password):
                # Successful login: populate session
                session.clear()
                session['user_id'] = user['user_id']
                session['username'] = user['username']
                session['full_name'] = user['full_name']
                session['email'] = user['email']
                session['role'] = user['role']
                session.permanent = True
                
                flash(f"Welcome back, {user['full_name']}!", "success")
                
                # Check for next url parameter or route by role
                next_page = request.args.get('next')
                if next_page and next_page.startswith('/'):
                    return redirect(next_page)
                
                if user['role'] == 'admin':
                    return redirect(url_for('admin.dashboard'))
                elif user['role'] == 'teacher':
                    return redirect(url_for('teacher.dashboard'))
                else:
                    return redirect(url_for('student.dashboard'))
            else:
                flash("Invalid username/email or password. Please try again.", "danger")
                return render_template('login.html', username=login_identifier)
                
        except Exception as e:
            flash(log_and_safe_message(e, "Unable to sign in right now. Please try again."), "danger")
            return render_template('login.html', username=login_identifier)
            
    return render_template('login.html')

@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    # If user is already logged in, redirect
    if 'user_id' in session:
        role = session.get('role')
        if role == 'admin':
            return redirect(url_for('admin.dashboard'))
        elif role == 'teacher':
            return redirect(url_for('teacher.dashboard'))
        return redirect(url_for('student.dashboard'))
    
    if request.method == 'POST':
        full_name = request.form.get('full_name', '').strip()
        username = request.form.get('username', '').strip()
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')
        
        # 1. Required fields validation
        if not full_name or not username or not email or not password:
            flash("All fields are required. Please fill in the complete form.", "danger")
            return render_template('register.html', full_name=full_name, username=username, email=email)
        
        # 2. Full Name validation
        if len(full_name) < 2 or len(full_name) > 100:
            flash("Full name must be between 2 and 100 characters.", "danger")
            return render_template('register.html', full_name=full_name, username=username, email=email)
        
        # 3. Username format validation (alphanumeric and underscore, 3-30 chars)
        if not re.match(r'^[a-zA-Z0-9_]{3,30}$', username):
            flash("Username must be 3-30 characters long and contain only letters, numbers, and underscores.", "danger")
            return render_template('register.html', full_name=full_name, username=username, email=email)
            
        # 4. Email format validation
        if not re.match(r'^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$', email):
            flash("Please enter a valid email address.", "danger")
            return render_template('register.html', full_name=full_name, username=username, email=email)
            
        # 5. Password length validation
        if len(password) < 6:
            flash("Password must be at least 6 characters long.", "danger")
            return render_template('register.html', full_name=full_name, username=username, email=email)
            
        # 6. Password confirmation check (if confirm_password field present)
        if confirm_password and password != confirm_password:
            flash("Passwords do not match. Please verify your password.", "danger")
            return render_template('register.html', full_name=full_name, username=username, email=email)
            
        try:
            # 7. Uniqueness check for username
            existing_user = execute_query(
                "SELECT user_id FROM users WHERE username = %s LIMIT 1;",
                (username,),
                fetch='one'
            )
            if existing_user:
                flash(f"The username '{username}' is already taken. Please choose another one.", "warning")
                return render_template('register.html', full_name=full_name, username='', email=email)
            
            # 8. Uniqueness check for email
            existing_email = execute_query(
                "SELECT user_id FROM users WHERE email = %s LIMIT 1;",
                (email,),
                fetch='one'
            )
            if existing_email:
                flash(f"The email address '{email}' is already registered. Please sign in instead.", "warning")
                return render_template('register.html', full_name=full_name, username=username, email='')
            
            # 9. Hash password and insert student record
            password_hash = generate_password_hash(password)
            execute_query(
                """
                INSERT INTO users (full_name, username, email, password_hash, role)
                VALUES (%s, %s, %s, %s, 'student');
                """,
                (full_name, username, email, password_hash),
                commit=True
            )
            
            flash("Registration successful! You can now log in with your credentials.", "success")
            return redirect(url_for('auth.login'))
            
        except Exception as e:
            flash(log_and_safe_message(e, "Unable to complete registration right now. Please try again."), "danger")
            return render_template('register.html', full_name=full_name, username=username, email=email)
            
    return render_template('register.html')

@auth_bp.route('/logout')
def logout():
    session.clear()
    flash("You have been successfully logged out.", "info")
    return redirect(url_for('index'))
