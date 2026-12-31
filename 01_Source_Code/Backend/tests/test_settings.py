"""Production settings are safe by default."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def settings_with(**env):
    base = {k: v for k, v in os.environ.items() if not k.startswith(("DJANGO_", "NIVARAN_", "DATABASE_URL", "DIRECT_URL", "VERCEL", "TEST_DATABASE_URL"))}
    base.update(env)
    code = ("import json; from config import settings as s; "
            "print(json.dumps({k: getattr(s, k, None) for k in ('DEBUG','SESSION_COOKIE_SECURE','CSRF_COOKIE_SECURE','SECURE_HSTS_SECONDS','ALLOWED_HOSTS')}))")
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=base, capture_output=True, text=True)
    return out.returncode, (json.loads(out.stdout) if out.returncode == 0 else out.stderr)


def test_production_has_secure_cookies_and_hsts():
    rc, s = settings_with(DJANGO_DEBUG="false", DJANGO_SECRET_KEY="x" * 40)
    assert rc == 0 and s["DEBUG"] is False and s["SESSION_COOKIE_SECURE"] and s["CSRF_COOKIE_SECURE"] and s["SECURE_HSTS_SECONDS"] > 0


def test_production_refuses_the_development_secret_key():
    rc, err = settings_with(DJANGO_DEBUG="false")
    assert rc != 0 and "DJANGO_SECRET_KEY" in err


def test_debug_is_off_by_default_on_vercel_and_on_locally():
    assert settings_with(VERCEL="1", DJANGO_SECRET_KEY="x" * 40, DATABASE_URL="postgres://u:p@localhost/db")[1]["DEBUG"] is False
    assert settings_with()[1]["DEBUG"] is True


def test_insecure_cookies_need_an_explicit_switch_and_only_in_production_mode():
    rc, s = settings_with(DJANGO_DEBUG="false", DJANGO_SECRET_KEY="x" * 40, NIVARAN_HTTPS="false")
    assert rc == 0 and not s["SESSION_COOKIE_SECURE"] and not s["CSRF_COOKIE_SECURE"] and not s["SECURE_HSTS_SECONDS"]


def test_vercel_refuses_to_fall_back_to_sqlite():
    rc, err = settings_with(VERCEL="1", DJANGO_SECRET_KEY="x" * 40, DATABASE_URL="")
    assert rc != 0 and "DATABASE_URL" in err


@pytest.mark.parametrize("command,host", [("migrate", "direct.example"), ("runserver", "pooled.example")])
def test_only_schema_commands_use_the_direct_url(command, host):
    env = {**os.environ, "DATABASE_URL": "postgres://u:p@pooled.example/db", "DIRECT_URL": "postgres://u:p@direct.example/db"}
    code = f"import sys; sys.argv = ['manage.py', '{command}']; from config import settings as s; print(s.DATABASES['default']['HOST'])"
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True)
    assert out.stdout.strip() == host, out.stderr
