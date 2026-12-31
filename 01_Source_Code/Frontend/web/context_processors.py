from django.conf import settings

from accounts.models import Role, profile_of

from agents import speech
from core import i18n


def site(request):
    cfg = settings.NIVARAN
    p = profile_of(getattr(request, "user", None))
    lang = i18n.request_lang(request)
    name = ""
    if p:
        name = request.user.get_full_name() or request.user.get_username()
    return {
        "showcase": getattr(request, "showcase", False),
        "csp_nonce": getattr(request, "csp_nonce", ""),
        "LANG": lang,
        "LANG_CHOICES": [("en", "EN", "English"), ("hi", "हिं", "हिन्दी"), ("mr", "मरा", "मराठी")],
        "I18N_VER": i18n.version(),
        "ME": {
            "authenticated": bool(p), "name": name, "is_staff": bool(p and p.is_staff_role), "role": p.role if p else "",
            "wide": bool(p and p.sees_all_departments),
            "is_admin": bool((p and p.role == Role.ADMIN) or getattr(request.user, "is_superuser", False)),
            "department": i18n.department_name(p.department, lang) if (p and p.department) else "",
            "phone_verified": bool(p and p.phone_verified), "can_file": bool(p and p.can_file),
        },
        "SITE": {
            "gemini_speech": speech.available(),
            "sarvam": bool(cfg.get("SARVAM_API_KEY")),
            "name": cfg["PROJECT_NAME"], "github": cfg["GITHUB_URL"], "live": cfg["LIVE_URL"], "demo": cfg["DEMO_MODE"],
        },
    }
