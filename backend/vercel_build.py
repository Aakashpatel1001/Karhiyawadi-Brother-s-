"""Runs on Vercel before each deployment: updates the tables and creates the first login."""
import os
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")


def create_database():
    """A new cloud database server starts without ours, so add it if it is missing."""
    import pymysql
    from django.conf import settings

    db = settings.DATABASES["default"]
    if not db["NAME"].replace("_", "").isalnum():
        sys.exit("DB_NAME may only have letters, numbers and _.")
    try:
        link = pymysql.connect(host=db["HOST"], port=int(db["PORT"]), user=db["USER"], password=db["PASSWORD"],
                               ssl=db["OPTIONS"].get("ssl"), connect_timeout=20)
    except pymysql.MySQLError as error:
        sys.exit(f"Can't connect to the database. Check DB_HOST, DB_PORT, DB_USER and DB_PASSWORD in Vercel.\n{error}")
    with link, link.cursor() as cursor:
        cursor.execute(f"CREATE DATABASE IF NOT EXISTS `{db['NAME']}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")


def main():
    if os.environ.get("VERCEL_ENV") != "production":
        print("Preview deployment: the database is left alone.")
        return
    create_database()
    for command in (["migrate", "--no-input"], ["createcachetable"], ["create_owner", "--from-env"]):
        print("Running", command[0], flush=True)
        if subprocess.call([sys.executable, str(BACKEND / "manage.py"), *command]):
            sys.exit(f"{command[0]} failed. The message above says why.")


if __name__ == "__main__":
    main()
