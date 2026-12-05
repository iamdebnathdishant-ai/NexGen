"""
Database connection diagnostic script.
Run this script anytime to verify MySQL connection and schema readiness.
Usage: python test_connection.py
"""
import sys
from config import Config
from utils.database import test_db_connection

def main():
    print("=" * 65)
    print(f"🔍 MySQL Connection Diagnostic for {Config.APP_NAME}")
    print("=" * 65)
    print(f"Host:     {Config.MYSQL_HOST}:{Config.MYSQL_PORT}")
    print(f"User:     {Config.MYSQL_USER}")
    print(f"Database: {Config.MYSQL_DB}")
    print(f"Password: {'[SET - ' + '*' * len(Config.MYSQL_PASSWORD) + ']' if Config.MYSQL_PASSWORD else '[EMPTY / NOT SET]'}")
    print("-" * 65)
    
    success, message = test_db_connection()
    if success:
        print(f"✅ CONNECTION SUCCESSFUL!")
        print(f"Details: {message}")
        print("=" * 65)
        sys.exit(0)
    else:
        print(f"❌ CONNECTION FAILED:")
        print(f"{message}")
        print("-" * 65)
        if "Access Denied" in message or "1045" in message:
            print("👉 DIAGNOSIS: MySQL is running, but user 'root' requires a password.")
            print("👉 SOLUTION:  Create a '.env' file in this folder with your MySQL password:")
            print("              MYSQL_PASSWORD=your_actual_password")
        elif "does not exist" in message:
            print("👉 DIAGNOSIS: Connected to MySQL, but database 'online_examination_system' does not exist.")
            print("👉 SOLUTION:  Import database.sql into MySQL.")
        elif "Cannot connect" in message:
            print("👉 DIAGNOSIS: MySQL server is not running or port 3306 is blocked.")
        print("=" * 65)
        sys.exit(1)

if __name__ == '__main__':
    main()
