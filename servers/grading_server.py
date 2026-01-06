"""
Grading Server (Evaluator)
Receives students' answers, calculates scores, and returns results
"""

import xmlrpc.server
import xmlrpc.client
import sqlite3
import json
from datetime import datetime

class GradingServer:
    def __init__(self, host='localhost', port=8003):
        self.host = host
        self.port = port
        self.question_server = None
        self.init_database()
        
    def init_database(self):
        """Initialize the grading database"""
        conn = sqlite3.connect('grading.db', check_same_thread=False)
        cursor = conn.cursor()
        
        # Answer submissions table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS answer_submissions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                attempt_id INTEGER,
                question_id INTEGER,
                student_answer TEXT,
                is_correct BOOLEAN,
                points_earned REAL,
                submitted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        conn.commit()
        conn.close()
    
    def connect_to_question_server(self):
        """Connect to Question Server to get correct answers"""
        try:
            self.question_server = xmlrpc.client.ServerProxy('http://localhost:8002')
            print("✓ Connected to Question Server for grading")
            return True
        except Exception as e:
            print(f"✗ Failed to connect to Question Server: {e}")
            return False
    
    def calculate_similarity(self, answer1, answer2):
        """Simple similarity calculation for short answers"""
        answer1 = answer1.lower().strip()
        answer2 = answer2.lower().strip()
        
        if answer1 == answer2:
            return 1.0
        
        # Check if key words match
        words1 = set(answer1.split())
        words2 = set(answer2.split())
        
        if not words1 or not words2:
            return 0.0
        
        intersection = words1.intersection(words2)
        union = words1.union(words2)
        
        return len(intersection) / len(union)
    
    def grade_question(self, question, student_answer):
        """Grade a single question"""
        question_type = question['question_type']
        correct_answer = question['correct_answer']
        points = question['points']
        
        if question_type in ['multiple_choice', 'true_false']:
            # Exact match required
            is_correct = student_answer.strip() == correct_answer.strip()
            points_earned = points if is_correct else 0
            
        elif question_type == 'short_answer':
            # Fuzzy matching for short answers
            similarity = self.calculate_similarity(student_answer, correct_answer)
            is_correct = similarity > 0.7  # 70% similarity threshold
            points_earned = points * similarity
            
        elif question_type == 'essay':
            # For essays, we'll do basic keyword matching
            # In a real system, this would be more sophisticated
            similarity = self.calculate_similarity(student_answer, correct_answer)
            is_correct = similarity > 0.3  # Lower threshold for essays
            points_earned = points * similarity
            
        else:
            is_correct = False
            points_earned = 0
        
        return {
            'is_correct': is_correct,
            'points_earned': points_earned,
            'max_points': points
        }
    
    def grade_exam(self, attempt_id, exam_id, answers):
        """Grade an entire exam"""
        if not self.question_server:
            if not self.connect_to_question_server():
                return {
                    'success': False,
                    'message': 'Cannot connect to Question Server'
                }
        
        # Get questions with correct answers from Question Server
        questions = self.question_server.get_exam_questions_with_answers(exam_id)
        
        if not questions:
            return {
                'success': False,
                'message': 'No questions found for this exam'
            }
        
        # Grade each answer
        total_points = 0
        earned_points = 0
        detailed_results = []
        
        conn = sqlite3.connect('grading.db')
        cursor = conn.cursor()
        
        for question in questions:
            question_id = question['id']
            student_answer = answers.get(str(question_id), "")
            
            # Grade the question
            result = self.grade_question(question, student_answer)
            
            total_points += result['max_points']
            earned_points += result['points_earned']
            
            # Store the submission
            cursor.execute("""
                INSERT INTO answer_submissions 
                (attempt_id, question_id, student_answer, is_correct, points_earned)
                VALUES (?, ?, ?, ?, ?)
            """, (attempt_id, question_id, student_answer, 
                  result['is_correct'], result['points_earned']))
            
            detailed_results.append({
                'question_id': question_id,
                'question_text': question['question_text'],
                'student_answer': student_answer,
                'correct_answer': question['correct_answer'],
                'is_correct': result['is_correct'],
                'points_earned': result['points_earned'],
                'max_points': result['max_points']
            })
        
        conn.commit()
        conn.close()
        
        # Calculate percentage score
        score_percentage = (earned_points / total_points * 100) if total_points > 0 else 0
        
        return {
            'success': True,
            'attempt_id': attempt_id,
            'score': round(score_percentage, 2),
            'earned_points': round(earned_points, 2),
            'total_points': total_points,
            'detailed_results': detailed_results,
            'message': 'Exam graded successfully'
        }
    
    def get_attempt_details(self, attempt_id):
        """Get detailed results for a specific attempt"""
        conn = sqlite3.connect('grading.db')
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT question_id, student_answer, is_correct, points_earned
            FROM answer_submissions
            WHERE attempt_id = ?
        """, (attempt_id,))
        
        results = []
        for row in cursor.fetchall():
            results.append({
                'question_id': row[0],
                'student_answer': row[1],
                'is_correct': bool(row[2]),
                'points_earned': row[3]
            })
        
        conn.close()
        return {'success': True, 'results': results}
    
    def get_attempt_results(self, attempt_id):
        """Get complete results for an attempt including score, percentage, and detailed results"""
        if not self.question_server:
            if not self.connect_to_question_server():
                return {
                    'success': False,
                    'message': 'Cannot connect to Question Server'
                }
        
        conn = sqlite3.connect('grading.db')
        cursor = conn.cursor()
        
        # Get all submissions for this attempt
        cursor.execute("""
            SELECT question_id, student_answer, is_correct, points_earned
            FROM answer_submissions
            WHERE attempt_id = ?
        """, (attempt_id,))
        
        submissions = cursor.fetchall()
        conn.close()
        
        if not submissions:
            return {
                'success': False,
                'message': 'No results found for this attempt'
            }
        
        # Get exam_id from attempt_id (need to query exam_system.db or get from exam_server)
        # For now, we'll get questions from the first submission's question_id
        # But we need exam_id to get all questions properly
        # Let's get question details from question server
        detailed_results = []
        total_points = 0
        earned_points = 0
        
        for question_id, student_answer, is_correct, points_earned in submissions:
            try:
                # Get question details from question server
                question = self.question_server.get_question(question_id)
                if question:
                    # get_question returns a dict directly with: id, question_text, question_type, options
                    # We need to get correct_answer and points from the questions table
                    # Query the questions database directly
                    q_conn = sqlite3.connect('database/questions.db')
                    q_cursor = q_conn.cursor()
                    q_cursor.execute("""
                        SELECT question_text, correct_answer, points
                        FROM questions
                        WHERE id = ?
                    """, (question_id,))
                    q_row = q_cursor.fetchone()
                    q_conn.close()
                    
                    if q_row:
                        question_text, correct_answer, max_points = q_row
                        total_points += max_points
                        earned_points += points_earned
                        
                        detailed_results.append({
                            'question_id': question_id,
                            'question_text': question_text,
                            'student_answer': student_answer if student_answer else '(No answer)',
                            'correct_answer': correct_answer or 'N/A',
                            'is_correct': bool(is_correct),
                            'points_earned': points_earned,
                            'max_points': max_points
                        })
                    else:
                        # Fallback if question not found in database
                        max_points = points_earned if is_correct else points_earned * 2
                        total_points += max_points
                        earned_points += points_earned
                        detailed_results.append({
                            'question_id': question_id,
                            'question_text': question.get('question_text', f'Question {question_id}'),
                            'student_answer': student_answer if student_answer else '(No answer)',
                            'correct_answer': 'N/A',
                            'is_correct': bool(is_correct),
                            'points_earned': points_earned,
                            'max_points': max_points
                        })
                else:
                    # Fallback if question server doesn't return the question
                    max_points = points_earned if is_correct else points_earned * 2
                    total_points += max_points
                    earned_points += points_earned
                    detailed_results.append({
                        'question_id': question_id,
                        'question_text': f'Question {question_id}',
                        'student_answer': student_answer if student_answer else '(No answer)',
                        'correct_answer': 'N/A',
                        'is_correct': bool(is_correct),
                        'points_earned': points_earned,
                        'max_points': max_points
                    })
            except Exception as e:
                # Fallback if we can't get question details
                max_points = points_earned if is_correct else points_earned * 2
                total_points += max_points
                earned_points += points_earned
                detailed_results.append({
                    'question_id': question_id,
                    'question_text': f'Question {question_id}',
                    'student_answer': student_answer if student_answer else '(No answer)',
                    'correct_answer': 'N/A',
                    'is_correct': bool(is_correct),
                    'points_earned': points_earned,
                    'max_points': max_points
                })
        
        # Calculate percentage score
        score_percentage = (earned_points / total_points * 100) if total_points > 0 else 0
        
        return {
            'success': True,
            'score': round(score_percentage, 2),
            'earned_points': round(earned_points, 2),
            'total_points': total_points,
            'percentage': round(score_percentage, 2),
            'detailed_results': detailed_results
        }
    
    def get_statistics(self, exam_id):
        """Get statistics for an exam"""
        conn = sqlite3.connect('grading.db')
        cursor = conn.cursor()
        
        # This would require joining with exam_attempts table
        # For now, returning a placeholder
        
        conn.close()
        return {
            'success': True,
            'message': 'Statistics feature coming soon'
        }
    
    def start_server(self):
        """Start the XML-RPC server"""
        server = xmlrpc.server.SimpleXMLRPCServer((self.host, self.port),
                                                   allow_none=True,
                                                   logRequests=False)
        
        # Register instance to expose all methods
        server.register_instance(self)
        
        print(f"📊 Grading Server started on {self.host}:{self.port}")
        print("="*60)
        
        # Connect to Question Server
        import threading
        threading.Timer(2.0, self.connect_to_question_server).start()
        
        server.serve_forever()

if __name__ == "__main__":
    grading_server = GradingServer()
    grading_server.start_server()
