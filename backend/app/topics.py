"""The 10 topics. Concepts are listed from basic to advanced.

Easy questions only use the first BASIC_COUNT concepts of a topic.
Do not use dots in concept names (they are used as MongoDB keys).
"""
BASIC_COUNT = 5

TOPICS: dict[str, dict] = {
    "aptitude": {"name": "Quantitative Aptitude", "icon": "🧮", "desc": "Percentages, ratios, time and work",
                 "concepts": ["Percentages", "Profit and Loss", "Ratio and Proportion", "Averages",
                              "Simple Interest", "Compound Interest", "Time and Work", "Time Speed and Distance",
                              "Number Series", "Probability", "Permutation and Combination"]},
    "core": {"name": "Core CS Fundamentals", "icon": "💻", "desc": "Basics asked in every interview",
             "concepts": ["Compiler vs Interpreter", "Number Systems", "Stack vs Heap Memory", "Boolean Logic",
                          "Version Control with Git", "Recursion", "Time and Space Complexity",
                          "Software Development Life Cycle", "Bitwise Operations", "Networking Basics"]},
    "java": {"name": "Java", "icon": "☕", "desc": "Language basics, collections, exceptions",
             "concepts": ["Data Types", "Operators", "String Handling", "Arrays", "Exception Handling",
                          "Collections Framework", "Interfaces and Abstract Classes", "Multithreading",
                          "Generics", "JVM and Garbage Collection"]},
    "python": {"name": "Python", "icon": "🐍", "desc": "Core Python and data structures",
               "concepts": ["Data Types", "List Tuple Set Dict", "Functions", "Strings", "Exception Handling",
                            "File Handling", "List Comprehensions", "Decorators", "Generators",
                            "Object Oriented Python"]},
    "sql": {"name": "SQL", "icon": "🗄️", "desc": "Queries, joins, keys",
            "concepts": ["SELECT and WHERE", "ORDER BY and LIMIT", "Primary and Foreign Keys", "NULL Handling",
                         "Aggregate Functions", "GROUP BY and HAVING", "Joins", "Subqueries", "Indexes",
                         "Views"]},
    "oops": {"name": "OOPs Concepts", "icon": "🧱", "desc": "Four pillars and basics",
             "concepts": ["Class and Object", "Encapsulation", "Inheritance", "Polymorphism", "Abstraction",
                          "Constructors", "Method Overloading and Overriding", "Interface vs Abstract Class",
                          "Static Members", "SOLID Principles"]},
    "dbms": {"name": "DBMS", "icon": "🏛️", "desc": "Keys, normalization, transactions",
             "concepts": ["Database and DBMS", "Keys", "ER Model", "SQL vs NoSQL", "Normalization",
                          "ACID Properties", "Transactions", "Indexing", "Joins", "Concurrency Control"]},
    "os": {"name": "Operating Systems", "icon": "⚙️", "desc": "Processes, scheduling, memory",
           "concepts": ["What is an Operating System", "Process vs Thread", "System Calls", "CPU Scheduling",
                        "File Systems", "Deadlock", "Memory Management", "Paging and Segmentation",
                        "Virtual Memory", "Synchronization"]},
    "dsa": {"name": "Data Structures and Algorithms", "icon": "🌳", "desc": "Arrays, lists, trees, sorting",
            "concepts": ["Arrays", "Linked List", "Stack", "Queue", "Time Complexity", "Searching",
                         "Sorting", "Hashing", "Trees", "Graphs"]},
    "aiml": {"name": "AI and Machine Learning", "icon": "🤖", "desc": "ML basics, models, evaluation",
             "concepts": ["What is Machine Learning", "Supervised vs Unsupervised", "Regression", "Classification",
                          "Clustering", "Overfitting and Underfitting", "Train Test Split",
                          "Accuracy Precision Recall", "Decision Trees", "Neural Networks"]},
}
NUMERIC_TOPICS = {"aptitude"}
