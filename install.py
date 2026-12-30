"""One-time setup. Run it through install.bat (Windows) or install.sh (Mac and Linux)."""
import os
import re
import secrets
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / "backend"
VENV = BACKEND / ".venv"
PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
ENV_FILE = BACKEND / ".env"


def stage_one():
    if sys.version_info < (3, 10):
        sys.exit("Python 3.10 or newer is needed. Get it from https://www.python.org/downloads/")
    if not PYTHON.exists():
        print("Making a private Python environment...")
        venv.create(VENV, with_pip=True)
    print("Installing packages (this can take a minute)...")
    subprocess.check_call([str(PYTHON), "-m", "pip", "install", "-q", "--disable-pip-version-check",
                           "-r", str(BACKEND / "requirements.txt")])
    sys.exit(subprocess.call([str(PYTHON), str(Path(__file__).resolve()), "--configure"]))


def ask(question, default):
    return input(f"  {question} [{default}]: ").strip() or default


def quote(value):
    """Write a value so python-dotenv reads back exactly the same text."""
    return "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"


def mysql_details():
    import getpass

    import pymysql

    print("\nEnter your MySQL details. Press Enter to accept the value in [brackets].")
    while True:
        host, port = ask("MySQL host", "127.0.0.1"), ask("MySQL port", "3306")
        user, name = ask("MySQL user", "root"), ask("Database name", "kathiyawadi_brothers")
        password = getpass.getpass("  MySQL password (hidden while you type): ")
        if not name.replace("_", "").isalnum():
            print("  Use only letters, numbers and _ in the database name.\n")
            continue
        try:
            link = pymysql.connect(host=host, port=int(port), user=user, password=password)
        except (pymysql.MySQLError, ValueError) as error:
            print(f"\n  Couldn't connect: {error}\n  Check that MySQL is running, then try again.\n")
            continue
        with link, link.cursor() as cursor:
            cursor.execute("SELECT VERSION()")
            version = cursor.fetchone()[0]
            numbers = tuple(int(x) for x in version.split("-")[0].split(".")[:2])
            if numbers < ((10, 5) if "mariadb" in version.lower() else (8, 0)):
                sys.exit(f"\nYour database is version {version}. MySQL 8.0 or newer is needed.\n"
                         "XAMPP includes an older MariaDB, so install MySQL Community Server instead:\n"
                         "https://dev.mysql.com/downloads/installer/")
            cursor.execute(f"CREATE DATABASE IF NOT EXISTS `{name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
        break
    return f"DB_NAME={name}\nDB_USER={quote(user)}\nDB_PASSWORD={quote(password)}\nDB_HOST={host}\nDB_PORT={port}\n"


def supabase_details():
    import getpass

    import psycopg

    print("\nIn Supabase, click Connect and copy the Transaction pooler connection string (port 6543).")
    while True:
        url = input("  Connection string: ").strip()
        match = re.fullmatch(r"postgres(?:ql)?://([^:/]+):(.*)@([^@/:]+):(\d+)/([^?]*)(?:\?.*)?", url)
        if not match:
            print("  That isn't a complete connection string. It starts with postgresql://\n")
            continue
        user, _, host, port, name = match.groups()
        password = getpass.getpass("  Database password (hidden while you type): ")
        try:
            psycopg.connect(host=host, port=port, user=user, password=password, dbname=name or "postgres",
                            sslmode="prefer" if host in ("localhost", "127.0.0.1") else "require", connect_timeout=15).close()
        except psycopg.Error as error:
            print(f"\n  Couldn't connect: {error}\n  Check the string and password, then try again.\n")
            continue
        clean = f"postgresql://{user}:[YOUR-PASSWORD]@{host}:{port}/{name or 'postgres'}"
        return f"DATABASE_URL={quote(clean)}\nDB_PASSWORD={quote(password)}\n"


def configure():
    if ENV_FILE.exists():
        print("backend/.env already exists, so your database settings are kept.")
    else:
        print("\nWhere should your data be kept?\n  1  MySQL on this computer\n  2  Supabase (online)")
        choice = ""
        while choice not in ("1", "2"):
            choice = ask("Type 1 or 2", "1")
        details = mysql_details() if choice == "1" else supabase_details()
        ENV_FILE.write_text(
            f"SECRET_KEY={quote(secrets.token_urlsafe(50))}\nDEBUG=false\n\n{details}\n"
            "ALLOWED_HOSTS=auto\nCSRF_TRUSTED_ORIGINS=\nUSE_HTTPS=false\nPORT=8000\n", encoding="utf-8")
        if os.name != "nt":
            ENV_FILE.chmod(0o600)
        print("  Saved in backend/.env")

    manage = [sys.executable, str(BACKEND / "manage.py")]
    print("\nCreating the database tables...")
    subprocess.check_call([*manage, "prepare_database", "--verbosity", "0"])
    subprocess.check_call([*manage, "create_owner"])
    print("\nAll done. Start the app with " + ("start.bat" if os.name == "nt" else "./start.sh"))


if __name__ == "__main__":
    try:
        configure() if "--configure" in sys.argv else stage_one()
    except (KeyboardInterrupt, EOFError):
        sys.exit("\nStopped. Run the installer again when you are ready.")
    except subprocess.CalledProcessError:
        sys.exit("\nThe step above failed. Fix the problem shown, then run the installer again.")
