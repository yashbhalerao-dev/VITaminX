"""Public synthetic identities. Never select a staff account by user-supplied email or primary key."""
from dataclasses import dataclass

from accounts.management.commands.create_demo_users import LEGACY_OFFICER_USERNAMES
from accounts.models import Role

DATABASE = "nivaran_showcase"


@dataclass(frozen=True)
class Person:
    slug: str
    name: str
    email: str
    role: str
    label: str
    department: str | None = None

    @property
    def initials(self):
        return "".join(part[0] for part in self.name.split())


DESKS = (
    ("Aniket Deshmukh", "Public Works"),
    ("Neha Kulkarni", "Water Supply"),
    ("Prasad Shinde", "Sanitation"),
    ("Kavita Joshi", "Public Health"),
    ("Aditya More", "Electricity Distribution"),
    ("Pallavi Patil", "Revenue"),
    ("Vivek Chavan", "Rural Development"),
    ("Farah Shaikh", "Municipal Administration"),
    ("Smita Jagtap", "Women and Child Development"),
    ("Sagar Kamble", "Social Justice"),
    ("Meera Bhosale", "Education"),
    ("Imran Khan", "Transport"),
    ("Ajay Mane", "Agriculture"),
    ("Geeta Pawar", "Animal Husbandry"),
    ("Ravi Gaikwad", "Food and Civil Supplies"),
    ("Nikita Kadam", "Police / Public Safety Liaison"),
    ("Swati Jadhav", "District Women Support Cell"),
    ("Priya Sable", "District Child Protection Unit"),
    ("Rohan Naik", "Disaster Management"),
    ("Amit Wagh", "District Grievance Coordination"),
)
OFFICERS = [Person("supervisor", "Anjali Patwardhan", "supervisor@nivaran.demo", Role.SUPERVISOR, "All departments")]
for number, (name, label) in enumerate(DESKS, 1):
    code = f"D{number:03}"
    email = LEGACY_OFFICER_USERNAMES.get(code, f"officer.{code.lower()}@nivaran.demo")
    OFFICERS.append(Person(code.lower(), name, email, Role.OFFICER, label, code))

CITIZENS = [
    Person("asha", "Asha Pawar", "citizen@nivaran.demo", Role.CITIZEN, "Nanded"),
    Person("ramesh", "Ramesh Jadhav", "citizen.mr@nivaran.demo", Role.CITIZEN, "Kinwat"),
    Person("sana", "Sana Shaikh", "sana.shaikh@nivaran.demo", Role.CITIZEN, "Deglur"),
    Person("omkar", "Omkar Patil", "omkar.patil@nivaran.demo", Role.CITIZEN, "Bhokar"),
    Person("kiran", "Kiran Gaikwad", "kiran.gaikwad@nivaran.demo", Role.CITIZEN, "Hadgaon"),
]
ROSTER = {person.slug: person for person in OFFICERS + CITIZENS}
