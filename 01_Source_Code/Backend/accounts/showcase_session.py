"""Isolate the complete synchronous Django request, including auth and transactions.

A prefix selects a database, never a role. Session keys are still random server-side
Django sessions, and only the fixed database below can handle showcase sign-in.
"""
from copy import deepcopy

from django.conf import settings
from django.db import connections
from django.http import HttpResponseForbidden, HttpResponse
from django.shortcuts import redirect
from django.utils.cache import add_never_cache_headers

from .showcase import DATABASE

PREFIX = "showcase."


def isolated_connection(original):
    config = deepcopy(original.settings_dict)
    if original.vendor != "postgresql" or config["NAME"] == DATABASE:
        raise ValueError("A separate PostgreSQL database is required")
    config.update(NAME=DATABASE, CONN_MAX_AGE=0)
    return type(original)(config, alias="default")


class ShowcaseSession:
    """Runs outside SessionMiddleware. Django connections are thread/context-local."""
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        key = settings.SESSION_COOKIE_NAME
        cookie = request.COOKIES.get(key, "")
        entering = request.path_info.startswith("/demo/enter/")
        current = cookie.startswith(PREFIX)
        if not (entering or current):
            return self.get_response(request)
        if not settings.DEMO_PORTAL:
            response = redirect("/")
            response.delete_cookie(key)
            return response
        if current:
            request.COOKIES[key] = cookie[len(PREFIX):]
        else:
            # Do not pass a production session key into the presentation database.
            request.COOKIES.pop(key, None)
        if request.path_info.startswith(("/admin/", "/api/me/delete/", "/api/cron/", "/api/admin-demo/",
                                         "/accounts/signup/", "/accounts/verify/", "/api/contact/")):
            return HttpResponseForbidden("Not available in the demo.")
        if current and request.path_info in ("/accounts/login/", "/accounts/admin-login/", "/officer/login/"):
            response = redirect("/")
            response.delete_cookie(key)
            return response
        original = connections["default"]
        try:
            db = isolated_connection(original)
        except ValueError:
            return HttpResponse("Demo unavailable. Check the isolated database configuration.", status=503)
        connections["default"] = db
        request.showcase = True
        try:
            response = self.get_response(request)
            if key in response.cookies and response.cookies[key].value:
                session = response.cookies[key]
                session.set(key, PREFIX + session.value, PREFIX + session.value)
            add_never_cache_headers(response)
            return response
        finally:
            connections["default"] = original
            db.close()
