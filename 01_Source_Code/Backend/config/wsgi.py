import os
import sys
from pathlib import Path

from django.core.wsgi import get_wsgi_application

# Hosts that import this file by path (Vercel) do not put Backend/ on the import path themselves.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
application = get_wsgi_application()
app = application  # Vercel's Python runtime looks for `app`
