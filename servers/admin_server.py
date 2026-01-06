#!/usr/bin/env python3
"""
Administration Server
Manages student registration, course assignments, and administrative tasks
Port: 8004
"""
import os
from xmlrpc.server import SimpleXMLRPCServer
import sqlite3
import hashlib
import secrets
from datetime import datetime
import json

class AdminServer:
    def __init__(self, db_path='database/admin'):
        self.db_path = db_path
        self.init_database()
        print(f"✅ Admin Server initialized with database: {db_path}")
    
    def init_database(self):
        """Initialize admin database with enhanced schema"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Users table (shared with exam_server)
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL,
                role TEXT NOT NULL,
                full_name TEXT,
                email TEXT,
                student_id TEXT UNIQUE,
                year_of_study INTEGER,
                major TEXT,
                phone TEXT,
                status TEXT DEFAULT 'pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                approved_at TIMESTAMP,
                approved_by INTEGER
            )
        ''')
        
        # Courses/Programs table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS courses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT UNIQUE NOT NULL,
                name TEXT NOT NULL,
                description TEXT,
                year_level INTEGER NOT NULL,
                semester INTEGER,
                credits INTEGER,
                department TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Course enrollments (automatic by year)
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS course_enrollments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER,
                course_id INTEGER,
                enrollment_type TEXT DEFAULT 'auto',
                enrolled_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                enrolled_by INTEGER,
                FOREIGN KEY (student_id) REFERENCES users(id),
                FOREIGN KEY (course_id) REFERENCES courses(id)
            )
        ''')
        
        # Registration requests
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS registration_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL,
                email TEXT NOT NULL,
                full_name TEXT NOT NULL,
                student_id TEXT,
                year_of_study INTEGER NOT NULL,
                major TEXT NOT NULL,
                phone TEXT,
                password TEXT NOT NULL,
                status TEXT DEFAULT 'pending',
                submitted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                processed_at TIMESTAMP,
                processed_by INTEGER,
                notes TEXT
            )
        ''')
        
        # Add password column if it doesn't exist (for existing databases)
        try:
            cursor.execute("ALTER TABLE registration_requests ADD COLUMN password TEXT")
        except sqlite3.OperationalError:
            pass  # Column already exists
        
        # Admin actions log
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS admin_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                admin_id INTEGER,
                action TEXT NOT NULL,
                target_type TEXT,
                target_id INTEGER,
                details TEXT,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Notifications table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                type TEXT NOT NULL,
                title TEXT NOT NULL,
                message TEXT NOT NULL,
                link TEXT,
                is_read INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        ''')
        
        conn.commit()
        
        # Create default admin if not exists
        cursor.execute("SELECT COUNT(*) FROM users WHERE role = 'admin'")
        if cursor.fetchone()[0] == 0:
            password_hash = hashlib.sha256('admin123'.encode()).hexdigest()
            cursor.execute('''
                INSERT INTO users (username, password, role, full_name, email, status)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', ('admin', password_hash, 'admin', 'System Administrator', 'admin@exam.edu', 'approved'))
            conn.commit()
            print("✅ Default admin account created (admin/admin123)")
        
        # Create sample courses
        cursor.execute("SELECT COUNT(*) FROM courses")
        if cursor.fetchone()[0] == 0:
            sample_courses = [
                ('CS101', 'Introduction to Programming', 'Basic programming concepts with Python', 1, 1, 3, 'Computer Science'),
                ('CS102', 'Data Structures', 'Fundamental data structures and algorithms', 1, 2, 3, 'Computer Science'),
                ('CS201', 'Database Systems', 'Relational databases and SQL', 2, 1, 3, 'Computer Science'),
                ('CS202', 'Web Development', 'Modern web technologies', 2, 2, 3, 'Computer Science'),
                ('CS301', 'Machine Learning', 'Introduction to ML and AI', 3, 1, 4, 'Computer Science'),
                ('CS302', 'Distributed Systems', 'Distributed computing concepts', 3, 2, 4, 'Computer Science'),
                ('MATH101', 'Calculus I', 'Differential calculus', 1, 1, 4, 'Mathematics'),
                ('MATH102', 'Linear Algebra', 'Vectors and matrices', 1, 2, 3, 'Mathematics'),
            ]
            cursor.executemany('''
                INSERT INTO courses (code, name, description, year_level, semester, credits, department)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', sample_courses)
            conn.commit()
            print("✅ Sample courses created")
        
        conn.close()
    
    # ==================== AUTHENTICATION ====================
    
    def login(self, username, password):
        """Admin login authentication"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            # Hash the password
            password_hash = hashlib.sha256(password.encode()).hexdigest()
            
            # Check if user exists and is admin with approved status
            cursor.execute('''
                SELECT id, username, role, full_name, email, status
                FROM users
                WHERE username = ? AND password = ? AND role = 'admin'
            ''', (username, password_hash))
            
            user = cursor.fetchone()
            conn.close()
            
            if user and (user[5] == 'approved' or username == 'admin'):
                # Generate session
                session_id = secrets.token_hex(32)
                
                return {
                    'success': True,
                    'session_id': session_id,
                    'user_id': user[0],
                    'username': user[1],
                    'role': user[2],
                    'full_name': user[3] or user[1],
                    'email': user[4]
                }
            else:
                return {
                    'success': False,
                    'message': 'Invalid admin credentials'
                }
                
        except Exception as e:
            return {
                'success': False,
                'message': f'Login error: {str(e)}'
            }
    
    # ==================== STUDENT REGISTRATION ====================
    
    def register_student(self, username, password, full_name, email, student_id, 
                        year_of_study, major, phone=''):
        """Student self-registration"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            # Check if username exists
            cursor.execute("SELECT id FROM users WHERE username = ?", (username,))
            if cursor.fetchone():
                return {'success': False, 'message': 'Username already exists'}
            
            # Check if email exists
            cursor.execute("SELECT id FROM users WHERE email = ?", (email,))
            if cursor.fetchone():
                return {'success': False, 'message': 'Email already registered'}
            
            # Check if student_id exists
            if student_id:
                cursor.execute("SELECT id FROM users WHERE student_id = ?", (student_id,))
                if cursor.fetchone():
                    return {'success': False, 'message': 'Student ID already registered'}
            
            # Hash the password before storing
            password_hash = hashlib.sha256(password.encode()).hexdigest()
            
            # Create registration request
            cursor.execute('''
                INSERT INTO registration_requests 
                (username, email, full_name, student_id, year_of_study, major, phone, password)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ''', (username, email, full_name, student_id, year_of_study, major, phone, password_hash))
            
            request_id = cursor.lastrowid
            conn.commit()
            conn.close()
            
            # Create notification for admins
            self._notify_admins('new_registration', 
                              'New Student Registration',
                              f'{full_name} has requested an account')
            
            return {
                'success': True,
                'message': 'Registration submitted successfully. Please wait for admin approval.',
                'request_id': request_id
            }
            
        except Exception as e:
            return {'success': False, 'message': f'Registration error: {str(e)}'}
    
    def get_pending_registrations(self, admin_id):
        """Get all pending registration requests"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            # Verify admin
            cursor.execute("SELECT role FROM users WHERE id = ?", (admin_id,))
            user = cursor.fetchone()
            if not user or user[0] != 'admin':
                return {'success': False, 'message': 'Unauthorized'}
            
            cursor.execute('''
                SELECT id, username, email, full_name, student_id, year_of_study, 
                       major, phone, submitted_at, status
                FROM registration_requests
                WHERE status = 'pending'
                ORDER BY submitted_at ASC
            ''')
            
            requests = []
            for row in cursor.fetchall():
                requests.append({
                    'id': row[0],
                    'username': row[1],
                    'email': row[2],
                    'full_name': row[3],
                    'student_id': row[4],
                    'year_of_study': row[5],
                    'major': row[6],
                    'phone': row[7],
                    'submitted_at': row[8],
                    'status': row[9]
                })
            
            conn.close()
            return {'success': True, 'requests': requests}
            
        except Exception as e:
            return {'success': False, 'message': str(e)}
    
    def approve_registration(self, admin_id, request_id, approved=True, notes=''):
        """Approve or reject registration request"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            # Verify admin
            cursor.execute("SELECT role FROM users WHERE id = ?", (admin_id,))
            user = cursor.fetchone()
            if not user or user[0] != 'admin':
                return {'success': False, 'message': 'Unauthorized'}
            
            # Get request details
            # Returns: 0=username, 1=email, 2=full_name, 3=student_id, 4=year_of_study, 5=major, 6=phone, 7=password
            cursor.execute('''
                SELECT username, email, full_name, student_id, year_of_study, major, phone, password
                FROM registration_requests WHERE id = ?
            ''', (request_id,))
            request = cursor.fetchone()
            
            if not request:
                return {'success': False, 'message': 'Request not found'}
            
            # Extract values with clear names
            username = request[0]
            email = request[1]
            full_name = request[2]
            student_id = request[3]
            year_of_study = request[4]
            major = request[5]
            phone = request[6] if len(request) > 6 else ''
            password_hash = request[7] if len(request) > 7 else None
            
            if approved:
                # Use the password from registration, or generate one if missing (for old records)
                if not password_hash:
                    temp_password = secrets.token_urlsafe(12)
                    password_hash = hashlib.sha256(temp_password.encode()).hexdigest()
                    temp_password_note = f" Temporary password: {temp_password}"
                else:
                    temp_password_note = ""
                
                # Create user account in admin.db
                cursor.execute('''
                    INSERT INTO users 
                    (username, password, role, full_name, email, student_id, 
                     year_of_study, major, phone, status, approved_at, approved_by)
                    VALUES (?, ?, 'student', ?, ?, ?, ?, ?, ?, 'active', CURRENT_TIMESTAMP, ?)
                ''', (username, password_hash, full_name, email, student_id,
                      year_of_study, major, phone, admin_id))
                
                user_id = cursor.lastrowid
                
                # Also create user in exam_system.db so they can log in through exam server
                # and teachers can see them for enrollment
                exam_db_path = os.path.join(os.path.dirname(self.db_path), 'exam_system.db')
                try:
                    exam_conn = sqlite3.connect(exam_db_path)
                    exam_cursor = exam_conn.cursor()
                    
                    # Check if user already exists in exam_system.db
                    exam_cursor.execute("SELECT id FROM users WHERE username = ?", (username,))
                    existing_user = exam_cursor.fetchone()
                    if existing_user:
                        # User already exists, skip
                        exam_conn.close()
                        print(f"ℹ️ Student {username} already exists in exam_system.db (ID: {existing_user[0]})")
                    else:
                        # Create user in exam_system.db
                        exam_cursor.execute('''
                            INSERT INTO users (username, password, role, full_name, email)
                            VALUES (?, ?, 'student', ?, ?)
                        ''', (username, password_hash, full_name, email))
                        exam_user_id = exam_cursor.lastrowid
                        exam_conn.commit()
                        exam_conn.close()
                        print(f"✅ Student {username} (ID: {exam_user_id}) added to exam_system.db - teachers can now see and enroll them")
                except Exception as e:
                    print(f"⚠️ Warning: Could not add student to exam_system.db: {e}")
                    print(f"   Database path attempted: {exam_db_path}")
                    # Continue anyway - user is still created in admin.db
                
                # Auto-enroll in courses for their year
                cursor.execute('''
                    SELECT id FROM courses WHERE year_level = ?
                ''', (year_of_study,))
                
                course_ids = [row[0] for row in cursor.fetchall()]
                for course_id in course_ids:
                    cursor.execute('''
                        INSERT INTO course_enrollments (student_id, course_id, enrollment_type, enrolled_by)
                        VALUES (?, ?, 'auto', ?)
                    ''', (user_id, course_id, admin_id))
                
                # Update request status
                cursor.execute('''
                    UPDATE registration_requests 
                    SET status = 'approved', processed_at = CURRENT_TIMESTAMP, 
                        processed_by = ?, notes = ?
                    WHERE id = ?
                ''', (admin_id, notes, request_id))
                
                # Log action
                cursor.execute('''
                    INSERT INTO admin_log (admin_id, action, target_type, target_id, details)
                    VALUES (?, 'approve_registration', 'user', ?, ?)
                ''', (admin_id, user_id, f'Approved registration for {username}'))
                
                # Notify student
                notification_message = f'Your account has been approved. You can now log in with your registered password.{temp_password_note}'
                cursor.execute('''
                    INSERT INTO notifications (user_id, type, title, message)
                    VALUES (?, 'account_approved', 'Account Approved!', ?)
                ''', (user_id, notification_message))
                
                conn.commit()
                conn.close()
                
                return {
                    'success': True,
                    'message': f'Registration approved. User created and enrolled in {len(course_ids)} courses.',
                    'user_id': user_id,
                    'courses_enrolled': len(course_ids)
                }
            else:
                # Reject request
                cursor.execute('''
                    UPDATE registration_requests 
                    SET status = 'rejected', processed_at = CURRENT_TIMESTAMP, 
                        processed_by = ?, notes = ?
                    WHERE id = ?
                ''', (admin_id, notes, request_id))
                
                conn.commit()
                conn.close()
                
                return {'success': True, 'message': 'Registration rejected'}
                
        except Exception as e:
            return {'success': False, 'message': str(e)}
    
    # ==================== COURSE MANAGEMENT ====================
    
    def get_all_courses(self):
        """Get all available courses"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute('''
                SELECT id, code, name, description, year_level, semester, 
                       credits, department
                FROM courses
                ORDER BY year_level, semester, code
            ''')
            
            courses = []
            for row in cursor.fetchall():
                courses.append({
                    'id': row[0],
                    'code': row[1],
                    'name': row[2],
                    'description': row[3],
                    'year_level': row[4],
                    'semester': row[5],
                    'credits': row[6],
                    'department': row[7]
                })
            
            conn.close()
            return {'success': True, 'courses': courses}
            
        except Exception as e:
            return {'success': False, 'message': str(e)}
    
    def get_courses_by_year(self, year_level):
        """Get courses for specific year"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute('''
                SELECT id, code, name, description, semester, credits, department
                FROM courses
                WHERE year_level = ?
                ORDER BY semester, code
            ''', (year_level,))
            
            courses = []
            for row in cursor.fetchall():
                courses.append({
                    'id': row[0],
                    'code': row[1],
                    'name': row[2],
                    'description': row[3],
                    'semester': row[4],
                    'credits': row[5],
                    'department': row[6]
                })
            
            conn.close()
            return {'success': True, 'courses': courses}
            
        except Exception as e:
            return {'success': False, 'message': str(e)}
    
    def assign_student_to_courses(self, admin_id, student_id, course_ids):
        """Manually assign student to specific courses"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            # Verify admin
            cursor.execute("SELECT role FROM users WHERE id = ?", (admin_id,))
            user = cursor.fetchone()
            if not user or user[0] != 'admin':
                return {'success': False, 'message': 'Unauthorized'}
            
            enrolled_count = 0
            for course_id in course_ids:
                # Check if already enrolled
                cursor.execute('''
                    SELECT id FROM course_enrollments 
                    WHERE student_id = ? AND course_id = ?
                ''', (student_id, course_id))
                
                if not cursor.fetchone():
                    cursor.execute('''
                        INSERT INTO course_enrollments 
                        (student_id, course_id, enrollment_type, enrolled_by)
                        VALUES (?, ?, 'manual', ?)
                    ''', (student_id, course_id, admin_id))
                    enrolled_count += 1
            
            conn.commit()
            conn.close()
            
            return {
                'success': True,
                'message': f'Student enrolled in {enrolled_count} new courses',
                'enrolled_count': enrolled_count
            }
            
        except Exception as e:
            return {'success': False, 'message': str(e)}
    
    # ==================== NOTIFICATIONS ====================
    
    def create_notification(self, user_id, notif_type, title, message, link=''):
        """Create notification for user"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute('''
                INSERT INTO notifications (user_id, type, title, message, link)
                VALUES (?, ?, ?, ?, ?)
            ''', (user_id, notif_type, title, message, link))
            
            conn.commit()
            conn.close()
            
            return {'success': True}
        except Exception as e:
            return {'success': False, 'message': str(e)}
    
    def get_notifications(self, user_id, unread_only=False):
        """Get user notifications - only for users that exist in admin.db"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            # First verify this user exists in admin.db
            cursor.execute("SELECT id FROM users WHERE id = ?", (user_id,))
            if not cursor.fetchone():
                # User doesn't exist in admin.db, return empty notifications
                conn.close()
                return {'success': True, 'notifications': []}
            
            if unread_only:
                cursor.execute('''
                    SELECT id, type, title, message, link, is_read, created_at
                    FROM notifications
                    WHERE user_id = ? AND is_read = 0
                    ORDER BY created_at DESC
                ''', (user_id,))
            else:
                cursor.execute('''
                    SELECT id, type, title, message, link, is_read, created_at
                    FROM notifications
                    WHERE user_id = ?
                    ORDER BY created_at DESC
                    LIMIT 50
                ''', (user_id,))
            
            notifications = []
            for row in cursor.fetchall():
                notifications.append({
                    'id': row[0],
                    'type': row[1],
                    'title': row[2],
                    'message': row[3],
                    'link': row[4],
                    'is_read': row[5],
                    'created_at': row[6]
                })
            
            conn.close()
            return {'success': True, 'notifications': notifications}
            
        except Exception as e:
            return {'success': False, 'message': str(e)}
    
    def mark_notification_read(self, notification_id, user_id):
        """Mark notification as read"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute('''
                UPDATE notifications 
                SET is_read = 1 
                WHERE id = ? AND user_id = ?
            ''', (notification_id, user_id))
            
            conn.commit()
            conn.close()
            
            return {'success': True}
        except Exception as e:
            return {'success': False, 'message': str(e)}
    
    def _notify_admins(self, notif_type, title, message):
        """Helper to notify all admins"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute("SELECT id FROM users WHERE role = 'admin'")
            admin_ids = [row[0] for row in cursor.fetchall()]
            
            for admin_id in admin_ids:
                cursor.execute('''
                    INSERT INTO notifications (user_id, type, title, message)
                    VALUES (?, ?, ?, ?)
                ''', (admin_id, notif_type, title, message))
            
            conn.commit()
            conn.close()
        except:
            pass
    
    # ==================== STATISTICS ====================
    
    def get_admin_statistics(self, admin_id):
        """Get admin dashboard statistics"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            # Verify admin
            cursor.execute("SELECT role FROM users WHERE id = ?", (admin_id,))
            user = cursor.fetchone()
            if not user or user[0] != 'admin':
                return {'success': False, 'message': 'Unauthorized'}
            
            stats = {}
            
            # Get users from admin.db
            cursor.execute("SELECT role, COUNT(*) FROM users GROUP BY role")
            admin_users = dict(cursor.fetchall())
            
            # Pending registrations
            cursor.execute("SELECT COUNT(*) FROM registration_requests WHERE status = 'pending'")
            stats['pending_registrations'] = cursor.fetchone()[0]
            
            # Total courses
            cursor.execute("SELECT COUNT(*) FROM courses")
            stats['total_courses'] = cursor.fetchone()[0]
            
            # Courses by year (convert integer keys to strings)
            cursor.execute("SELECT year_level, COUNT(*) FROM courses GROUP BY year_level")
            stats['courses_by_year'] = {str(k): v for k, v in cursor.fetchall()}
            
            # Students by year from admin.db
            cursor.execute("SELECT year_of_study, COUNT(*) FROM users WHERE role = 'student' GROUP BY year_of_study")
            admin_students_by_year = {str(k): v for k, v in cursor.fetchall() if k is not None}
            
            conn.close()
            
            # Also get users from exam_system.db (where teachers and students are actually stored)
            exam_db_path = os.path.join(os.path.dirname(self.db_path), 'exam_system.db')
            exam_users = {}
            exam_students_by_year = {}
            
            try:
                conn2 = sqlite3.connect(exam_db_path)
                cursor2 = conn2.cursor()
                
                # Get users by role from exam_system.db
                cursor2.execute("SELECT role, COUNT(*) FROM users GROUP BY role")
                exam_users = dict(cursor2.fetchall())
                
                conn2.close()
            except Exception as e:
                print(f"Warning: Could not read exam_system.db: {e}")
            
            # Merge user counts - prefer exam_system.db counts for students/teachers
            stats['users_by_role'] = {
                'admin': admin_users.get('admin', 0),
                'teacher': exam_users.get('teacher', 0) or admin_users.get('teacher', 0),
                'student': exam_users.get('student', 0) or admin_users.get('student', 0)
            }
            
            # Use admin.db students_by_year if available, otherwise empty
            stats['students_by_year'] = admin_students_by_year if admin_students_by_year else {}
            
            return {'success': True, 'statistics': stats}
            
        except Exception as e:
            return {'success': False, 'message': str(e)}
    
    def sync_students_to_exam_db(self, admin_id):
        """Sync all approved students from admin.db to exam_system.db (for teachers to see them)"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            # Verify admin
            cursor.execute("SELECT role FROM users WHERE id = ?", (admin_id,))
            user = cursor.fetchone()
            if not user or user[0] != 'admin':
                return {'success': False, 'message': 'Unauthorized'}
            
            # Get all approved students from admin.db
            cursor.execute('''
                SELECT username, password, full_name, email
                FROM users
                WHERE role = 'student' AND status = 'active'
            ''')
            admin_students = cursor.fetchall()
            conn.close()
            
            # Sync to exam_system.db
            exam_db_path = os.path.join(os.path.dirname(self.db_path), 'exam_system.db')
            synced_count = 0
            skipped_count = 0
            errors = []
            
            try:
                exam_conn = sqlite3.connect(exam_db_path)
                exam_cursor = exam_conn.cursor()
                
                for username, password_hash, full_name, email in admin_students:
                    try:
                        # Check if already exists
                        exam_cursor.execute("SELECT id FROM users WHERE username = ?", (username,))
                        if exam_cursor.fetchone():
                            skipped_count += 1
                            continue
                        
                        # Add student
                        exam_cursor.execute('''
                            INSERT INTO users (username, password, role, full_name, email)
                            VALUES (?, ?, 'student', ?, ?)
                        ''', (username, password_hash, full_name, email))
                        synced_count += 1
                    except Exception as e:
                        errors.append(f"{username}: {str(e)}")
                
                exam_conn.commit()
                exam_conn.close()
                
                return {
                    'success': True,
                    'message': f'Synced {synced_count} students to exam_system.db. {skipped_count} already existed.',
                    'synced': synced_count,
                    'skipped': skipped_count,
                    'errors': errors
                }
            except Exception as e:
                return {'success': False, 'message': f'Error accessing exam_system.db: {str(e)}'}
                
        except Exception as e:
            return {'success': False, 'message': str(e)}

def run_server():
    server = SimpleXMLRPCServer(('localhost', 8004), allow_none=True, logRequests=False)
    admin_server = AdminServer()
    
    # Register all public methods
    server.register_instance(admin_server)
    
    print("\n" + "="*60)
    print("  ADMINISTRATION SERVER")
    print("="*60)
    print("  Status: RUNNING")
    print("  Port: 8004")
    print("  Features:")
    print("    - Student Self-Registration")
    print("    - Course Assignment by Year")
    print("    - Registration Approval")
    print("    - Notification System")
    print("="*60 + "\n")
    
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n🛑 Administration Server stopped")

if __name__ == '__main__':
    run_server()
