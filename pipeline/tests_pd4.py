from datetime import timedelta
from io import StringIO

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User

from .models import AuditLog, BehaviorReport, Inmate, ProgressRecord, ReleaseChecklistItem
from .readiness import calculate_readiness, conduct_score
from .tests import PASSWORD, make_inmate, make_user


def report(category, days_ago=1):
    return BehaviorReport(category=category, report_date=timezone.localdate() - timedelta(days=days_ago))


def done(status=ProgressRecord.Status.COMPLETED):
    return ProgressRecord(status=status)


class ReadinessScoreTests(TestCase):
    def test_empty_file_scores_ten(self):
        # 0 stages + 0 checklist + default conduct 50/100 * 20 points
        self.assertEqual(calculate_readiness([], [], [])['score'], 10)

    def test_everything_done_scores_one_hundred(self):
        records = [done() for _ in range(6)]
        items = [ReleaseChecklistItem(is_done=True) for _ in range(6)]
        positives = [report('positive') for _ in range(5)]
        result = calculate_readiness(records, positives, items)
        self.assertEqual(result['score'], 100)
        self.assertEqual(result['label'], 'Ready for release review')

    def test_in_progress_stage_does_not_count(self):
        records = [done(ProgressRecord.Status.IN_PROGRESS)]
        self.assertEqual(calculate_readiness(records, [], [])['stages_done'], 0)

    def test_conduct_rules(self):
        self.assertEqual(conduct_score([]), 50)
        self.assertEqual(conduct_score([report('positive')]), 60)
        self.assertEqual(conduct_score([report('incident')]), 35)
        self.assertEqual(conduct_score([report('neutral')]), 50)
        self.assertEqual(conduct_score([report('incident')] * 10), 0)
        self.assertEqual(conduct_score([report('positive')] * 10), 100)

    def test_old_reports_are_ignored(self):
        self.assertEqual(conduct_score([report('incident', days_ago=400)]), 50)

    def test_labels(self):
        self.assertEqual(calculate_readiness([], [report('incident')] * 5, [])['label'], 'Needs more preparation')
        records = [done() for _ in range(5)]
        self.assertEqual(calculate_readiness(records, [], [])['label'], 'On track')


class ChecklistTests(TestCase):
    def setUp(self):
        self.staff = make_user('staff1')
        self.inmate = make_inmate(self.staff)
        self.client.login(username='staff1', password=PASSWORD)

    def toggle(self, item='housing'):
        return self.client.post(reverse('pipeline:checklist_toggle', args=[self.inmate.pk, item]))

    def test_toggle_on_then_off(self):
        self.toggle()
        row = ReleaseChecklistItem.objects.get(inmate=self.inmate, item='housing')
        self.assertTrue(row.is_done)
        self.assertIsNotNone(row.completed_on)
        self.toggle()
        row.refresh_from_db()
        self.assertFalse(row.is_done)
        self.assertIsNone(row.completed_on)
        self.assertEqual(ReleaseChecklistItem.objects.count(), 1)

    def test_toggle_is_post_only(self):
        url = reverse('pipeline:checklist_toggle', args=[self.inmate.pk, 'housing'])
        self.assertEqual(self.client.get(url).status_code, 405)

    def test_unknown_item_is_404(self):
        self.assertEqual(self.toggle('nonsense').status_code, 404)

    def test_other_staff_cannot_toggle(self):
        make_user('staff2')
        self.client.login(username='staff2', password=PASSWORD)
        self.assertEqual(self.toggle().status_code, 404)
        self.assertEqual(ReleaseChecklistItem.objects.count(), 0)

    def test_reviewer_cannot_toggle(self):
        make_user('rev', User.Role.REVIEWER)
        self.client.login(username='rev', password=PASSWORD)
        self.assertEqual(self.toggle().status_code, 302)
        self.assertEqual(ReleaseChecklistItem.objects.count(), 0)

    def test_checklist_raises_readiness_on_detail_page(self):
        before = self.client.get(self.inmate.get_absolute_url()).context['readiness']['score']
        self.toggle()
        after = self.client.get(self.inmate.get_absolute_url()).context['readiness']['score']
        self.assertGreater(after, before)


