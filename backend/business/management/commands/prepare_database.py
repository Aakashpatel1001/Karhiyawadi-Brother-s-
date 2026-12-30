from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import connection

CACHE_TABLE = "business_cache"
SUPABASE_API_ROLES = ("anon", "authenticated", "service_role")


class Command(BaseCommand):
    help = "Create or update the tables. On Supabase, also close them to its public web API."

    def handle(self, *args, verbosity, **options):
        call_command("migrate", interactive=False, verbosity=verbosity)
        if CACHE_TABLE not in connection.introspection.table_names():
            call_command("createcachetable", CACHE_TABLE, verbosity=verbosity)
        if connection.vendor == "postgresql":
            self.lock_tables(verbosity)

    def lock_tables(self, verbosity):
        """Supabase can serve tables on the web to anyone holding the project's public key.

        Row level security with no rules blocks that. The app signs in as the tables' owner,
        so it is not affected. Only this app's own tables are changed.
        """
        ours = {*connection.introspection.django_table_names(include_views=False), CACHE_TABLE, "django_migrations"}
        with connection.cursor() as cursor:
            cursor.execute("SELECT rolname FROM pg_roles WHERE rolname = ANY(%s)", [list(SUPABASE_API_ROLES)])
            roles = [row[0] for row in cursor.fetchall()]
            cursor.execute(
                "SELECT c.relname, c.relrowsecurity FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
                "WHERE n.nspname = current_schema() AND c.relkind = 'r' AND c.relname = ANY(%s)", [list(ours)])
            tables = cursor.fetchall()
            for name, locked in tables:
                table = connection.ops.quote_name(name)
                if not locked:
                    cursor.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
                for role in roles:
                    cursor.execute(f"REVOKE ALL ON TABLE {table} FROM {role}")
        if verbosity:
            self.stdout.write(f"{len(tables)} tables are closed to the public web API.")
