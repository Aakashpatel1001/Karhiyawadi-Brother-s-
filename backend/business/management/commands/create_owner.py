import getpass
import os

from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Create the first login. Does nothing if one already exists."

    def add_arguments(self, parser):
        parser.add_argument("--from-env", action="store_true", help="Use OWNER_USERNAME and OWNER_PASSWORD")

    def handle(self, *args, from_env, **options):
        if User.objects.exists():
            self.stdout.write("A login already exists, so it was left as it is.")
            return
        if from_env:
            username, password = os.environ.get("OWNER_USERNAME", "").strip(), os.environ.get("OWNER_PASSWORD", "")
            if not username or not password:
                raise CommandError("Add OWNER_USERNAME and OWNER_PASSWORD to create your login.")
            try:
                validate_password(password, User(username=username))
            except ValidationError as error:
                raise CommandError("OWNER_PASSWORD is too weak. " + " ".join(error.messages))
            User.objects.create_superuser(username=username, password=password)
            self.stdout.write(self.style.SUCCESS(f"Login '{username}' is ready."))
            return
        self.stdout.write("\nCreate your login for the dashboard.")
        username = ""
        while not username:
            username = input("  Username: ").strip()
        while True:
            password = getpass.getpass("  Password (hidden while you type): ")
            try:
                validate_password(password, User(username=username))
            except ValidationError as error:
                self.stdout.write("  " + " ".join(error.messages))
                continue
            if password != getpass.getpass("  Type it again: "):
                self.stdout.write("  The two passwords are different. Try again.")
                continue
            break
        User.objects.create_superuser(username=username, password=password)
        self.stdout.write(self.style.SUCCESS(f"  Login '{username}' is ready."))
