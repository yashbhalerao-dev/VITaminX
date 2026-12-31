"""Create demo accounts so both sides of Nivaran can be shown: a verified citizen, every department's officer, a supervisor.

Passwords are given on the command line and never stored in code. Demo citizens get a confirmed (made-up) mobile number so
they can file straight away; real citizens confirm theirs with a one-time code.
"""
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from accounts.models import Profile, Role
from core.models import Department

User = get_user_model()

# (email, name, role, mobile, language)
DEMO = [
    ("citizen@nivaran.demo", "Asha Pawar", Role.CITIZEN, "+919876500001", "en"),
    ("citizen.mr@nivaran.demo", "Ramesh Jadhav", Role.CITIZEN, "+919876500002", "mr"),
    ("supervisor@nivaran.demo", "District Supervisor", Role.SUPERVISOR, "", "en"),
]

LEGACY_OFFICER_USERNAMES = {
    "D001": "officer.works@nivaran.demo",
    "D002": "officer.water@nivaran.demo",
    "D005": "officer.power@nivaran.demo",
    "D009": "officer.women@nivaran.demo",
}


class Command(BaseCommand):
    help = "Create demo citizen, every department officer and supervisor accounts (password is given on the command line)."

    def add_arguments(self, parser):
        parser.add_argument("--password", required=True, help="Password for all demo accounts (min 8 characters)")

    def handle(self, *args, **opts):
        if len(opts["password"]) < 8:
            raise CommandError("Use a password of at least 8 characters.")
        departments = list(Department.objects.order_by("department_id"))
        if not departments:
            raise CommandError("No departments found. Run load_seed_data first.")

        now = timezone.now()
        accounts = [
            (email, name, role, None, phone, lang)
            for email, name, role, phone, lang in DEMO
        ]
        accounts.extend(
            (
                LEGACY_OFFICER_USERNAMES.get(dept.department_id, f"officer.{dept.department_id.lower()}@nivaran.demo"),
                f"Demo {dept.name}",
                Role.OFFICER,
                dept,
                "",
                "en",
            )
            for dept in departments
        )

        for email, name, role, dept, phone, lang in accounts:
            user, _ = User.objects.get_or_create(username=email, defaults={"email": email, "first_name": name})
            user.first_name, user.email = name, email
            user.set_password(opts["password"])
            user.save()
            fields = {"role": role, "department": dept, "language": lang}
            if role == Role.CITIZEN:
                fields.update(phone=phone, phone_verified_at=now, email_verified_at=now, consent_at=now)
            Profile.objects.update_or_create(user=user, defaults=fields)
            self.stdout.write(f"{role:<10} {email}" + (f"  ({dept.name})" if dept else "") + (f"  {phone}" if phone else ""))
