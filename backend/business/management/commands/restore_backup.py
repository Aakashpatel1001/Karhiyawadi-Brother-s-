from zipfile import BadZipFile

from django.core.management.base import BaseCommand, CommandError

from business.services.exports import restore_backup


class Command(BaseCommand):
    help = "Replace ALL current data with a backup zip downloaded from Settings."

    def add_arguments(self, parser):
        parser.add_argument("file")
        parser.add_argument("--yes", action="store_true", help="Skip the confirmation question")

    def handle(self, *args, file, yes, **options):
        if not yes and input("This replaces everything in the app now. Type RESTORE to go on: ") != "RESTORE":
            raise CommandError("Stopped. Nothing was changed.")
        try:
            count = restore_backup(file)
        except (OSError, ValueError, KeyError, BadZipFile) as error:
            raise CommandError(f"Nothing was changed. {error}")
        self.stdout.write(self.style.SUCCESS(f"Restored {count} records."))
