import os
import pymysql
from dotenv import load_dotenv

load_dotenv()

def init_db():
    print("Connecting to MySQL...")
    # Connect without database first so we can create it if it doesn't exist
    connection = pymysql.connect(
        host=os.getenv("DB_HOST", "localhost"),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASSWORD", ""),
        cursorclass=pymysql.cursors.DictCursor
    )

    try:
        with connection.cursor() as cursor:
            print("Reading schema.sql...")
            with open('schema.sql', 'r') as f:
                sql_script = f.read()

            # Execute each SQL statement separated by ';'
            for statement in sql_script.split(';'):
                if statement.strip():
                    print(f"Executing: {statement.strip()[:50]}...")
                    cursor.execute(statement)
            
        connection.commit()
        print("Database initialized successfully!")
    except Exception as e:
        print(f"Error initializing database: {e}")
    finally:
        connection.close()

if __name__ == '__main__':
    init_db()
