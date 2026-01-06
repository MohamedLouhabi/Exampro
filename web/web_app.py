#!/usr/bin/env python3
"""
Enhanced Web Application
Features:
- Class management
- Teacher question creation
- Exam assignment to classes
- Enhanced permissions
Port: 5000
"""

from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
import xmlrpc.client
from functools import wraps
import json

app = Flask(__name__)
app.secret_key = 'your-secret-key-change-this-in-production'

# RPC Server connections
EXAM_SERVER = 'http://localhost:8001'
QUESTION_SERVER = 'http://localhost:8002'
GRADING_SERVER = 'http://localhost:8003'
ADMIN_SERVER = 'http://localhost:8004'

def get_exam_server():
    return xmlrpc.client.ServerProxy(EXAM_SERVER, allow_none=True)

def get_question_server():
    return xmlrpc.client.ServerProxy(QUESTION_SERVER, allow_none=True)

def get_grading_server():
    return xmlrpc.client.ServerProxy(GRADING_SERVER, allow_none=True)

def get_admin_server():
    return xmlrpc.client.ServerProxy(ADMIN_SERVER, allow_none=True)

# Login required decorator
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'session_id' not in session:
            flash('Please login first', 'warning')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

# Teacher only decorator
def teacher_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'role' not in session or session['role'] != 'teacher':
            flash('Access denied. Teacher only.', 'danger')
            return redirect(url_for('dashboard'))
        return f(*args, **kwargs)
    return decorated_function

# Admin only decorator
def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'role' not in session or session['role'] != 'admin':
            flash('Access denied. Admin only.', 'danger')
            return redirect(url_for('dashboard'))
        return f(*args, **kwargs)
    return decorated_function

# Admin only decorator
def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'role' not in session or session['role'] != 'admin':
            flash('Access denied. Administrator only.', 'danger')
            return redirect(url_for('dashboard'))
        return f(*args, **kwargs)
    return decorated_function

# ============================================
# AUTHENTICATION ROUTES
# ============================================

@app.route('/')
def index():
    if 'session_id' in session:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        try:
            # First try admin server (for admin users)
            admin_server = get_admin_server()
            admin_result = admin_server.login(username, password)
            
            if admin_result['success']:
                session['session_id'] = admin_result['session_id']
                session['user_id'] = admin_result['user_id']
                session['username'] = admin_result['username']
                session['role'] = admin_result['role']
                session['full_name'] = admin_result.get('full_name', username)
                
                flash(f'Welcome Admin {admin_result.get("full_name", username)}!', 'success')
                return redirect(url_for('dashboard'))
            
            # If admin login fails, try exam server (for teachers and students)
            exam_server = get_exam_server()
            result = exam_server.login(username, password)
            
            if result['success']:
                session['session_id'] = result['session_id']
                session['user_id'] = result['user_id']
                session['username'] = result['username']
                session['role'] = result['role']
                session['full_name'] = result.get('full_name', username)
                
                flash(f'Welcome {result.get("full_name", username)}!', 'success')
                return redirect(url_for('dashboard'))
            else:
                flash('Invalid credentials', 'danger')
        except Exception as e:
            flash(f'Login error: {str(e)}', 'danger')
    
    return render_template('login.html')

@app.route('/logout')
def logout():
    try:
        exam_server = get_exam_server()
        exam_server.logout(session.get('session_id'))
    except:
        pass
    
    session.clear()
    flash('Logged out successfully', 'info')
    return redirect(url_for('login'))

# ============================================
# DASHBOARD
# ============================================

