"""Runs on Vercel before each deployment: updates the tables and creates the first login."""
import os
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")


def check_connection():
    import django
    from django.core.exceptions import ImproperlyConfigured
    from django.db import connection
    from django.db.utils import OperationalError

    if not (os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL") or os.environ.get("DB_HOST")):
        sys.exit("No database is set. Add DATABASE_URL in Vercel, Settings, Environment Variables.")
    try:
        django.setup()
        connection.ensure_connection()
    except ImproperlyConfigured as error:
        sys.exit(str(error))
    except OperationalError as error:
        sys.exit(f"Can't connect to the database.\n{error}\n"
                 "Use the Transaction pooler string from Supabase (port 6543), because Vercel can't reach the direct one. "
                 "Check DB_PASSWORD, and that the Supabase project isn't paused.")
    connection.close()


def main():
    if os.environ.get("VERCEL_ENV") != "production":
        print("Preview deployment: the database is left alone.")
        return
    check_connection()
    for command in (["prepare_database"], ["create_owner", "--from-env"]):
        print("Running", command[0], flush=True)
        if subprocess.call([sys.executable, str(BACKEND / "manage.py"), *command]):
            sys.exit(f"{command[0]} failed. The message above says why.")


if __name__ == "__main__":
    main()
