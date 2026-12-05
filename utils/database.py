"""
Database utilities, connection pooling, and parameterized query execution using mysql.connector.
Supports both local MySQL and remote cloud MySQL (including optional TLS/SSL).
"""
import os
import mysql.connector
from mysql.connector import Error, errorcode, pooling
from config import Config

_CONNECTION_POOL = None


def _build_connect_kwargs(database=None):
    """Assemble mysql.connector connection options cleanly."""
    target_db = Config.MYSQL_DB if database is None else database
    kwargs = {
        'host': Config.MYSQL_HOST,
        'port': Config.MYSQL_PORT,
        'user': Config.MYSQL_USER,
        'password': Config.MYSQL_PASSWORD,
        'database': target_db,
        'charset': 'utf8mb4',
        'collation': 'utf8mb4_unicode_ci',
        'autocommit': False,
        'connection_timeout': 10,
    }
    if Config.MYSQL_SSL_CA:
        kwargs['ssl_ca'] = Config.MYSQL_SSL_CA
        kwargs['ssl_verify_cert'] = True
    elif Config.MYSQL_SSL_DISABLED:
        kwargs['ssl_disabled'] = True
    return kwargs


def _get_pool():
    """Lazily initialize reusable connection pool for default database."""
    global _CONNECTION_POOL
    if _CONNECTION_POOL is None:
        pool_size = max(1, min(int(Config.MYSQL_POOL_SIZE or 5), 32))
        _CONNECTION_POOL = pooling.MySQLConnectionPool(
            pool_name="nexgen_mysql_pool",
            pool_size=pool_size,
            pool_reset_session=True,
            **_build_connect_kwargs()
        )
    return _CONNECTION_POOL


def _translate_mysql_error(err, target_db):
    """Return actionable CLI diagnostic text while keeping passwords hidden."""
    if err.errno == errorcode.ER_ACCESS_DENIED_ERROR:
        return ConnectionError(
            f"MySQL Access Denied: Please check your MySQL username or password in .env (User: {Config.MYSQL_USER})"
        )
    if err.errno == errorcode.ER_BAD_DB_ERROR:
        return ConnectionError(
            f"Database '{target_db}' does not exist. Please import database.sql in your MySQL server."
        )
    if err.errno == errorcode.CR_CONN_HOST_ERROR or err.errno == 2003:
        return ConnectionError(
            f"Cannot connect to MySQL server at {Config.MYSQL_HOST}:{Config.MYSQL_PORT}. Make sure MySQL service is running."
        )
    return ConnectionError(f"MySQL connection error: {err.msg}")


def get_db_connection(database=None):
    """
    Establish a connection to the MySQL database server.
    Uses connection pooling for the configured default database.
    """
    target_db = Config.MYSQL_DB if database is None else database
    try:
        if database is None:
            try:
                conn = _get_pool().get_connection()
                if not conn.is_connected():
                    conn.reconnect(attempts=2, delay=0)
                return conn
            except pooling.PoolError:
                return mysql.connector.connect(**_build_connect_kwargs(target_db))
        return mysql.connector.connect(**_build_connect_kwargs(target_db))
    except Error as err:
        raise _translate_mysql_error(err, target_db)


def test_db_connection():
    """
    Test MySQL server and database connectivity.
    Returns: (success: bool, message: str)
    """
    try:
        conn = get_db_connection()
        if conn.is_connected():
            cursor = conn.cursor()
            cursor.execute("SELECT DATABASE(), VERSION()")
            db_name, version = cursor.fetchone()
            cursor.close()
            conn.close()
            return True, f"Connected to MySQL {version} (Database: {db_name})"
        return False, "Failed to connect to MySQL."
    except Exception as e:
        return False, str(e)


def execute_query(query, params=None, fetch=None, commit=False):
    """
    Execute a parameterized SQL query safely.

    :param query: SQL string containing %s placeholders
    :param params: tuple or list of parameters
    :param fetch: 'one', 'all', or None
    :param commit: True for INSERT, UPDATE, DELETE queries
    :return: fetched results, lastrowid, or affected rowcount
    """
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(query, params or ())

        result = None
        if fetch == 'one':
            result = cursor.fetchone()
        elif fetch == 'all':
            result = cursor.fetchall()

        if commit:
            conn.commit()
            result = cursor.lastrowid if cursor.lastrowid else cursor.rowcount

        return result
    except Error as err:
        if conn:
            conn.rollback()
        print(f"[Database Error] {err}")
        raise err
    finally:
        if cursor:
            cursor.close()
        if conn and conn.is_connected():
            conn.close()


def init_database_from_sql(sql_file_path=None):
    """
    Utility to initialize database schema directly from database.sql (OS-independent path).
    """
    if sql_file_path is None:
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        sql_file_path = os.path.join(base_dir, "database.sql")

    try:
        conn = get_db_connection(database="")
        cursor = conn.cursor()

        with open(sql_file_path, 'r', encoding='utf-8') as f:
            sql_script = f.read()

        for statement in sql_script.split(';'):
            stmt = statement.strip()
            if stmt:
                cursor.execute(stmt)

        conn.commit()
        cursor.close()
        conn.close()
        return True, "Database initialized successfully from database.sql"
    except Exception as e:
        return False, f"Failed to initialize database: {str(e)}"