@app.route('/dashboard')
@login_required
def dashboard():
    # Redirect admin to admin dashboard
    if session.get('role') == 'admin':
        return redirect(url_for('admin_dashboard'))
    
    try:
        exam_server = get_exam_server()
        
        # Get user's classes
        classes_result = exam_server.get_my_classes(session['session_id'])
        classes = classes_result.get('classes', []) if classes_result['success'] else []
        
        # Get exams
        exams_result = exam_server.get_all_exams(session['session_id'])
        exams = exams_result.get('exams', []) if exams_result['success'] else []
        
        # For students, get results
        results = []
        if session['role'] == 'student':
            results_data = exam_server.get_student_results(session['session_id'])
            results = results_data.get('results', []) if results_data['success'] else []
        
        return render_template('dashboard.html', 
                             classes=classes, 
                             exams=exams,
                             results=results)
    except Exception as e:
        flash(f'Error loading dashboard: {str(e)}', 'danger')
        return render_template('dashboard.html', classes=[], exams=[], results=[])

# ============================================
# CLASS MANAGEMENT (TEACHER)
# ============================================

@app.route('/classes')
@login_required
@teacher_required
def manage_classes():
    try:
        exam_server = get_exam_server()
        result = exam_server.get_my_classes(session['session_id'])
        classes = result.get('classes', []) if result['success'] else []
        
        return render_template('manage_classes.html', classes=classes)
    except Exception as e:
        flash(f'Error loading classes: {str(e)}', 'danger')
        return render_template('manage_classes.html', classes=[])

@app.route('/classes/create', methods=['GET', 'POST'])
@login_required
@teacher_required
def create_class():
    if request.method == 'POST':
        name = request.form.get('name')
        description = request.form.get('description')
        
        try:
            exam_server = get_exam_server()
            result = exam_server.create_class(session['session_id'], name, description)
            
            if result['success']:
                flash(f'Class "{name}" created successfully!', 'success')
                return redirect(url_for('manage_classes'))
            else:
                flash(result['message'], 'danger')
        except Exception as e:
            flash(f'Error creating class: {str(e)}', 'danger')
    
    return render_template('create_class.html')

@app.route('/classes/<int:class_id>')
@login_required
@teacher_required
def class_detail(class_id):
    try:
        exam_server = get_exam_server()
        
        # Get class students
        students_result = exam_server.get_class_students(session['session_id'], class_id)
        students = students_result.get('students', []) if students_result['success'] else []
        
        # Get all students for enrollment
        all_students_result = exam_server.get_all_students(session['session_id'])
        all_students = all_students_result.get('students', []) if all_students_result['success'] else []
        
        # Get class info from classes list
        classes_result = exam_server.get_my_classes(session['session_id'])
        classes = classes_result.get('classes', []) if classes_result['success'] else []
        class_info = next((c for c in classes if c['id'] == class_id), None)
        
        # Get class statistics
        stats_result = exam_server.get_class_statistics(session['session_id'], class_id)
        statistics = stats_result.get('statistics', []) if stats_result['success'] else []
        
        return render_template('class_detail.html',
                             class_id=class_id,
                             class_info=class_info,
                             students=students,
                             all_students=all_students,
                             statistics=statistics)
    except Exception as e:
        flash(f'Error loading class: {str(e)}', 'danger')
        return redirect(url_for('manage_classes'))

@app.route('/classes/<int:class_id>/enroll/<int:student_id>', methods=['POST'])
@login_required
@teacher_required
def enroll_student(class_id, student_id):
    try:
        exam_server = get_exam_server()
        result = exam_server.enroll_student(session['session_id'], student_id, class_id)
        
        if result['success']:
            flash('Student enrolled successfully!', 'success')
        else:
            flash(result['message'], 'warning')
    except Exception as e:
        flash(f'Error enrolling student: {str(e)}', 'danger')
    
    return redirect(url_for('class_detail', class_id=class_id))

@app.route('/classes/<int:class_id>/remove/<int:student_id>', methods=['POST'])
@login_required
@teacher_required
def remove_student(class_id, student_id):
    try:
        exam_server = get_exam_server()
        result = exam_server.remove_student_from_class(session['session_id'], student_id, class_id)
        
        if result['success']:
            flash('Student removed from class', 'success')
        else:
            flash(result['message'], 'danger')
    except Exception as e:
        flash(f'Error removing student: {str(e)}', 'danger')
    
    return redirect(url_for('class_detail', class_id=class_id))

