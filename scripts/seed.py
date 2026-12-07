"""Fill the database with a realistic demo agency (users + workers + documents).

    python -m scripts.seed

Idempotent: users are created if missing; workers are only seeded when the table is empty.
Demo only: all people and passport numbers are fictional. Change the default passwords
(SEED_ADMIN_PASSWORD / SEED_STAFF_PASSWORD) for anything beyond a local demo.
"""

import asyncio
from datetime import date, timedelta

from app.core.config import get_settings
from app.core.database import SessionLocal, engine
from app.core.security import hash_password
from app.modules.auth.models import Role
from app.modules.auth.repositories import UserRepository
from app.modules.documents.models import DocStatus, DocType
from app.modules.documents.repositories import DocumentRepository
from app.modules.workers.models import Stage
from app.modules.workers.repositories import WorkerRepository
from app.modules.workers.schemas import WorkerCreate
from app.modules.workers.services import WorkerService

# name, passport, district, country, job title, stage
WORKERS = [
    ("Md. Rahim Uddin", "A04127389", "Cumilla", "Saudi Arabia", "Electrician", Stage.MEDICAL),
    ("Abdul Karim", "A05583120", "Brahmanbaria", "Saudi Arabia", "Mason", Stage.REGISTERED),
    ("Jamal Hossain", "A03391847", "Noakhali", "Malaysia", "Factory Operator", Stage.MEDICAL),
    ("Shahidul Islam", "A06120934", "Chandpur", "UAE", "Welder", Stage.VISA),
    ("Rafiqul Islam", "A02874561", "Sylhet", "Qatar", "Steel Fixer", Stage.DOCUMENTS),
    ("Mizanur Rahman", "A07741205", "Tangail", "Saudi Arabia", "Driver", Stage.MEDICAL),
    ("Sohel Rana", "A01965473", "Munshiganj", "UAE", "Security Guard", Stage.TRAINING),
    ("Nurul Amin", "A08233716", "Narsingdi", "Malaysia", "Plantation Worker", Stage.BMET),
    ("Faruk Ahmed", "A04456092", "Feni", "Kuwait", "Cook", Stage.VISA),
    ("Kamrul Hasan", "A05912384", "Gazipur", "Saudi Arabia", "Plumber", Stage.VISA),
    ("Anwar Hossain", "A03078651", "Mymensingh", "Oman", "Mason", Stage.TRAINING),
    ("Delwar Hossain", "A06689127", "Faridpur", "Qatar", "Driver", Stage.FLIGHT),
    ("Monir Hossain", "A02215849", "Cumilla", "Singapore", "Construction Worker", Stage.BMET),
    ("Billal Hossain", "A07354068", "Brahmanbaria", "UAE", "Cleaner", Stage.MEDICAL),
    ("Habibur Rahman", "A01847293", "Noakhali", "Malaysia", "Factory Operator", Stage.DOCUMENTS),
    ("Alamgir Kabir", "A08590312", "Chandpur", "Saudi Arabia", "Electrician", Stage.FLIGHT),
    ("Selim Reza", "A04003875", "Sylhet", "Qatar", "Carpenter", Stage.REGISTERED),
    ("Jahangir Alam", "A05276941", "Tangail", "Oman", "Painter", Stage.DOCUMENTS),
    ("Mostafizur Rahman", "A03649208", "Munshiganj", "Kuwait", "Driver", Stage.REGISTERED),
    ("Abul Kalam", "A06831472", "Narsingdi", "Saudi Arabia", "Mason", Stage.DEPLOYED),
    ("Nasima Begum", "B01357924", "Gazipur", "Oman", "Housemaid", Stage.TRAINING),
    ("Rokeya Khatun", "B02468135", "Mymensingh", "Jordan", "Garments Operator", Stage.BMET),
    ("Shirin Akter", "B03579246", "Faridpur", "UAE", "Caregiver", Stage.MEDICAL),
    ("Parvin Sultana", "B04681357", "Cumilla", "Saudi Arabia", "Housemaid", Stage.VISA),
    ("Sumon Mia", "A09012345", "Feni", "Malaysia", "Factory Operator", Stage.DEPLOYED),
]

STAGE_ORDER = list(Stage)