class BehaviorReportTests(TestCase):
    def setUp(self):
        self.staff = make_user('staff1')
        self.inmate = make_inmate(self.staff)
        self.client.login(username='staff1', password=PASSWORD)
        self.url = reverse('pipeline:behavior_create', args=[self.inmate.pk])

    def data(self, **extra):
        data = {
            'category': 'positive',
            'report_date': (timezone.localdate() - timedelta(days=2)).isoformat(),
            'summary': 'Helped in the workshop', 'details': '',
        }
        data.update(extra)
        return data

    def test_create_report(self):
        response = self.client.post(self.url, self.data())
        self.assertRedirects(response, self.inmate.get_absolute_url())
        saved = BehaviorReport.objects.get()
        self.assertEqual(saved.reported_by, self.staff)
        self.assertEqual(saved.inmate, self.inmate)

    def test_future_date_is_rejected(self):
        future = (timezone.localdate() + timedelta(days=3)).isoformat()
        response = self.client.post(self.url, self.data(report_date=future))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(BehaviorReport.objects.count(), 0)

    def test_date_before_sentence_start_is_rejected(self):
        response = self.client.post(self.url, self.data(report_date='2020-01-01'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(BehaviorReport.objects.count(), 0)

    def test_edit_and_delete(self):
        self.client.post(self.url, self.data())
        saved = BehaviorReport.objects.get()
        self.client.post(
            reverse('pipeline:behavior_edit', args=[saved.pk]),
            self.data(category='incident', summary='Changed'),
        )
        saved.refresh_from_db()
        self.assertEqual((saved.category, saved.summary), ('incident', 'Changed'))
        delete_url = reverse('pipeline:behavior_delete', args=[saved.pk])
        self.assertEqual(self.client.get(delete_url).status_code, 200)
        self.assertTrue(BehaviorReport.objects.exists())  # GET never deletes
        self.client.post(delete_url)
        self.assertFalse(BehaviorReport.objects.exists())

    def test_other_staff_cannot_touch_report(self):
        self.client.post(self.url, self.data())
        saved = BehaviorReport.objects.get()
        make_user('staff2')
        self.client.login(username='staff2', password=PASSWORD)
        self.assertEqual(self.client.post(self.url, self.data()).status_code, 404)
        self.assertEqual(
            self.client.post(reverse('pipeline:behavior_delete', args=[saved.pk])).status_code, 404
        )
        self.assertEqual(BehaviorReport.objects.count(), 1)

    def test_reviewer_cannot_add_but_can_see(self):
        make_user('rev', User.Role.REVIEWER)
        self.client.login(username='rev', password=PASSWORD)
        self.assertEqual(self.client.post(self.url, self.data()).status_code, 302)
        self.assertEqual(BehaviorReport.objects.count(), 0)
        self.assertEqual(self.client.get(self.inmate.get_absolute_url()).status_code, 200)


class AuditLogTests(TestCase):
    def setUp(self):
        self.staff = make_user('staff1')
        self.client.login(username='staff1', password=PASSWORD)

    def test_inmate_lifecycle_is_logged(self):
        from .tests import form_data
        self.client.post(reverse('pipeline:inmate_create'), form_data())
        inmate = Inmate.objects.get()
        self.client.post(
            reverse('pipeline:inmate_edit', args=[inmate.pk]), form_data(first_name='Changed')
        )
        self.client.post(reverse('pipeline:inmate_delete', args=[inmate.pk]))
        actions = list(AuditLog.objects.order_by('id').values_list('action', 'object_type'))
        self.assertEqual(actions, [('create', 'Inmate'), ('update', 'Inmate'), ('delete', 'Inmate')])
        self.assertEqual(AuditLog.objects.first().username, 'staff1')

    def test_entry_survives_inmate_delete(self):
        inmate = make_inmate(self.staff)
        self.client.post(reverse('pipeline:inmate_delete', args=[inmate.pk]))
        entry = AuditLog.objects.get(action='delete')
        self.assertIn('SC-001', entry.object_repr)
        self.assertIsNone(entry.inmate)

    def test_stage_behavior_and_checklist_are_logged(self):
        inmate = make_inmate(self.staff)
        self.client.post(reverse('pipeline:progress_create', args=[inmate.pk]), {
            'stage': 'assessment', 'status': 'in_progress', 'hours_completed': 3, 'remarks': '',
        })
        self.client.post(reverse('pipeline:behavior_create', args=[inmate.pk]), {
            'category': 'neutral', 'report_date': timezone.localdate().isoformat(),
            'summary': 'Note', 'details': '',
        })
        self.client.post(reverse('pipeline:checklist_toggle', args=[inmate.pk, 'housing']))
        types = set(AuditLog.objects.values_list('object_type', flat=True))
        self.assertEqual(types, {'Stage record', 'Behavior report', 'Release checklist'})

    def test_failed_validation_is_not_logged(self):
        self.client.post(reverse('pipeline:inmate_create'), {'inmate_number': ''})
        self.assertEqual(AuditLog.objects.count(), 0)

    def test_only_admin_can_open_the_audit_page(self):
        url = reverse('pipeline:audit_log')
        self.assertEqual(self.client.get(url).status_code, 302)  # staff are sent to their dashboard
        make_user('rev', User.Role.REVIEWER)
        self.client.login(username='rev', password=PASSWORD)
        self.assertEqual(self.client.get(url).status_code, 302)
        make_user('boss', User.Role.ADMIN)
        self.client.login(username='boss', password=PASSWORD)
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_admin_can_filter_the_log(self):
        inmate = make_inmate(self.staff)
        self.client.post(reverse('pipeline:inmate_delete', args=[inmate.pk]))
        make_user('boss', User.Role.ADMIN)
        self.client.login(username='boss', password=PASSWORD)
        response = self.client.get(reverse('pipeline:audit_log'), {'action': 'delete', 'q': 'staff1'})
        self.assertContains(response, 'SC-001')
        response = self.client.get(reverse('pipeline:audit_log'), {'action': 'create'})
        self.assertNotContains(response, 'SC-001')


class InmateListPageTests(TestCase):
    def test_list_shows_readiness_and_paginates(self):
        staff = make_user('staff1')
        for n in range(30):
            make_inmate(staff, number=f'SC-{n:03d}')
        self.client.login(username='staff1', password=PASSWORD)
        response = self.client.get(reverse('pipeline:inmate_list'))
        self.assertContains(response, '/ 100')
        self.assertEqual(len(response.context['inmates']), 25)
        second = self.client.get(reverse('pipeline:inmate_list'), {'page': 2})
        self.assertEqual(len(second.context['inmates']), 5)
        self.assertEqual(self.client.get(reverse('pipeline:inmate_list'), {'page': 'abc'}).status_code, 200)


class SeedCommandTests(TestCase):
    def test_seed_creates_accounts_and_data_and_is_repeatable(self):
        call_command('seed_demo', stdout=StringIO())
        self.assertEqual(Inmate.objects.count(), 55)
        for username, role in [('admin_demo', 'admin'), ('staff_demo', 'staff'), ('reviewer_demo', 'reviewer')]:
            self.assertEqual(User.objects.get(username=username).role, role)
        self.assertTrue(User.objects.get(username='admin_demo').is_superuser)
        self.assertTrue(self.client.login(username='staff_demo', password='SecondChance#Test2026'))
        call_command('seed_demo', stdout=StringIO())
        self.assertEqual(Inmate.objects.count(), 55)
        self.assertEqual(User.objects.count(), 4)

    def test_seeded_data_passes_database_constraints(self):
        call_command('seed_demo', stdout=StringIO())
        self.assertTrue(ProgressRecord.objects.exists())
        self.assertTrue(BehaviorReport.objects.exists())
        self.assertTrue(ReleaseChecklistItem.objects.exists())
        for inmate in Inmate.objects.all():
            inmate.full_clean()