# ============================================
# QUESTION BANK (TEACHER)
# ============================================

@app.route('/questions')
@login_required
@teacher_required
def question_bank():
    try:
        question_server = get_question_server()
        
        # Get filter category
        category = request.args.get('category', 'all')
        
        # Get teacher's questions
        result = question_server.get_my_questions(session['user_id'], category)
        questions = result.get('questions', []) if result['success'] else []
        
        # Get categories
        cat_result = question_server.get_categories(session['user_id'])
        categories = cat_result.get('categories', []) if cat_result['success'] else []
        
        # Get statistics
        stats_result = question_server.get_question_stats(session['user_id'])
        stats = stats_result if stats_result['success'] else {}
        
        return render_template('question_bank.html',
                             questions=questions,
                             categories=categories,
                             current_category=category,
                             stats=stats)
    except Exception as e:
        flash(f'Error loading questions: {str(e)}', 'danger')
        return render_template('question_bank.html', questions=[], categories=[], stats={})

@app.route('/questions/create', methods=['GET', 'POST'])
@login_required
@teacher_required
def create_question():
    if request.method == 'POST':
        question_text = request.form.get('question_text')
        question_type = request.form.get('question_type')
        correct_answer = request.form.get('correct_answer', '')
        keywords = request.form.get('keywords', '')
        points = int(request.form.get('points', 1))
        category = request.form.get('category')
        difficulty = request.form.get('difficulty')
        
        # Build options for MCQ and True/False
        options = '[]'
        if question_type == 'multiple_choice':
            option_list = []
            for i in range(1, 5):
                opt = request.form.get(f'option_{i}')
                if opt:
                    option_list.append(opt)
            options = json.dumps(option_list)
        elif question_type == 'true_false':
            options = '["True", "False"]'
        
        try:
            question_server = get_question_server()
            result = question_server.create_question(
                session['user_id'],
                question_text,
                question_type,
                correct_answer,
                options,
                keywords,
                points,
                category,
                difficulty
            )
            
            if result['success']:
                flash('Question created successfully!', 'success')
                return redirect(url_for('question_bank'))
            else:
                flash(result['message'], 'danger')
        except Exception as e:
            flash(f'Error creating question: {str(e)}', 'danger')
    
    return render_template('create_question.html')

@app.route('/questions/<int:question_id>/edit', methods=['GET', 'POST'])
@login_required
@teacher_required
def edit_question(question_id):
    question_server = get_question_server()
    
    if request.method == 'POST':
        question_text = request.form.get('question_text')
        question_type = request.form.get('question_type')
        correct_answer = request.form.get('correct_answer', '')
        keywords = request.form.get('keywords', '')
        points = int(request.form.get('points', 1))
        category = request.form.get('category')
        difficulty = request.form.get('difficulty')
        
        # Build options
        options = '[]'
        if question_type == 'multiple_choice':
            option_list = []
            for i in range(1, 5):
                opt = request.form.get(f'option_{i}')
                if opt:
                    option_list.append(opt)
            options = json.dumps(option_list)
        elif question_type == 'true_false':
            options = '["True", "False"]'
        
        try:
            result = question_server.update_question(
                question_id,
                session['user_id'],
                question_text,
                question_type,
                correct_answer,
                options,
                keywords,
                points,
                category,
                difficulty
            )
            
            if result['success']:
                flash('Question updated successfully!', 'success')
                return redirect(url_for('question_bank'))
            else:
                flash(result['message'], 'danger')
        except Exception as e:
            flash(f'Error updating question: {str(e)}', 'danger')
    
    # Get question details
    try:
        result = question_server.get_my_questions(session['user_id'])
        if result['success']:
            question = next((q for q in result['questions'] if q['id'] == question_id), None)
            if question:
                # Parse options if JSON string
                if question.get('options'):
                    try:
                        question['options_list'] = json.loads(question['options'])
                    except:
                        question['options_list'] = []
                return render_template('edit_question.html', question=question)
        
        flash('Question not found', 'danger')
        return redirect(url_for('question_bank'))
    except Exception as e:
        flash(f'Error loading question: {str(e)}', 'danger')
        return redirect(url_for('question_bank'))

