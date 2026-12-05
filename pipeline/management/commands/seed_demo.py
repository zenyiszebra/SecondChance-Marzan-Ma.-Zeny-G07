"""Create the demo accounts (one per role) and about 55 sample inmates.

    python manage.py seed_demo
    python manage.py seed_demo --password "Another-Test-Pass1"

Safe to run again: existing accounts get the password reset and existing inmate
numbers are skipped, so nothing is duplicated.
"""
import random
from datetime import date, timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import User
from pipeline.models import (
    BehaviorReport, Inmate, ProgressRecord, ReleaseChecklistItem,
)

DEFAULT_PASSWORD = 'SecondChance#Test2026'
INMATE_COUNT = 55

FIRST_NAMES = [
    'Juan', 'Mario', 'Jose', 'Ramon', 'Carlo', 'Miguel', 'Andres', 'Luis', 'Rafael', 'Noel',
    'Eduardo', 'Felix', 'Gabriel', 'Henry', 'Ivan', 'Jericho', 'Kenneth', 'Lorenzo', 'Marco',
    'Nathan', 'Oscar', 'Paolo', 'Ruben', 'Santiago', 'Tomas', 'Victor', 'Warren', 'Arnel',
]
LAST_NAMES = [
    'Santos', 'Reyes', 'Cruz', 'Bautista', 'Ocampo', 'Garcia', 'Mendoza', 'Torres', 'Flores',
    'Villanueva', 'Ramos', 'Aquino', 'Castillo', 'Navarro', 'Domingo', 'Salazar', 'Pascual',
    'Lacson', 'Mercado', 'Valdez', 'Soriano', 'Dizon', 'Tolentino', 'Maceda', 'Abad',
]
POSITIVE = ['Completed workshop with distinction', 'Helped a fellow inmate with studies', 'Perfect attendance this month', 'Volunteered for kitchen duty']
NEUTRAL = ['Routine conduct review', 'Family visit went well', 'Requested a transfer of work detail']
INCIDENT = ['Verbal altercation during meal time', 'Missed a scheduled counseling session', 'Contraband found during inspection']


class Command(BaseCommand):
    help = 'Create demo accounts (admin, staff, reviewer) and sample inmate data.'

    def add_arguments(self, parser):
        parser.add_argument('--password', default=DEFAULT_PASSWORD, help='Password for the demo accounts.')

    @transaction.atomic
    def handle(self, *args, **options):
        password = options['password']
        rng = random.Random(327)
        today = timezone.localdate()

        admin = self._account('admin_demo', User.Role.ADMIN, 'Alma', 'Admin', password)
        staff1 = self._account('staff_demo', User.Role.STAFF, 'Sam', 'Staff', password)
        staff2 = self._account('staff_demo2', User.Role.STAFF, 'Stella', 'Santos', password)
        self._account('reviewer_demo', User.Role.REVIEWER, 'Rey', 'Reviewer', password)

        owners = [staff1, staff2, admin]
        created = 0
        for n in range(1, INMATE_COUNT + 1):
            number = f'SC-2026-{n:03d}'
            if Inmate.objects.filter(inmate_number=number).exists():
                continue
            self._make_inmate(rng, today, number, owners[n % 3])
            created += 1

        self.stdout.write(self.style.SUCCESS(
            f'Done. {created} new inmates ({Inmate.objects.count()} in total).'
        ))
        self.stdout.write('Accounts: admin_demo, staff_demo, staff_demo2, reviewer_demo')

    def _account(self, username, role, first, last, password):
        user, _ = User.objects.get_or_create(
            username=username,
            defaults={'email': f'{username}@example.com', 'role': role,
                      'first_name': first, 'last_name': last},
        )
        user.role = role
        user.is_active = True
        user.is_staff = role == User.Role.ADMIN
        user.is_superuser = role == User.Role.ADMIN
        user.set_password(password)
        user.save()
        return user

    def _make_inmate(self, rng, today, number, owner):
        start = today - timedelta(days=rng.randint(240, 1500))
        end = start + timedelta(days=rng.randint(1600, 5000))
        born = date(start.year - rng.randint(21, 55), rng.randint(1, 12), rng.randint(1, 28))
        inmate = Inmate.objects.create(
            inmate_number=number,
            first_name=rng.choice(FIRST_NAMES),
            last_name=rng.choice(LAST_NAMES),
            date_of_birth=born,
            sentence_start=start,
            sentence_end=end,
            created_by=owner,
            notes=rng.choice(['', '', 'Eligible for work program.', 'Prefers vocational training.']),
        )

        stages = [value for value, _ in ProgressRecord.Stage.choices]
        finished = rng.choices(range(len(stages) + 1), weights=[1, 2, 3, 3, 3, 2, 2])[0]
        span = max((today - start).days, 1)
        records = []
        for index, stage in enumerate(stages):
            if index < finished:
                done_on = start + timedelta(days=int(span * (index + 1) / (len(stages) + 1)))
                records.append(ProgressRecord(
                    inmate=inmate, stage=stage, status=ProgressRecord.Status.COMPLETED,
                    hours_completed=rng.randint(20, 400), completed_on=done_on,
                    remarks='Completed all requirements.', recorded_by=owner,
                ))
            elif index == finished:
                records.append(ProgressRecord(
                    inmate=inmate, stage=stage, status=ProgressRecord.Status.IN_PROGRESS,
                    hours_completed=rng.randint(0, 120), remarks='Ongoing.', recorded_by=owner,
                ))
        ProgressRecord.objects.bulk_create(records)

        reports = []
        for _ in range(rng.randint(0, 4)):
            category = rng.choices(
                [BehaviorReport.Category.POSITIVE, BehaviorReport.Category.NEUTRAL,
                 BehaviorReport.Category.INCIDENT], weights=[5, 3, 1])[0]
            pool = {'positive': POSITIVE, 'neutral': NEUTRAL, 'incident': INCIDENT}[category]
            when = max(start, today - timedelta(days=rng.randint(1, 170)))
            reports.append(BehaviorReport(
                inmate=inmate, category=category, report_date=when,
                summary=rng.choice(pool), reported_by=owner,
            ))
        BehaviorReport.objects.bulk_create(reports)

        items = [value for value, _ in ReleaseChecklistItem.Item.choices]
        ticks = rng.randint(0, 3) if finished < 5 else rng.randint(2, 6)
        ReleaseChecklistItem.objects.bulk_create([
            ReleaseChecklistItem(
                inmate=inmate, item=item, is_done=True,
                completed_on=today - timedelta(days=rng.randint(1, 60)), updated_by=owner,
            )
            for item in items[:ticks]
        ])
