"""Populate only the standalone presentation database. Never reset ongoing demo work."""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.utils import timezone

from accounts.models import Profile, Role
from accounts.showcase import CITIZENS, DATABASE, ROSTER
from agents import actions
from core.models import Category, Department
from core.seed import load_all
from grievances.models import Grievance, Status

# Category, locality, description, department update. Each row belongs to a different resident.
CASES = [
    [
        (3, "Vishnupuri", "A leaking supply pipe is flooding the lane beside the library.", "A plumber is checking the joint."),
        (1, "Shivaji Nagar", "Two potholes at the crossing make it hard to cycle to school.", "The road crew has measured both patches."),
        (9, "Gokul Nagar", "The light at the east entrance to the market stays dark after sunset.", "The technician replaced the driver and tested the lamp."),
        (11, "Civil Lines", "The drinking water cooler at the health centre is out of order.", "The maintenance team replaced the filter and restarted the cooler."),
        (28, "Taroda", "The district desk sent a childcare centre registration query to the wrong office.", "Women and Child Development is checking the registration."),
    ],
    [
        (22, "Market yard", "Farmers need a soil testing visit before the next sowing cycle.", "An extension worker will visit the market yard."),
        (24, "Dairy lane", "The weekly veterinary van has missed two scheduled visits.", "A substitute vehicle is being arranged."),
        (4, "Station Road", "Water arrives for only ten minutes each morning on our lane.", "The distribution valve was cleared and pressure restored."),
        (20, "School Road", "Rainwater is entering the reading room through broken roof tiles.", "The damaged tiles were replaced and the roof checked."),
        (15, "Gram panchayat", "The village service desk has no posted opening hours.", "The block office is reviewing service hours."),
    ],
    [
        (6, "Weekly market", "The waste truck missed the vegetable stalls for three days.", "A collection team is checking the missed route."),
        (25, "Gandhi Chowk", "The ration shop has not displayed the monthly stock statement.", "The supply inspector has requested the stock register."),
        (21, "Bus stand", "A loose bench at the bus shelter tips over when passengers sit down.", "The depot team anchored the bench and checked all bolts."),
        (13, "Tehsil office", "My residence certificate is still pending after document verification.", "The certificate has been issued for collection."),
        (19, "Ambedkar Nagar", "The welfare application portal still shows a missing document after upload.", "The welfare desk is matching the upload to the application."),
    ],
    [
        (27, "River Road", "Storm debris is blocking access to the low bridge.", "The district response team is checking the access road."),
        (16, "Central park", "A broken gate lets stray cattle enter the play area.", "The maintenance crew has ordered a replacement hinge."),
        (2, "College Road", "A loose paving slab near the college gate catches pedestrians' feet.", "The slab has been reset flush with the footpath."),
        (8, "Old bazaar", "A blocked drain overflows near the entrance to the shops.", "The drain was cleared and the cover refitted."),
        (26, "Market crossing", "A crowd near the evening market is blocking the emergency exit.", "The safety liaison is coordinating an inspection."),
    ],
    [
        (17, "Transit stop", "A confidential safety concern at the evening bus stop needs a support officer.", "A support officer is reviewing the confidential request."),
        (29, "Main Road", "Repeated repairs to a culvert have failed and two departments need to coordinate.", "A joint inspection is being scheduled."),
        (5, "North ward", "Tap water has looked cloudy since the supply main was repaired.", "The main was flushed and the water sample checked."),
        (7, "Lake Road", "Loose waste has built up along the walking path beside the lake.", "Waste was removed and a collection bin installed."),
        (18, "School zone", "A child protection referral near a school needs confidential follow-up.", "The protection unit is reviewing the referral."),
    ],
]


def seed():
    if not Department.objects.exists():
        load_all(embed=False)
    if set(Department.objects.values_list("pk", flat=True)) != {p.department for p in ROSTER.values() if p.department}:
        raise CommandError("Department roster mismatch")
    users = {}
    now = timezone.now()
    for index, p in enumerate(ROSTER.values()):
        user, created = get_user_model().objects.get_or_create(username=p.email, defaults={
            "first_name": p.name, "email": p.email, "password": "!",
        })
        if created:
            fields = {"role": p.role, "department_id": p.department}
            if p.role == Role.CITIZEN:
                fields.update(phone=f"+9100000000{index:02}", phone_verified_at=now, email_verified_at=now, consent_at=now)
            Profile.objects.filter(user=user).update(**fields)
        elif (user.has_usable_password() or user.profile.role != p.role or user.profile.department_id != p.department
              or user.is_superuser or user.is_staff):
            raise CommandError("Unexpected identity in showcase database")
        users[p.slug] = user
    for i, (person, rows) in enumerate(zip(CITIZENS, CASES, strict=True)):
        for j, (cid, place, text, reply) in enumerate(rows):
            marker = f"showcase-{person.slug}-{cid}"
            if Grievance.objects.filter(channel="demo", reporter_key=marker).exists():
                continue
            cat = Category.objects.get(pk=f"C{cid:03}")
            dept = "D009" if cid == 28 else cat.department_id
            officer = users[dept.lower()]
            start = now - timedelta(hours=[3, 18, 42, 144, 11][j], minutes=i*23)
            g = Grievance.objects.create(
                channel="demo", citizen=users[person.slug], reporter_key=marker, created_at=start,
                category=cat, department_id=dept, assigned_to=officer, assignee=officer.first_name,
                description=text, original_text=text, summary=text, taluka=person.label, locality=place,
                sensitive=cat.sensitive, identity_hiding=cat.identity_hiding, priority=cat.default_priority,
                requires_human_review=j in (0, 4), due_at=start + timedelta(days=cat.sla_days),
                contact_name="" if cat.identity_hiding else person.name, intake_method="demo",
            )
            actions.add_event(g, "CITIZEN", "submitted", to_status=Status.SUBMITTED)
            actions.add_event(g, "HUMAN_OFFICER", "assigned")
            if j:
                actions.set_status(g, Status.UNDER_HUMAN_REVIEW if j == 4 else Status.ROUTED, actor="HUMAN_OFFICER")
                actions.add_event(g, "HUMAN_OFFICER", "officer_reply", reply)
            if j in (2, 3):
                actions.set_status(g, Status.RESOLVED_PENDING, actor="HUMAN_OFFICER")
            if j == 3:
                actions.set_status(g, Status.CLOSED, actor="CITIZEN")
            for k, event in enumerate(g.events.all()):
                event.timestamp = start + timedelta(hours=k*2 if j else 0, minutes=k*5)
                event.save(update_fields=["timestamp"])
            finished = start + timedelta(hours=8, minutes=20) if j in (2, 3) else None
            Grievance.objects.filter(pk=g.pk).update(updated_at=event.timestamp, resolved_at=finished,
                                                      awaiting_citizen_since=finished if j == 2 else None)


class Command(BaseCommand):
    help = "Seed the isolated nivaran_showcase database without replacing existing complaints."

    @transaction.atomic
    def handle(self, *args, **kwargs):
        if connection.vendor != "postgresql" or connection.settings_dict["NAME"] != DATABASE:
            raise CommandError("Select the separate nivaran_showcase PostgreSQL database.")
        with connection.cursor() as cursor:
            cursor.execute("SELECT current_database(), pg_advisory_xact_lock(7163501)")
            if cursor.fetchone()[0] != DATABASE:
                raise CommandError("Database mismatch")
        seed()
        self.stdout.write(f"{len(ROSTER)} demo users, {Grievance.objects.filter(channel='demo').count()} complaints")