@app.route('/questions/<int:question_id>/delete', methods=['POST'])
@login_required
@teacher_required
def delete_question(question_id):
    try:
        question_server = get_question_server()
        result = question_server.delete_question(question_id, session['user_id'])
        
        if result['success']:
            flash('Question deleted successfully!', 'success')
        else:
            flash(result['message'], 'warning')
    except Exception as e:
        flash(f'Error deleting question: {str(e)}', 'danger')
    
    return redirect(url_for('question_bank'))

# ============================================
# EXAM MANAGEMENT
# ============================================

@app.route('/exams/create', methods=['GET', 'POST'])
@login_required
@teacher_required
def create_exam():
    if request.method == 'POST':
        title = request.form.get('title')
        description = request.form.get('description')
        duration = int(request.form.get('duration'))
        question_ids = request.form.getlist('question_ids[]')
        class_ids = request.form.getlist('class_ids[]')
        
        # Convert to integers
        question_ids = [int(qid) for qid in question_ids if qid]
        class_ids = [int(cid) for cid in class_ids if cid]
        
        try:
            exam_server = get_exam_server()
            result = exam_server.create_exam(
                session['session_id'],
                title,
                description,
                duration,
                question_ids,
                class_ids
            )
            
            if result['success']:
                flash(f'Exam "{title}" created and assigned successfully!', 'success')
                return redirect(url_for('dashboard'))
            else:
                flash(result['message'], 'danger')
        except Exception as e:
            flash(f'Error creating exam: {str(e)}', 'danger')
    
    # Get teacher's questions
    try:
        question_server = get_question_server()
        q_result = question_server.get_my_questions(session['user_id'])
        questions = q_result.get('questions', []) if q_result['success'] else []
        
        # Get teacher's classes
        exam_server = get_exam_server()
        c_result = exam_server.get_my_classes(session['session_id'])
        classes = c_result.get('classes', []) if c_result['success'] else []
        
        return render_template('create_exam.html', questions=questions, classes=classes)
    except Exception as e:
        flash(f'Error loading data: {str(e)}', 'danger')
        return render_template('create_exam.html', questions=[], classes=[])

@app.route('/exams/<int:exam_id>/take')
@login_required
def take_exam(exam_id):
    try:
        exam_server = get_exam_server()
        result = exam_server.start_exam(session['session_id'], exam_id)
        
        if result['success']:
            return render_template('take_exam.html',
                                 attempt_id=result['attempt_id'],
                                 exam_title=result['exam_title'],
                                 exam_description=result['exam_description'],
                                 duration=result['duration'],
                                 questions=result['questions'])
        else:
            flash(result['message'], 'danger')
            return redirect(url_for('dashboard'))
    except Exception as e:
        flash(f'Error starting exam: {str(e)}', 'danger')
        return redirect(url_for('dashboard'))

@app.route('/exams/<int:attempt_id>/submit', methods=['POST'])
@login_required
def submit_exam(attempt_id):
    try:
        # Get answers from form
        answers = {}
        for key in request.form:
            if key.startswith('answer_'):
                question_id = key.replace('answer_', '')
                # Convert to string for XML-RPC compatibility
                answers[str(question_id)] = request.form[key]
        
        exam_server = get_exam_server()
        result = exam_server.submit_exam(session['session_id'], attempt_id, answers)
        
        if result['success']:
            flash('Exam submitted successfully!', 'success')
            return redirect(url_for('exam_results', attempt_id=attempt_id))
        else:
            flash(result['message'], 'danger')
            return redirect(url_for('dashboard'))
    except Exception as e:
        flash(f'Error submitting exam: {str(e)}', 'danger')
        return redirect(url_for('dashboard'))

