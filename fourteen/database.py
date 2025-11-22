import sqlite3, os, datetime

DB_NAME = os.path.join(os.path.dirname(__file__), 'DalhiasReport.sqlite')

def get_conn():
    conn = sqlite3.connect(DB_NAME, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_conn()
    c = conn.cursor()

    # USERS TABLE
    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            age INTEGER,
            gender TEXT,
            address TEXT,
            email TEXT UNIQUE,
            password TEXT,
            profile_picture TEXT,
            role TEXT DEFAULT 'citizen'
        )
    """)

    # REPORTS TABLE
    c.execute("""
        CREATE TABLE IF NOT EXISTS reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            citizen_id INTEGER,
            violator_name TEXT,
            witness_name TEXT,
            violation TEXT,
            location TEXT,
            datetime TEXT,
            evidence TEXT,
            punishment TEXT,
            status TEXT DEFAULT 'pending',
            condition TEXT DEFAULT 'active',
            FOREIGN KEY(citizen_id) REFERENCES users(id)
        )
    """)

    # COMMENTS TABLE
    c.execute("""
        CREATE TABLE IF NOT EXISTS comments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            report_id INTEGER,
            user_id INTEGER,
            comment TEXT,
            timestamp TEXT,
            FOREIGN KEY(report_id) REFERENCES reports(id),
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
    """)

    # RESOLVED CASES TABLE
    c.execute("""
        CREATE TABLE IF NOT EXISTS resolved_cases (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            report_id INTEGER,
            violator_pic TEXT,
            violator_name TEXT,
            violation TEXT,
            punishment TEXT,
            timestamp TEXT,
            FOREIGN KEY(report_id) REFERENCES reports(id)
        )
    """)

    # ARCHIVED REPORTS TABLE
    c.execute("""
        CREATE TABLE IF NOT EXISTS archived_reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            original_report_id INTEGER,
            violator_name TEXT,
            violation TEXT,
            datetime TEXT,
            evidence TEXT,
            punishment TEXT,
            status TEXT,
            condition TEXT,
            deleted_at TEXT
        )
    """)

    conn.commit()
    conn.close()


if __name__ == '__main__':
    init_db()
