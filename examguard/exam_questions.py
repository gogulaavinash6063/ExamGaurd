"""
Question bank for the ExamGuard examination.

Add or edit questions here; the exam page, answer saving and automatic
grading all read from QUESTIONS, so no other file needs to change.
Each option is stored in order A, B, C, D and `answer` is the correct letter.
"""

EXAM_TITLE = "ExamGuard Online Assessment — General Computer Science"
EXAM_DURATION_MINUTES = 45
MARKS_PER_QUESTION = 1

QUESTIONS = [
    {
        "no": 1,
        "section": "Python",
        "text": "What is the output of the following Python code?",
        "code": "x = 10\nprint(x + 5)",
        "options": ["10", "15", "20", "25"],
        "answer": "B",
    },
    {
        "no": 2,
        "section": "Python",
        "text": "Which of the following is an immutable data type in Python?",
        "code": None,
        "options": ["list", "dict", "tuple", "set"],
        "answer": "C",
    },
    {
        "no": 3,
        "section": "Python",
        "text": "What does the following code print?",
        "code": "a = [1, 2, 3]\nb = a\nb.append(4)\nprint(len(a))",
        "options": ["3", "4", "5", "Error"],
        "answer": "B",
    },
    {
        "no": 4,
        "section": "Python",
        "text": "Which keyword is used to define a function in Python?",
        "code": None,
        "options": ["function", "def", "fun", "lambda only"],
        "answer": "B",
    },
    {
        "no": 5,
        "section": "Python",
        "text": "What is the output of the following code?",
        "code": "print(type([]))",
        "options": ["<class 'tuple'>", "<class 'dict'>", "<class 'list'>", "<class 'set'>"],
        "answer": "C",
    },
    {
        "no": 6,
        "section": "Python",
        "text": "What is the result of 7 // 2 in Python?",
        "code": None,
        "options": ["3.5", "3", "4", "2"],
        "answer": "B",
    },
    {
        "no": 7,
        "section": "Python",
        "text": "What will the following code print?",
        "code": "for i in range(3):\n    print(i, end=' ')",
        "options": ["1 2 3", "0 1 2", "0 1 2 3", "1 2"],
        "answer": "B",
    },
    {
        "no": 8,
        "section": "Data Structures",
        "text": "Which data structure works on the LIFO principle?",
        "code": None,
        "options": ["Queue", "Stack", "Array", "Linked list"],
        "answer": "B",
    },
    {
        "no": 9,
        "section": "Data Structures",
        "text": "What is the time complexity of binary search on a sorted array of n elements?",
        "code": None,
        "options": ["O(n)", "O(n log n)", "O(log n)", "O(1)"],
        "answer": "C",
    },
    {
        "no": 10,
        "section": "Data Structures",
        "text": "Which data structure is used for Breadth-First Search (BFS) of a graph?",
        "code": None,
        "options": ["Stack", "Queue", "Heap", "Tree"],
        "answer": "B",
    },
    {
        "no": 11,
        "section": "Data Structures",
        "text": "In a min-heap, where is the smallest element always located?",
        "code": None,
        "options": ["At a leaf", "At the root", "At the last level", "In the middle"],
        "answer": "B",
    },
    {
        "no": 12,
        "section": "Databases",
        "text": "Which SQL command is used to retrieve data from a table?",
        "code": None,
        "options": ["GET", "SELECT", "FETCH", "EXTRACT"],
        "answer": "B",
    },
    {
        "no": 13,
        "section": "Databases",
        "text": "Which key uniquely identifies each row in a table?",
        "code": None,
        "options": ["Foreign key", "Primary key", "Candidate column", "Composite index"],
        "answer": "B",
    },
    {
        "no": 14,
        "section": "Databases",
        "text": "Which SQL clause is used to filter the groups produced by GROUP BY?",
        "code": None,
        "options": ["WHERE", "HAVING", "ORDER BY", "LIMIT"],
        "answer": "B",
    },
    {
        "no": 15,
        "section": "Networking",
        "text": "Which protocol is used to load secure web pages?",
        "code": None,
        "options": ["HTTP", "FTP", "HTTPS", "SMTP"],
        "answer": "C",
    },
    {
        "no": 16,
        "section": "Networking",
        "text": "Which layer of the OSI model is responsible for routing packets between networks?",
        "code": None,
        "options": ["Data link", "Transport", "Network", "Session"],
        "answer": "C",
    },
    {
        "no": 17,
        "section": "Web",
        "text": "What does CSS stand for?",
        "code": None,
        "options": ["Computer Style Sheets", "Cascading Style Sheets", "Creative Style System", "Colorful Style Sheets"],
        "answer": "B",
    },
    {
        "no": 18,
        "section": "Web",
        "text": "Which HTTP status code means 'Not Found'?",
        "code": None,
        "options": ["200", "301", "404", "500"],
        "answer": "C",
    },
    {
        "no": 19,
        "section": "General CS",
        "text": "How many bits are there in one byte?",
        "code": None,
        "options": ["4", "8", "16", "32"],
        "answer": "B",
    },
    {
        "no": 20,
        "section": "General CS",
        "text": "Which of the following is NOT an operating system?",
        "code": None,
        "options": ["Linux", "Windows", "Oracle", "macOS"],
        "answer": "C",
    },
    {
        "no": 21,
        "section": "Algorithms",
        "text": "What is the worst-case time complexity of bubble sort?",
        "code": None,
        "options": ["O(n)", "O(n log n)", "O(n^2)", "O(log n)"],
        "answer": "C",
    },
    {
        "no": 22,
        "section": "Algorithms",
        "text": "Which sorting algorithm uses the divide-and-conquer approach?",
        "code": None,
        "options": ["Bubble sort", "Insertion sort", "Merge sort", "Selection sort"],
        "answer": "C",
    },
    {
        "no": 23,
        "section": "Python",
        "text": "What will the following code output?",
        "code": "def f(n):\n    return 1 if n <= 1 else n * f(n - 1)\nprint(f(4))",
        "options": ["4", "10", "24", "120"],
        "answer": "C",
    },
    {
        "no": 24,
        "section": "Python",
        "text": "Which of the following correctly creates a dictionary?",
        "code": None,
        "options": ["d = [1: 'a']", "d = {1: 'a'}", "d = (1: 'a')", "d = <1: 'a'>"],
        "answer": "B",
    },
    {
        "no": 25,
        "section": "Security",
        "text": "What is the main purpose of hashing a password before storing it?",
        "code": None,
        "options": ["To compress it", "To make it unreadable and non-reversible", "To make login faster", "To encrypt it for later decryption"],
        "answer": "B",
    },
]

LETTERS = ['A', 'B', 'C', 'D']


def public_questions():
    """Questions without the correct answer (safe to send to the browser)."""
    return [
        {k: v for k, v in q.items() if k != 'answer'}
        for q in QUESTIONS
    ]


def grade(answers):
    """
    answers: {question_no(int): selected_letter}
    Returns (score, total_questions).
    """
    score = 0
    for q in QUESTIONS:
        if answers.get(q['no']) == q['answer']:
            score += MARKS_PER_QUESTION
    return score, len(QUESTIONS) * MARKS_PER_QUESTION