@app.route('/results/<int:attempt_id>')
@login_required
def exam_results(attempt_id):
    try:
        grading_server = get_grading_server()
        result = grading_server.get_attempt_results(attempt_id)
        
        if result['success']:
            return render_template('exam_results.html',
                                 result=result)
        else:
            flash('Results not found', 'danger')
            return redirect(url_for('dashboard'))
    except Exception as e:
        flash(f'Error loading results: {str(e)}', 'danger')
        return redirect(url_for('dashboard'))

# ============================================
# STUDENT CLASSES VIEW
# ============================================

@app.route('/my-classes')
@login_required
def my_classes():
    if session['role'] != 'student':
        return redirect(url_for('manage_classes'))
    
    try:
        exam_server = get_exam_server()
        result = exam_server.get_my_classes(session['session_id'])
        classes = result.get('classes', []) if result['success'] else []
        
        return render_template('student_classes.html', classes=classes)
    except Exception as e:
        flash(f'Error loading classes: {str(e)}', 'danger')
        return render_template('student_classes.html', classes=[])

# ============================================
# REGISTRATION
# ============================================

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        full_name = request.form.get('full_name')
        email = request.form.get('email')
        student_id = request.form.get('student_id')
        year_of_study = int(request.form.get('year_of_study'))
        major = request.form.get('major')
        phone = request.form.get('phone', '')
        
        try:
            admin_server = get_admin_server()
            result = admin_server.register_student(
                username, password, full_name, email, 
                student_id, year_of_study, major, phone
            )
            
            if result['success']:
                flash(result['message'], 'success')
                return redirect(url_for('login'))
            else:
                flash(result['message'], 'danger')
        except Exception as e:
            flash(f'Registration error: {str(e)}', 'danger')
    
    return render_template('register.html')

# ============================================
# ADMIN DASHBOARD
# ============================================

@app.route('/admin')
@login_required
@admin_required
def admin_dashboard():
    try:
        admin_server = get_admin_server()
        
        # Get pending registrations
        pending = admin_server.get_pending_registrations(session['user_id'])
        registrations = pending.get('requests', []) if pending.get('success') else []
        
        # Get statistics
        stats = {}
        try:
            stats_result = admin_server.get_admin_statistics(session['user_id'])
            if stats_result.get('success'):
                stats = stats_result.get('statistics', {})
        except Exception as e:
            print(f"Error getting admin statistics: {e}")
            # Continue with empty stats
        
        # Get all courses
        courses_result = admin_server.get_all_courses()
        courses = courses_result.get('courses', []) if courses_result.get('success') else []
        
        return render_template('admin_dashboard.html',
                             registrations=registrations,
                             stats=stats,
                             courses=courses)
    except Exception as e:
        flash(f'Error loading admin dashboard: {str(e)}', 'danger')
        return render_template('admin_dashboard.html', 
                             registrations=[], stats={}, courses=[])

@app.route('/admin/approve/<int:request_id>', methods=['POST'])
@login_required
@admin_required
def approve_registration(request_id):
    try:
        admin_server = get_admin_server()
        notes = request.form.get('notes', '')
        
        # XML-RPC doesn't support keyword arguments - use positional only
        result = admin_server.approve_registration(
            session['user_id'], 
            request_id, 
            True,  # approved
            notes
        )
        
        if result['success']:
            flash(result['message'], 'success')
        else:
            flash(result['message'], 'danger')
    except Exception as e:
        flash(f'Error approving registration: {str(e)}', 'danger')
    
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/reject/<int:request_id>', methods=['POST'])
@login_required
@admin_required
def reject_registration(request_id):
    try:
        admin_server = get_admin_server()
        notes = request.form.get('notes', 'Registration rejected')
        
        # XML-RPC doesn't support keyword arguments - use positional only
        result = admin_server.approve_registration(
            session['user_id'], 
            request_id, 
            False,  # rejected
            notes
        )
        
        if result['success']:
            flash('Registration rejected', 'info')
        else:
            flash(result['message'], 'danger')
    except Exception as e:
        flash(f'Error rejecting registration: {str(e)}', 'danger')
    
    return redirect(url_for('admin_dashboard'))

