#!/usr/bin/env python3
"""
Enhanced Question Server
Features:
- Teachers create questions from scratch
- Question categories and tags
- Edit and delete questions
- Rich question bank management
Port: 8002
"""

import sqlite3
from xmlrpc.server import SimpleXMLRPCServer
from datetime import datetime
import os

DATABASE_PATH = os.path.join('database', 'questions.db')

class QuestionServer:
    def __init__(self, host='localhost', port=8002):
        self.host = host
        self.port = port
        
        os.makedirs('database', exist_ok=True)
        self.init_database()

    def init_database(self):
        """Initialize the enhanced questions database"""
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        # Questions table with creator tracking
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS questions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                question_text TEXT NOT NULL,
                question_type TEXT NOT NULL,
                correct_answer TEXT,
                options TEXT,
                keywords TEXT,
                points INTEGER DEFAULT 1,
                category TEXT,
                difficulty TEXT,
                created_by INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Exam-Question linking table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS exam_questions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                exam_id INTEGER NOT NULL,
                question_id INTEGER NOT NULL,
                question_order INTEGER,
                FOREIGN KEY (question_id) REFERENCES questions(id)
            )
        ''')
        
        # Insert sample questions (for backward compatibility)
        sample_questions = [
            ("What is 2 + 2?", "multiple_choice", "4", '["2", "3", "4", "5"]', "", 1, "Mathematics", "Easy", 1),
            ("Python is a programming language.", "true_false", "True", '["True", "False"]', "", 1, "Programming", "Easy", 1),
            ("What is the capital of France?", "short_answer", "Paris", "[]", "paris,france,capital", 1, "Geography", "Medium", 1),
            ("Explain object-oriented programming.", "essay", "", "[]", "oop,classes,objects,inheritance,polymorphism", 5, "Programming", "Hard", 1),
            ("What is 10 * 5?", "multiple_choice", "50", '["25", "50", "75", "100"]', "", 1, "Mathematics", "Easy", 1)
        ]
        
        try:
            for q in sample_questions:
                cursor.execute("""
                    INSERT INTO questions 
                    (question_text, question_type, correct_answer, options, keywords, points, category, difficulty, created_by)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, q)
            conn.commit()
            print("✓ Sample questions created")
        except sqlite3.IntegrityError:
            print("✓ Questions already exist")
        
        conn.close()

    # ============================================
    # QUESTION CREATION & MANAGEMENT
    # ============================================
    
    def create_question(self, teacher_id, question_text, question_type, correct_answer, options, keywords, points, category, difficulty):
        """Create a new question (teacher only)"""
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        try:
            cursor.execute("""
                INSERT INTO questions 
                (question_text, question_type, correct_answer, options, keywords, points, category, difficulty, created_by)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (question_text, question_type, correct_answer, options, keywords, points, category, difficulty, teacher_id))
            
            question_id = cursor.lastrowid
            conn.commit()
            
            return {
                'success': True,
                'question_id': question_id,
                'message': 'Question created successfully'
            }
        except Exception as e:
            conn.rollback()
            return {'success': False, 'message': str(e)}
        finally:
            conn.close()

    def update_question(self, question_id, teacher_id, question_text, question_type, correct_answer, options, keywords, points, category, difficulty):
        """Update an existing question"""
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        # Verify teacher owns this question
        cursor.execute("SELECT created_by FROM questions WHERE id = ?", (question_id,))
        result = cursor.fetchone()
        
        if not result:
            conn.close()
            return {'success': False, 'message': 'Question not found'}
        
        if result[0] != teacher_id:
            conn.close()
            return {'success': False, 'message': 'You can only edit your own questions'}
        
        try:
            cursor.execute("""
                UPDATE questions
                SET question_text=?, question_type=?, correct_answer=?, options=?, keywords=?,
                    points=?, category=?, difficulty=?, updated_at=?
                WHERE id=?
            """, (question_text, question_type, correct_answer, options, keywords, points, category, difficulty, datetime.now(), question_id))
            
            conn.commit()
            
            return {'success': True, 'message': 'Question updated successfully'}
        except Exception as e:
            conn.rollback()
            return {'success': False, 'message': str(e)}
        finally:
            conn.close()

    def delete_question(self, question_id, teacher_id):
        """Delete a question"""
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        # Verify teacher owns this question
        cursor.execute("SELECT created_by FROM questions WHERE id = ?", (question_id,))
        result = cursor.fetchone()
        
        if not result:
            conn.close()
            return {'success': False, 'message': 'Question not found'}
        
        if result[0] != teacher_id:
            conn.close()
            return {'success': False, 'message': 'You can only delete your own questions'}
        
        # Check if question is used in any exams
        cursor.execute("SELECT COUNT(*) FROM exam_questions WHERE question_id = ?", (question_id,))
        usage_count = cursor.fetchone()[0]
        
        if usage_count > 0:
            conn.close()
            return {
                'success': False,
                'message': f'Cannot delete: Question is used in {usage_count} exam(s)'
            }
        
        try:
            cursor.execute("DELETE FROM questions WHERE id = ?", (question_id,))
            conn.commit()
            
            return {'success': True, 'message': 'Question deleted successfully'}
        except Exception as e:
            conn.rollback()
            return {'success': False, 'message': str(e)}
        finally:
            conn.close()

    def get_my_questions(self, teacher_id, category=None):
        """Get all questions created by a teacher"""
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        if category and category != 'all':
            cursor.execute("""
                SELECT id, question_text, question_type, correct_answer, options, 
                       keywords, points, category, difficulty, created_at
                FROM questions
                WHERE created_by = ? AND category = ?
                ORDER BY created_at DESC
            """, (teacher_id, category))
        else:
            cursor.execute("""
                SELECT id, question_text, question_type, correct_answer, options, 
                       keywords, points, category, difficulty, created_at
                FROM questions
                WHERE created_by = ?
                ORDER BY created_at DESC
            """, (teacher_id,))
        
        questions = []
        for row in cursor.fetchall():
            questions.append({
                'id': row[0],
                'question_text': row[1],
                'question_type': row[2],
                'correct_answer': row[3],
                'options': row[4],
                'keywords': row[5],
                'points': row[6],
                'category': row[7],
                'difficulty': row[8],
                'created_at': row[9]
            })
        
        conn.close()
        return {'success': True, 'questions': questions}

    def get_categories(self, teacher_id):
        """Get all unique categories for a teacher's questions"""
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT DISTINCT category
            FROM questions
            WHERE created_by = ? AND category IS NOT NULL
            ORDER BY category
        """, (teacher_id,))
        
        categories = [row[0] for row in cursor.fetchall()]
        
        conn.close()
        return {'success': True, 'categories': categories}

    def get_question_stats(self, teacher_id):
        """Get statistics about teacher's questions"""
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        # Total questions
        cursor.execute("SELECT COUNT(*) FROM questions WHERE created_by = ?", (teacher_id,))
        total = cursor.fetchone()[0]
        
        # By type
        cursor.execute("""
            SELECT question_type, COUNT(*)
            FROM questions
            WHERE created_by = ?
            GROUP BY question_type
        """, (teacher_id,))
        by_type = {row[0]: row[1] for row in cursor.fetchall()}
        
        # By category
        cursor.execute("""
            SELECT category, COUNT(*)
            FROM questions
            WHERE created_by = ? AND category IS NOT NULL
            GROUP BY category
        """, (teacher_id,))
        by_category = {row[0]: row[1] for row in cursor.fetchall()}
        
        # By difficulty
        cursor.execute("""
            SELECT difficulty, COUNT(*)
            FROM questions
            WHERE created_by = ?
            GROUP BY difficulty
        """, (teacher_id,))
        by_difficulty = {row[0]: row[1] for row in cursor.fetchall()}
        
        conn.close()
        return {
            'success': True,
            'total': total,
            'by_type': by_type,
            'by_category': by_category,
            'by_difficulty': by_difficulty
        }

    # ============================================
    # EXAM-QUESTION LINKING (Existing)
    # ============================================
    
    def get_all_questions(self):
        """Get all questions (for backward compatibility)"""
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, question_text, question_type, options, category, difficulty, points
            FROM questions
            ORDER BY category, id
        """)
        
        questions = []
        for row in cursor.fetchall():
            questions.append({
                'id': row[0],
                'question_text': row[1],
                'question_type': row[2],
                'options': row[3],
                'category': row[4],
                'difficulty': row[5],
                'points': row[6]
            })
        
        conn.close()
        return questions

    def get_question(self, question_id):
        """Get a specific question"""
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, question_text, question_type, options
            FROM questions
            WHERE id = ?
        """, (question_id,))
        
        row = cursor.fetchone()
        conn.close()
        
        if row:
            return {
                'id': row[0],
                'question_text': row[1],
                'question_type': row[2],
                'options': row[3]
            }
        return None

    def link_questions_to_exam(self, exam_id, question_ids):
        """Link multiple questions to an exam"""
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        try:
            for order, question_id in enumerate(question_ids, 1):
                cursor.execute("""
                    INSERT INTO exam_questions (exam_id, question_id, question_order)
                    VALUES (?, ?, ?)
                """, (exam_id, question_id, order))
            
            conn.commit()
            return {'success': True, 'message': f'{len(question_ids)} questions linked to exam'}
        except Exception as e:
            conn.rollback()
            return {'success': False, 'message': str(e)}
        finally:
            conn.close()

    def get_exam_questions(self, exam_id):
        """Get all questions for an exam (without answers)"""
        import json
        
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT q.id, q.question_text, q.question_type, q.options, q.points, eq.question_order
            FROM questions q
            JOIN exam_questions eq ON q.id = eq.question_id
            WHERE eq.exam_id = ?
            ORDER BY eq.question_order
        """, (exam_id,))
        
        questions = []
        for row in cursor.fetchall():
            # Parse options from JSON string to list
            options = row[3]
            if options:
                try:
                    options = json.loads(options)
                except (json.JSONDecodeError, TypeError):
                    options = []
            else:
                options = []
            
            questions.append({
                'id': row[0],
                'question_text': row[1],
                'question_type': row[2],
                'options': options,
                'points': row[4],
                'order': row[5]
            })
        
        conn.close()
        return questions

    def get_exam_questions_with_answers(self, exam_id):
        """Get all questions for an exam with correct answers (for grading)"""
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT q.id, q.question_text, q.question_type, q.correct_answer, q.keywords, q.points
            FROM questions q
            JOIN exam_questions eq ON q.id = eq.question_id
            WHERE eq.exam_id = ?
            ORDER BY eq.question_order
        """, (exam_id,))
        
        questions = []
        for row in cursor.fetchall():
            questions.append({
                'id': row[0],
                'question_text': row[1],
                'question_type': row[2],
                'correct_answer': row[3],
                'keywords': row[4],
                'points': row[5]
            })
        
        conn.close()
        return questions

    def start_server(self):
        """Start the RPC server"""
        server = SimpleXMLRPCServer((self.host, self.port), allow_none=True, logRequests=False)
        server.register_instance(self)
        
        print(f"\n{'='*60}")
        print(f"  ENHANCED QUESTION SERVER")
        print(f"{'='*60}")
        print(f"  Status: RUNNING")
        print(f"  Port: {self.port}")
        print(f"  Database: {DATABASE_PATH}")
        print(f"  Features: Teacher Question Creation, Management, Categories")
        print(f"{'='*60}\n")
        
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\n\nQuestion Server stopped.")

if __name__ == '__main__':
    server = QuestionServer()
    server.start_server()
