from django.conf import settings
from django.contrib.auth import login
from django.db import connection, DatabaseError
from django.http import Http404, JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from accounts.models import Profile, Role
from accounts.showcase import CITIZENS, DATABASE, OFFICERS, ROSTER


@never_cache
def portal(request, error=False):
    return render(request, "web/portal.html", {
        "officers": OFFICERS, "citizens": CITIZENS, "error": error, "nav": "portal",
    }, status=503 if error else 200)


@require_POST
def enter(request, slug):
    person = ROSTER.get(slug)
    if not (person and settings.DEMO_PORTAL and getattr(request, "showcase", False)):
        raise Http404
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT current_database()")
            if cursor.fetchone()[0] != DATABASE:
                raise Http404
        profile = Profile.objects.select_related("user").get(
            user__username=person.email, user__email=person.email, user__is_active=True,
            user__is_staff=False, user__is_superuser=False, role=person.role, department_id=person.department,
        )
        if profile.user.has_usable_password() or (person.role == Role.CITIZEN and not profile.can_file):
            raise Http404
        request.session.flush()
        login(request, profile.user, backend=settings.AUTHENTICATION_BACKENDS[0])
        request.session.set_expiry(3600)
    except (Profile.DoesNotExist, DatabaseError):
        return portal(request, error=True)
    destination = redirect("my" if person.role == Role.CITIZEN else "officer_desk")
    if request.headers.get("Accept") == "application/json":
        return JsonResponse({"dashboard": destination.url})
    return destination