# ============================================
# ANALYTICS
# ============================================

@app.route('/analytics')
@login_required
@teacher_required
def analytics():
    try:
        exam_server = get_exam_server()
        
        # Get comprehensive analytics using new function
        analytics_result = exam_server.get_teacher_analytics(session['session_id'])
        
        if analytics_result.get('success'):
            analytics_data = {
                'total_students': analytics_result.get('total_students', 0),
                'total_exams': analytics_result.get('total_exams', 0),
                'total_attempts': analytics_result.get('total_attempts', 0),
                'avg_score': analytics_result.get('avg_score', 0),
                'exam_stats': analytics_result.get('exam_stats', []),
                'class_performance': analytics_result.get('class_performance', [])
            }
        else:
            # Fallback to old method
            analytics_data = {
                'total_students': 0,
                'total_exams': 0,
                'total_attempts': 0,
                'avg_score': 0,
                'exam_stats': [],
                'class_performance': []
            }
            
            # Get classes and their stats
            classes_result = exam_server.get_my_classes(session['session_id'])
            if classes_result['success']:
                classes = classes_result['classes']
                for cls in classes:
                    analytics_data['total_students'] += cls.get('student_count', 0)
                    stats = exam_server.get_class_statistics(session['session_id'], cls['id'])
                    if stats['success']:
                        analytics_data['exam_stats'].extend(stats.get('statistics', []))
            
            # Calculate totals
            if analytics_data['exam_stats']:
                analytics_data['total_exams'] = len(analytics_data['exam_stats'])
                total_attempts = sum(s.get('attempts', 0) for s in analytics_data['exam_stats'])
                analytics_data['total_attempts'] = total_attempts
                
                if total_attempts > 0:
                    avg = sum(s.get('avg_score', 0) * s.get('attempts', 0) 
                             for s in analytics_data['exam_stats']) / total_attempts
                    analytics_data['avg_score'] = avg
        
        return render_template('analytics.html', analytics=analytics_data)
    except Exception as e:
        flash(f'Error loading analytics: {str(e)}', 'danger')
        return render_template('analytics.html', analytics={})

# ============================================
# NOTIFICATIONS
# ============================================

@app.route('/notifications')
@login_required
def notifications():
    try:
        admin_server = get_admin_server()
        result = admin_server.get_notifications(session['user_id'])
        
        notifs = result.get('notifications', []) if result['success'] else []
        
        return render_template('notifications.html', notifications=notifs)
    except Exception as e:
        flash(f'Error loading notifications: {str(e)}', 'danger')
        return render_template('notifications.html', notifications=[])

@app.route('/notifications/<int:notif_id>/read', methods=['POST'])
@login_required
def mark_notification_read(notif_id):
    try:
        admin_server = get_admin_server()
        admin_server.mark_notification_read(notif_id, session['user_id'])
    except:
        pass
    
    return redirect(url_for('notifications'))

@app.route('/api/notifications/unread')
@login_required
def get_unread_count():
    try:
        admin_server = get_admin_server()
        # XML-RPC doesn't support keyword arguments - use positional only
        result = admin_server.get_notifications(session['user_id'], True)  # unread_only=True
        count = len(result.get('notifications', [])) if result['success'] else 0
        return jsonify({'count': count})
    except:
        return jsonify({'count': 0})

# ============================================
# ERROR HANDLERS
# ============================================

@app.errorhandler(404)
def not_found(e):
    return render_template('404.html'), 404

@app.errorhandler(500)
def server_error(e):
    return render_template('500.html'), 500

if __name__ == '__main__':
    print("\n" + "="*60)
    print("  ENHANCED WEB APPLICATION")
    print("="*60)
    print("  Status: RUNNING")
    print("  URL: http://localhost:5000")
    print("  Features: Classes, Question Creation, Advanced Management")
    print("="*60 + "\n")
    
    app.run(debug=True, host='0.0.0.0', port=5000)
