"""Starts the app. Phones on the same Wi-Fi can open it too."""
import os
import sys
import threading
import webbrowser

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django  # noqa: E402
from django.core.management import call_command  # noqa: E402
from django.db.utils import OperationalError  # noqa: E402


def main():
    django.setup()
    from django.conf import settings
    from waitress import serve

    from config.wsgi import application

    try:
        call_command("prepare_database", verbosity=0)
    except OperationalError as error:
        sys.exit(f"\nCan't connect to the database. If it is MySQL, check that it is running. "
                 f"If it is Supabase, check your internet and that the project isn't paused.\n"
                 f"Then check backend/.env.\n{error}")

    port = int(os.environ.get("PORT") or 8000)
    print("\nKathiyawadi Brothers is running. Keep this window open.\n")
    print(f"  On this computer:         http://localhost:{port}")
    for address in settings.LAN_ADDRESSES:
        if address.count(".") == 3 and not address.startswith("127."):
            print(f"  On a phone (same Wi-Fi):  http://{address}:{port}")
    print("\nPress Ctrl+C to stop.\n", flush=True)
    if "--no-browser" not in sys.argv:
        threading.Timer(1.5, webbrowser.open, [f"http://localhost:{port}"]).start()

    extra = {}
    if settings.USE_HTTPS:  # behind nginx or similar on the same machine
        extra = {"trusted_proxy": "127.0.0.1", "trusted_proxy_headers": {"x-forwarded-proto"}}
    serve(application, host="0.0.0.0", port=port, threads=8, **extra)


if __name__ == "__main__":
    main()