# Deliberate "needs attention" cases so the dashboard and chat have something to show.
# (worker index, document, status, days from today; negative = already expired)
ALERTS = [
    (2, DocType.MEDICAL, DocStatus.VERIFIED, 4),
    (3, DocType.PASSPORT, DocStatus.VERIFIED, -12),
    (5, DocType.MEDICAL, DocStatus.VERIFIED, 9),
    (6, DocType.POLICE_CLEARANCE, DocStatus.VERIFIED, 14),
    (8, DocType.PASSPORT, DocStatus.VERIFIED, 21),
    (9, DocType.MEDICAL, DocStatus.VERIFIED, -2),
    (11, DocType.VISA, DocStatus.VERIFIED, 18),
    (13, DocType.MEDICAL, DocStatus.VERIFIED, 27),
]


def planned_documents(index: int, stage: Stage) -> dict[DocType, tuple[DocStatus, int | None, str | None]]:
    """Which documents a worker at this stage would realistically have, and their expiry (days)."""
    s = STAGE_ORDER.index(stage)
    docs: dict[DocType, tuple[DocStatus, int | None, str | None]] = {}
    docs[DocType.PASSPORT] = (
        (DocStatus.SUBMITTED if s == 0 else DocStatus.VERIFIED),
        700 + (index * 37) % 900,
        None,
    )
    if s >= 1:
        docs[DocType.POLICE_CLEARANCE] = (
            DocStatus.SUBMITTED if s == 1 else DocStatus.VERIFIED,
            90 + (index * 13) % 150,
            None,
        )
    if s >= 2:
        docs[DocType.MEDICAL] = (
            DocStatus.SUBMITTED if s == 2 else DocStatus.VERIFIED,
            35 + (index * 11) % 55,
            None,
        )
    if s >= 3:
        docs[DocType.TRAINING_CERT] = (DocStatus.SUBMITTED if s == 3 else DocStatus.VERIFIED, None, None)
    if s >= 4:
        docs[DocType.BMET_CARD] = (DocStatus.SUBMITTED if s == 4 else DocStatus.VERIFIED, 700, None)
    if s >= 5:
        docs[DocType.VISA] = (
            DocStatus.SUBMITTED if s == 5 else DocStatus.VERIFIED,
            100 + (index * 17) % 250,
            None,
        )
    if s >= 6:
        docs[DocType.FLIGHT_TICKET] = (DocStatus.SUBMITTED if s == 6 else DocStatus.VERIFIED, None, None)
    return docs


async def seed_users(session) -> None:
    settings = get_settings()
    users = UserRepository(session)
    for email, name, role, password in [
        ("admin@example.com", "Salma Rahman", Role.ADMIN, settings.seed_admin_password),
        ("staff@example.com", "Tariq Aziz", Role.STAFF, settings.seed_staff_password),
    ]:
        if not await users.get_by_email(email):
            await users.create(email=email, full_name=name, hashed_password=hash_password(password), role=role)
            print(f"created user {email} ({role.value})")
    await users.commit()


async def seed_workers(session) -> None:
    worker_repo = WorkerRepository(session)
    doc_repo = DocumentRepository(session)
    _, existing = await worker_repo.list(limit=1)
    if existing:
        print(f"workers table already has {existing} rows; skipping worker seed")
        return

    service = WorkerService(worker_repo, doc_repo)
    today = date.today()
    created = []
    for i, (name, passport, district, country, job, stage) in enumerate(WORKERS):
        worker = await service.create(
            WorkerCreate(
                full_name=name,
                passport_no=passport,
                phone=f"+880170000{i:04d}",
                district=district,
                destination_country=country,
                job_title=job,
            )
        )
        worker.stage = stage
        docs = {d.doc_type: d for d in await doc_repo.list_for_worker(worker.id)}
        for doc_type, (status, days, notes) in planned_documents(i, stage).items():
            docs[doc_type].status = status
            docs[doc_type].expiry_date = today + timedelta(days=days) if days is not None else None
            docs[doc_type].notes = notes
        created.append((worker, docs))

    for index, doc_type, status, days in ALERTS:
        doc = created[index][1][doc_type]
        doc.status, doc.expiry_date = status, today + timedelta(days=days)

    # One rejected document with a note, as a realistic example.
    rejected = created[4][1][DocType.POLICE_CLEARANCE]
    rejected.status = DocStatus.REJECTED
    rejected.notes = "Name spelling differs from passport. Re-apply with corrected name."

    await session.commit()
    print(f"seeded {len(created)} workers with documents")


async def main() -> None:
    async with SessionLocal() as session:
        await seed_users(session)
        await seed_workers(session)
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
