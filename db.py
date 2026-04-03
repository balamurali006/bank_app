import os
import pymysql
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

def get_db_connection():
    """
    Establish and return a connection to the MySQL database.
    Users of this function must ensure the cursor and connection are closed.
    """
    connection = pymysql.connect(
        host=os.getenv("DB_HOST", "localhost"),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASSWORD", ""),
        database=os.getenv("DB_NAME", "bank_db"),
        cursorclass=pymysql.cursors.DictCursor
    )
    return connection
