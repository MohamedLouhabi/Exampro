#!/usr/bin/env python3
"""
Enhanced Exam Server - Main Coordinator
Features:
- Class/Group management
- Exam assignment to classes
- Student enrollment
- Advanced permissions
Port: 8001
"""

import sqlite3
from xmlrpc.server import SimpleXMLRPCServer
import xmlrpc.client
import hashlib
from datetime import datetime
import os

DATABASE_PATH = os.path.join('database', 'exam_system.db')

class ExamServer:
    def __init__(self, host='localhost', port=8001):
        self.host = host
        self.port = port
        self.question_server = None
        self.grading_server = None
        self.active_sessions = {}
        
        os.makedirs('database', exist_ok=True)
        self.init_database()
        self.connect_to_servers()

    def init_database(self):
        """Initialize the enhanced database with classes and permissions"""
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        # Users table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL,
                role TEXT NOT NULL,
                full_name TEXT,
                email TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Classes/Groups table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS classes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                description TEXT,
                teacher_id INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (teacher_id) REFERENCES users(id)
            )
        ''')
        
        # Student-Class enrollment table (many-to-many)
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS class_enrollments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL,
                class_id INTEGER NOT NULL,
                enrolled_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (student_id) REFERENCES users(id),
                FOREIGN KEY (class_id) REFERENCES classes(id),
                UNIQUE(student_id, class_id)
            )
        ''')
        
        # Enhanced Exams table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS exams (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT,
                duration INTEGER NOT NULL,
                created_by INTEGER,
                is_published BOOLEAN DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (created_by) REFERENCES users(id)
            )
        ''')
        
        # Exam-Class assignments (many-to-many)
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS exam_assignments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                exam_id INTEGER NOT NULL,
                class_id INTEGER NOT NULL,
                assigned_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (exam_id) REFERENCES exams(id),
                FOREIGN KEY (class_id) REFERENCES classes(id),
                UNIQUE(exam_id, class_id)
            )
        ''')
        
        # Exam attempts table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS exam_attempts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                exam_id INTEGER NOT NULL,
                student_id INTEGER NOT NULL,
                start_time TIMESTAMP,
                end_time TIMESTAMP,
                status TEXT DEFAULT 'in_progress',
                score REAL,
                FOREIGN KEY (exam_id) REFERENCES exams(id),
                FOREIGN KEY (student_id) REFERENCES users(id)
            )
        ''')
        
        # Insert default users if not exist
        try:
            teacher_password = hashlib.sha256('teacher123'.encode()).hexdigest()
            cursor.execute("""
                INSERT INTO users (username, password, role, full_name, email) 
                VALUES (?, ?, ?, ?, ?)
            """, ('teacher', teacher_password, 'teacher', 'Professor Smith', 'teacher@exam.edu'))
            
            student1_password = hashlib.sha256('student123'.encode()).hexdigest()
            cursor.execute("""
                INSERT INTO users (username, password, role, full_name, email) 
                VALUES (?, ?, ?, ?, ?)
            """, ('student1', student1_password, 'student', 'Alice Johnson', 'alice@student.edu'))
            
            student2_password = hashlib.sha256('student123'.encode()).hexdigest()
            cursor.execute("""
                INSERT INTO users (username, password, role, full_name, email) 
                VALUES (?, ?, ?, ?, ?)
            """, ('student2', student2_password, 'student', 'Bob Williams', 'bob@student.edu'))
            
            # Create default classes
            cursor.execute("""
                INSERT INTO classes (name, description, teacher_id) 
                VALUES (?, ?, ?)
            """, ('Computer Science 101', 'Introduction to Programming', 1))
            
            cursor.execute("""
                INSERT INTO classes (name, description, teacher_id) 
                VALUES (?, ?, ?)
            """, ('Data Structures', 'Advanced Data Structures and Algorithms', 1))
            
            # Enroll students in classes
            cursor.execute("INSERT INTO class_enrollments (student_id, class_id) VALUES (2, 1)")
            cursor.execute("INSERT INTO class_enrollments (student_id, class_id) VALUES (2, 2)")
            cursor.execute("INSERT INTO class_enrollments (student_id, class_id) VALUES (3, 1)")
            
            conn.commit()
            print("✓ Default users and classes created")
        except sqlite3.IntegrityError:
            print("✓ Default data already exists")
        
        conn.close()

    def connect_to_servers(self):
        """Connect to Question and Grading servers"""
        try:
            self.question_server = xmlrpc.client.ServerProxy('http://localhost:8002', allow_none=True)
            print("✓ Connected to Question Server")
        except Exception as e:
            print(f"⚠ Question Server not ready: {e}")
        
        try:
            self.grading_server = xmlrpc.client.ServerProxy('http://localhost:8003', allow_none=True)
            print("✓ Connected to Grading Server")
        except Exception as e:
            print(f"⚠ Grading Server not ready: {e}")

    # ============================================
    # AUTHENTICATION
    # ============================================
    
    def login(self, username, password):
        """Authenticate user and create session"""
        password_hash = hashlib.sha256(password.encode()).hexdigest()
        
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, username, role, full_name, email 
            FROM users 
            WHERE username=? AND password=?
        """, (username, password_hash))
        user = cursor.fetchone()
        conn.close()
        
        if user:
            session_id = hashlib.sha256(f"{username}{datetime.now()}".encode()).hexdigest()
            self.active_sessions[session_id] = {
                'user_id': user[0],
                'username': user[1],
                'role': user[2],
                'full_name': user[3],
                'email': user[4]
            }
            return {
                'success': True,
                'session_id': session_id,
                'user_id': user[0],
                'username': user[1],
                'role': user[2],
                'full_name': user[3],
                'email': user[4]
            }
        
        return {'success': False, 'message': 'Invalid credentials'}

    def logout(self, session_id):
        """Logout user"""
        if session_id in self.active_sessions:
            del self.active_sessions[session_id]
            return {'success': True}
        return {'success': False, 'message': 'Invalid session'}

    # ============================================
    # CLASS MANAGEMENT
    # ============================================
    
    def create_class(self, session_id, name, description):
        """Create a new class (teacher only)"""
        if session_id not in self.active_sessions:
            return {'success': False, 'message': 'Invalid session'}
        
        session = self.active_sessions[session_id]
        if session['role'] != 'teacher':
            return {'success': False, 'message': 'Only teachers can create classes'}
        
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        try:
            cursor.execute("""
                INSERT INTO classes (name, description, teacher_id)
                VALUES (?, ?, ?)
            """, (name, description, session['user_id']))
            
            class_id = cursor.lastrowid
            conn.commit()
            
            return {
                'success': True,
                'class_id': class_id,
                'message': f'Class "{name}" created successfully'
            }
        except Exception as e:
            conn.rollback()
            return {'success': False, 'message': str(e)}
        finally:
            conn.close()

    def get_my_classes(self, session_id):
        """Get classes for current user (teacher: created classes, student: enrolled classes)"""
        if session_id not in self.active_sessions:
            return {'success': False, 'message': 'Invalid session'}
        
        session = self.active_sessions[session_id]
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        classes = []
        
        if session['role'] == 'teacher':
            # Get classes created by this teacher
            cursor.execute("""
                SELECT id, name, description, created_at
                FROM classes
                WHERE teacher_id = ?
                ORDER BY created_at DESC
            """, (session['user_id'],))
            
            for row in cursor.fetchall():
                # Count enrolled students
                cursor.execute("""
                    SELECT COUNT(*) FROM class_enrollments WHERE class_id = ?
                """, (row[0],))
                student_count = cursor.fetchone()[0]
                
                classes.append({
                    'id': row[0],
                    'name': row[1],
                    'description': row[2],
                    'created_at': row[3],
                    'student_count': student_count
                })
        else:
            # Get classes student is enrolled in
            cursor.execute("""
                SELECT c.id, c.name, c.description, u.full_name as teacher_name
                FROM classes c
                JOIN class_enrollments ce ON c.id = ce.class_id
                JOIN users u ON c.teacher_id = u.id
                WHERE ce.student_id = ?
                ORDER BY c.name
            """, (session['user_id'],))
            
            for row in cursor.fetchall():
                classes.append({
                    'id': row[0],
                    'name': row[1],
                    'description': row[2],
                    'teacher_name': row[3]
                })
        
        conn.close()
        return {'success': True, 'classes': classes}

    def get_all_students(self, session_id):
        """Get all students (teacher only)"""
        if session_id not in self.active_sessions:
            return {'success': False, 'message': 'Invalid session'}
        
        session = self.active_sessions[session_id]
        if session['role'] != 'teacher':
            return {'success': False, 'message': 'Access denied'}
        
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT id, username, full_name, email
            FROM users
            WHERE role = 'student'
            ORDER BY full_name
        """)
        
        students = []
        for row in cursor.fetchall():
            students.append({
                'id': row[0],
                'username': row[1],
                'full_name': row[2],
                'email': row[3]
            })
        
        conn.close()
        return {'success': True, 'students': students}

    def enroll_student(self, session_id, student_id, class_id):
        """Enroll a student in a class (teacher only)"""
        if session_id not in self.active_sessions:
            return {'success': False, 'message': 'Invalid session'}
        
        session = self.active_sessions[session_id]
        if session['role'] != 'teacher':
            return {'success': False, 'message': 'Only teachers can enroll students'}
        
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        # Verify teacher owns this class
        cursor.execute("""
            SELECT id FROM classes WHERE id = ? AND teacher_id = ?
        """, (class_id, session['user_id']))
        
        if not cursor.fetchone():
            conn.close()
            return {'success': False, 'message': 'Access denied to this class'}
        
        try:
            cursor.execute("""
                INSERT INTO class_enrollments (student_id, class_id)
                VALUES (?, ?)
            """, (student_id, class_id))
            conn.commit()
            
            return {'success': True, 'message': 'Student enrolled successfully'}
        except sqlite3.IntegrityError:
            return {'success': False, 'message': 'Student already enrolled'}
        except Exception as e:
            conn.rollback()
            return {'success': False, 'message': str(e)}
        finally:
            conn.close()

    def remove_student_from_class(self, session_id, student_id, class_id):
        """Remove a student from a class (teacher only)"""
        if session_id not in self.active_sessions:
            return {'success': False, 'message': 'Invalid session'}
        
        session = self.active_sessions[session_id]
        if session['role'] != 'teacher':
            return {'success': False, 'message': 'Access denied'}
        
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        # Verify teacher owns this class
        cursor.execute("""
            SELECT id FROM classes WHERE id = ? AND teacher_id = ?
        """, (class_id, session['user_id']))
        
        if not cursor.fetchone():
            conn.close()
            return {'success': False, 'message': 'Access denied to this class'}
        
        try:
            cursor.execute("""
                DELETE FROM class_enrollments
                WHERE student_id = ? AND class_id = ?
            """, (student_id, class_id))
            conn.commit()
            
            return {'success': True, 'message': 'Student removed from class'}
        except Exception as e:
            conn.rollback()
            return {'success': False, 'message': str(e)}
        finally:
            conn.close()

    def get_class_students(self, session_id, class_id):
        """Get all students enrolled in a class"""
        if session_id not in self.active_sessions:
            return {'success': False, 'message': 'Invalid session'}
        
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT u.id, u.username, u.full_name, u.email, ce.enrolled_at
            FROM users u
            JOIN class_enrollments ce ON u.id = ce.student_id
            WHERE ce.class_id = ?
            ORDER BY u.full_name
        """, (class_id,))
        
        students = []
        for row in cursor.fetchall():
            students.append({
                'id': row[0],
                'username': row[1],
                'full_name': row[2],
                'email': row[3],
                'enrolled_at': row[4]
            })
        
        conn.close()
        return {'success': True, 'students': students}

    # ============================================
    # EXAM MANAGEMENT
    # ============================================
    
    def create_exam(self, session_id, title, description, duration, question_ids, class_ids):
        """Create exam and assign to specific classes"""
        if session_id not in self.active_sessions:
            return {'success': False, 'message': 'Invalid session'}
        
        session = self.active_sessions[session_id]
        if session['role'] != 'teacher':
            return {'success': False, 'message': 'Only teachers can create exams'}
        
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        try:
            # Create exam
            cursor.execute("""
                INSERT INTO exams (title, description, duration, created_by, is_published)
                VALUES (?, ?, ?, ?, 1)
            """, (title, description, duration, session['user_id']))
            
            exam_id = cursor.lastrowid
            
            # Link questions to exam via Question Server
            if self.question_server and question_ids:
                result = self.question_server.link_questions_to_exam(exam_id, question_ids)
                if not result['success']:
                    conn.rollback()
                    conn.close()
                    return result
            
            # Assign exam to classes
            if class_ids:
                for class_id in class_ids:
                    # Verify teacher owns the class
                    cursor.execute("""
                        SELECT id FROM classes WHERE id = ? AND teacher_id = ?
                    """, (class_id, session['user_id']))
                    
                    if cursor.fetchone():
                        cursor.execute("""
                            INSERT INTO exam_assignments (exam_id, class_id)
                            VALUES (?, ?)
                        """, (exam_id, class_id))
            
            conn.commit()
            
            return {
                'success': True,
                'exam_id': exam_id,
                'message': f'Exam "{title}" created and assigned successfully'
            }
        except Exception as e:
            conn.rollback()
            return {'success': False, 'message': str(e)}
        finally:
            conn.close()

    def get_all_exams(self, session_id):
        """Get exams based on user role"""
        if session_id not in self.active_sessions:
            return {'success': False, 'message': 'Invalid session'}
        
        session = self.active_sessions[session_id]
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        exams = []
        
        if session['role'] == 'teacher':
            # Teachers see their own exams
            cursor.execute("""
                SELECT id, title, description, duration, created_at, is_published
                FROM exams
                WHERE created_by = ?
                ORDER BY created_at DESC
            """, (session['user_id'],))
            
            for row in cursor.fetchall():
                # Get assigned classes
                cursor.execute("""
                    SELECT c.name
                    FROM classes c
                    JOIN exam_assignments ea ON c.id = ea.class_id
                    WHERE ea.exam_id = ?
                """, (row[0],))
                
                assigned_classes = [c[0] for c in cursor.fetchall()]
                
                exams.append({
                    'id': row[0],
                    'title': row[1],
                    'description': row[2],
                    'duration': row[3],
                    'created_at': row[4],
                    'is_published': row[5],
                    'assigned_classes': assigned_classes
                })
        else:
            # Students see exams assigned to their classes
            cursor.execute("""
                SELECT DISTINCT e.id, e.title, e.description, e.duration, e.created_at
                FROM exams e
                JOIN exam_assignments ea ON e.id = ea.exam_id
                JOIN class_enrollments ce ON ea.class_id = ce.class_id
                WHERE ce.student_id = ? AND e.is_published = 1
                ORDER BY e.created_at DESC
            """, (session['user_id'],))
            
            for row in cursor.fetchall():
                # Check if already attempted
                cursor.execute("""
                    SELECT status, score
                    FROM exam_attempts
                    WHERE exam_id = ? AND student_id = ?
                    ORDER BY start_time DESC
                    LIMIT 1
                """, (row[0], session['user_id']))
                
                attempt = cursor.fetchone()
                
                exams.append({
                    'id': row[0],
                    'title': row[1],
                    'description': row[2],
                    'duration': row[3],
                    'created_at': row[4],
                    'status': attempt[0] if attempt else 'not_started',
                    'score': attempt[1] if attempt else None
                })
        
        conn.close()
        return {'success': True, 'exams': exams}

    def start_exam(self, session_id, exam_id):
        """Start an exam attempt"""
        if session_id not in self.active_sessions:
            return {'success': False, 'message': 'Invalid session'}
        
        session = self.active_sessions[session_id]
        
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        # Verify student has access to this exam (through class enrollment)
        cursor.execute("""
            SELECT COUNT(*) FROM exam_assignments ea
            JOIN class_enrollments ce ON ea.class_id = ce.class_id
            WHERE ea.exam_id = ? AND ce.student_id = ?
        """, (exam_id, session['user_id']))
        
        if cursor.fetchone()[0] == 0:
            conn.close()
            return {'success': False, 'message': 'You do not have access to this exam'}
        
        # Get exam details
        cursor.execute("SELECT title, description, duration FROM exams WHERE id=?", (exam_id,))
        exam = cursor.fetchone()
        
        if not exam:
            conn.close()
            return {'success': False, 'message': 'Exam not found'}
        
        # Create attempt
        cursor.execute("""
            INSERT INTO exam_attempts (exam_id, student_id, start_time, status)
            VALUES (?, ?, ?, ?)
        """, (exam_id, session['user_id'], datetime.now(), 'in_progress'))
        
        attempt_id = cursor.lastrowid
        conn.commit()
        conn.close()
        
        # Get questions from Question Server
        questions = []
        if self.question_server:
            questions = self.question_server.get_exam_questions(exam_id)
        
        return {
            'success': True,
            'attempt_id': attempt_id,
            'exam_title': exam[0],
            'exam_description': exam[1],
            'duration': exam[2],
            'questions': questions
        }

    def submit_exam(self, session_id, attempt_id, answers):
        """Submit exam and get it graded"""
        if session_id not in self.active_sessions:
            return {'success': False, 'message': 'Invalid session'}
        
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        # Update attempt
        cursor.execute("""
            UPDATE exam_attempts 
            SET end_time=?, status=?
            WHERE id=?
        """, (datetime.now(), 'submitted', attempt_id))
        
        # Get exam_id
        cursor.execute("SELECT exam_id FROM exam_attempts WHERE id=?", (attempt_id,))
        exam_id = cursor.fetchone()[0]
        
        conn.commit()
        conn.close()
        
        # Send to Grading Server
        result = {'success': False, 'message': 'Grading server unavailable'}
        if self.grading_server:
            result = self.grading_server.grade_exam(attempt_id, exam_id, answers)
        
        # Update score
        if result.get('success'):
            conn = sqlite3.connect(DATABASE_PATH)
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE exam_attempts 
                SET score=?, status=?
                WHERE id=?
            """, (result['score'], 'graded', attempt_id))
            conn.commit()
            conn.close()
        
        return result

    def get_student_results(self, session_id):
        """Get all results for a student"""
        if session_id not in self.active_sessions:
            return {'success': False, 'message': 'Invalid session'}
        
        session = self.active_sessions[session_id]
        
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT ea.id, e.title, ea.start_time, ea.end_time, ea.score, ea.status
            FROM exam_attempts ea
            JOIN exams e ON ea.exam_id = e.id
            WHERE ea.student_id = ?
            ORDER BY ea.start_time DESC
        """, (session['user_id'],))
        
        results = []
        for row in cursor.fetchall():
            results.append({
                'attempt_id': row[0],
                'exam_title': row[1],
                'start_time': row[2],
                'end_time': row[3],
                'score': row[4],
                'status': row[5]
            })
        
        conn.close()
        return {'success': True, 'results': results}

    def get_class_statistics(self, session_id, class_id):
        """Get statistics for a class (teacher only)"""
        if session_id not in self.active_sessions:
            return {'success': False, 'message': 'Invalid session'}
        
        session = self.active_sessions[session_id]
        if session['role'] != 'teacher':
            return {'success': False, 'message': 'Access denied'}
        
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        # Verify teacher owns the class
        cursor.execute("""
            SELECT name FROM classes WHERE id = ? AND teacher_id = ?
        """, (class_id, session['user_id']))
        
        class_info = cursor.fetchone()
        if not class_info:
            conn.close()
            return {'success': False, 'message': 'Access denied to this class'}
        
        # Get exam statistics for this class
        cursor.execute("""
            SELECT 
                e.title,
                COUNT(DISTINCT ea.student_id) as attempts,
                AVG(ea.score) as avg_score,
                MAX(ea.score) as max_score,
                MIN(ea.score) as min_score
            FROM exams e
            JOIN exam_assignments exa ON e.id = exa.exam_id
            LEFT JOIN exam_attempts ea ON e.id = ea.exam_id AND ea.status = 'graded'
            WHERE exa.class_id = ?
            GROUP BY e.id, e.title
        """, (class_id,))
        
        stats = []
        for row in cursor.fetchall():
            stats.append({
                'exam_title': row[0],
                'attempts': row[1],
                'avg_score': round(row[2], 2) if row[2] else 0,
                'max_score': row[3],
                'min_score': row[4]
            })
        
        conn.close()
        return {
            'success': True,
            'class_name': class_info[0],
            'statistics': stats
        }

    def get_teacher_analytics(self, session_id):
        """Get comprehensive analytics for a teacher"""
        if session_id not in self.active_sessions:
            return {'success': False, 'message': 'Invalid session'}
        
        session = self.active_sessions[session_id]
        if session['role'] != 'teacher':
            return {'success': False, 'message': 'Access denied'}
        
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        teacher_id = session['user_id']
        
        # Get total students in teacher's classes
        cursor.execute("""
            SELECT COUNT(DISTINCT ce.student_id)
            FROM class_enrollments ce
            JOIN classes c ON ce.class_id = c.id
            WHERE c.teacher_id = ?
        """, (teacher_id,))
        total_students = cursor.fetchone()[0] or 0
        
        # Get total exams created by teacher
        cursor.execute("""
            SELECT COUNT(*) FROM exams WHERE created_by = ?
        """, (teacher_id,))
        total_exams = cursor.fetchone()[0] or 0
        
        # Get total attempts on teacher's exams
        cursor.execute("""
            SELECT COUNT(*) 
            FROM exam_attempts ea
            JOIN exams e ON ea.exam_id = e.id
            WHERE e.created_by = ? AND ea.status = 'graded'
        """, (teacher_id,))
        total_attempts = cursor.fetchone()[0] or 0
        
        # Get average score across all teacher's exams
        cursor.execute("""
            SELECT AVG(ea.score)
            FROM exam_attempts ea
            JOIN exams e ON ea.exam_id = e.id
            WHERE e.created_by = ? AND ea.status = 'graded'
        """, (teacher_id,))
        avg_result = cursor.fetchone()[0]
        avg_score = round(avg_result, 2) if avg_result else 0
        
        # Get detailed exam statistics
        cursor.execute("""
            SELECT 
                e.id,
                e.title,
                c.name as class_name,
                COUNT(DISTINCT ea.id) as attempts,
                AVG(ea.score) as avg_score,
                MAX(ea.score) as highest,
                MIN(ea.score) as lowest,
                SUM(CASE WHEN ea.score >= 50 THEN 1 ELSE 0 END) * 100.0 / NULLIF(COUNT(ea.id), 0) as pass_rate
            FROM exams e
            LEFT JOIN exam_assignments exa ON e.id = exa.exam_id
            LEFT JOIN classes c ON exa.class_id = c.id
            LEFT JOIN exam_attempts ea ON e.id = ea.exam_id AND ea.status = 'graded'
            WHERE e.created_by = ?
            GROUP BY e.id, e.title, c.name
            ORDER BY e.created_at DESC
        """, (teacher_id,))
        
        exam_stats = []
        for row in cursor.fetchall():
            exam_stats.append({
                'exam_id': row[0],
                'exam_title': row[1],
                'class_name': row[2] or 'N/A',
                'attempts': row[3] or 0,
                'avg_score': round(row[4], 1) if row[4] else 0,
                'highest': row[5] or 0,
                'lowest': row[6] or 0,
                'pass_rate': round(row[7], 0) if row[7] else 0
            })
        
        # Get class performance comparison
        cursor.execute("""
            SELECT 
                c.name,
                COUNT(DISTINCT ce.student_id) as students,
                AVG(ea.score) as avg_score
            FROM classes c
            LEFT JOIN class_enrollments ce ON c.id = ce.class_id
            LEFT JOIN exam_assignments exa ON c.id = exa.class_id
            LEFT JOIN exam_attempts ea ON exa.exam_id = ea.exam_id AND ea.status = 'graded'
            WHERE c.teacher_id = ?
            GROUP BY c.id, c.name
        """, (teacher_id,))
        
        class_performance = []
        for row in cursor.fetchall():
            class_performance.append({
                'class_name': row[0],
                'students': row[1] or 0,
                'avg_score': round(row[2], 1) if row[2] else 0
            })
        
        conn.close()
        
        return {
            'success': True,
            'total_students': total_students,
            'total_exams': total_exams,
            'total_attempts': total_attempts,
            'avg_score': avg_score,
            'exam_stats': exam_stats,
            'class_performance': class_performance
        }

    def start_server(self):
        """Start the RPC server"""
        server = SimpleXMLRPCServer((self.host, self.port), allow_none=True, logRequests=False)
        server.register_instance(self)
        
        print(f"\n{'='*60}")
        print(f"  ENHANCED EXAM SERVER (Main Coordinator)")
        print(f"{'='*60}")
        print(f"  Status: RUNNING")
        print(f"  Port: {self.port}")
        print(f"  Database: {DATABASE_PATH}")
        print(f"  Features: Classes, Permissions, Advanced Management")
        print(f"{'='*60}\n")
        
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\n\nExam Server stopped.")

if __name__ == '__main__':
    server = ExamServer()
    server.start_server()
