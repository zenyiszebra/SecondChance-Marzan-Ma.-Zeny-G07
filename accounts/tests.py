import io
from datetime import date

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from PIL import Image

from pipeline.models import Inmate

from .models import ProfilePhoto, User

PASSWORD = 'S3cure-Pass!word'


def make_user(username, role=User.Role.STAFF, **extra):
    return User.objects.create_user(
        username=username, email=f'{username}@example.com', password=PASSWORD, role=role, **extra
    )


class RegistrationTests(TestCase):
    def data(self, **extra):
        base = {
            'first_name': 'Ana', 'last_name': 'Cruz', 'username': 'anacruz',
            'email': 'ana@example.com', 'contact_number': '09171234567',
            'role': 'staff', 'password1': PASSWORD, 'password2': PASSWORD,
        }
        base.update(extra)
        return base

    def test_register_creates_user_with_hashed_password(self):
        response = self.client.post(reverse('accounts:register'), self.data())
        self.assertRedirects(response, reverse('accounts:login'))
        user = User.objects.get(username='anacruz')
        self.assertNotEqual(user.password, PASSWORD)
        self.assertTrue(user.check_password(PASSWORD))
        self.assertEqual(user.role, 'staff')

    def test_duplicate_email_is_rejected(self):
        make_user('existing')
        response = self.client.post(
            reverse('accounts:register'), self.data(email='EXISTING@example.com')
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username='anacruz').exists())

    def test_password_mismatch_is_rejected(self):
        response = self.client.post(reverse('accounts:register'), self.data(password2='different'))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username='anacruz').exists())

    def test_invalid_email_is_rejected(self):
        response = self.client.post(reverse('accounts:register'), self.data(email='not-an-email'))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username='anacruz').exists())

    def test_admin_role_cannot_be_self_selected(self):
        response = self.client.post(reverse('accounts:register'), self.data(role='admin'))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username='anacruz').exists())


class LoginLogoutTests(TestCase):
    def test_login_redirects_to_role_dashboard(self):
        make_user('reviewer1', role=User.Role.REVIEWER)
        response = self.client.post(
            reverse('accounts:login'), {'username': 'reviewer1', 'password': PASSWORD}
        )
        self.assertRedirects(
            response, reverse('accounts:dashboard'), fetch_redirect_response=False
        )
        self.assertRedirects(
            self.client.get(reverse('accounts:dashboard')),
            reverse('accounts:reviewer_dashboard'),
        )

    def test_invalid_credentials_show_error(self):
        response = self.client.post(
            reverse('accounts:login'), {'username': 'nobody', 'password': 'wrong'}
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Invalid username or password')

    def test_logout_ends_session(self):
        make_user('staff1')
        self.client.login(username='staff1', password=PASSWORD)
        self.client.post(reverse('accounts:logout'))
        response = self.client.get(reverse('accounts:staff_dashboard'))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('accounts:login'), response.url)


class AccessControlTests(TestCase):
    def test_logged_out_user_is_sent_to_login(self):
        for name in ('staff_dashboard', 'admin_dashboard', 'reviewer_dashboard', 'profile'):
            response = self.client.get(reverse(f'accounts:{name}'))
            self.assertEqual(response.status_code, 302)
            self.assertIn(reverse('accounts:login'), response.url)

    def test_user_cannot_open_another_roles_dashboard(self):
        make_user('staff1', role=User.Role.STAFF)
        self.client.login(username='staff1', password=PASSWORD)
        for name in ('admin_dashboard', 'reviewer_dashboard'):
            response = self.client.get(reverse(f'accounts:{name}'))
            self.assertRedirects(
                response, reverse('accounts:staff_dashboard'), fetch_redirect_response=False
            )

    def test_each_role_can_open_its_own_dashboard(self):
        for role in User.Role.values:
            make_user(f'{role}1', role=role)
            self.client.login(username=f'{role}1', password=PASSWORD)
            response = self.client.get(reverse(f'accounts:{role}_dashboard'))
            self.assertEqual(response.status_code, 200)
            self.client.logout()


class ProfileTests(TestCase):
    def test_user_can_update_own_profile(self):
        user = make_user('staff1')
        self.client.login(username='staff1', password=PASSWORD)
        response = self.client.post(reverse('accounts:profile_edit'), {
            'first_name': 'Maria', 'last_name': 'Santos',
            'email': 'maria@example.com', 'contact_number': '09181234567',
        })
        self.assertRedirects(response, reverse('accounts:profile'))
        user.refresh_from_db()
        self.assertEqual(user.first_name, 'Maria')
        self.assertEqual(user.email, 'maria@example.com')

    def test_email_used_by_another_account_is_rejected(self):
        make_user('other')
        make_user('staff1')
        self.client.login(username='staff1', password=PASSWORD)
        response = self.client.post(reverse('accounts:profile_edit'), {
            'first_name': 'A', 'last_name': 'B', 'email': 'other@example.com',
        })
        self.assertEqual(response.status_code, 200)

    def test_profile_pages_show_only_own_data(self):
        make_user('staff1', first_name='Mine')
        make_user('staff2', first_name='Theirs')
        self.client.login(username='staff1', password=PASSWORD)
        response = self.client.get(reverse('accounts:profile'))
        self.assertContains(response, 'staff1@example.com')
        self.assertNotContains(response, 'staff2@example.com')


class UserAdminGuardTests(TestCase):
    """PD2 issue ISS-03: users who own records are deactivated, not deleted."""

    def setUp(self):
        User.objects.create_superuser('boss', 'boss@example.com', PASSWORD)
        self.client.login(username='boss', password=PASSWORD)

    def test_user_with_records_cannot_be_deleted_in_admin(self):
        staff = make_user('staff1')
        Inmate.objects.create(
            inmate_number='SC-001', first_name='Juan', last_name='Dela Cruz',
            date_of_birth=date(1990, 1, 1), sentence_start=date(2024, 1, 1),
            sentence_end=date(2030, 1, 1), created_by=staff,
        )
        url = reverse('admin:accounts_user_delete', args=[staff.pk])
        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.client.post(url, {'post': 'yes'}).status_code, 403)
        self.assertTrue(User.objects.filter(pk=staff.pk).exists())

    def test_user_without_records_can_still_be_deleted(self):
        staff = make_user('staff2')
        url = reverse('admin:accounts_user_delete', args=[staff.pk])
        self.assertEqual(self.client.post(url, {'post': 'yes'}).status_code, 302)
        self.assertFalse(User.objects.filter(pk=staff.pk).exists())

    def test_deactivate_action_keeps_the_user(self):
        staff = make_user('staff3')
        self.client.post(
            reverse('admin:accounts_user_changelist'),
            {'action': 'deactivate_users', '_selected_action': [staff.pk], 'index': 0},
        )
        staff.refresh_from_db()
        self.assertFalse(staff.is_active)


class ProfilePhotoTests(TestCase):
    def test_gif_photo_is_rejected(self):
        make_user('staff1')
        self.client.login(username='staff1', password=PASSWORD)
        buffer = io.BytesIO()
        Image.new('RGB', (2, 2)).save(buffer, 'GIF')
        upload = SimpleUploadedFile('photo.gif', buffer.getvalue(), content_type='image/gif')
        response = self.client.post(reverse('accounts:profile_edit'), {
            'first_name': 'A', 'last_name': 'B', 'email': 'a@example.com',
            'profile_photo': upload,
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'JPEG, PNG, or WebP')

    def _png(self, name='photo.png'):
        buffer = io.BytesIO()
        Image.new('RGB', (4, 4), 'red').save(buffer, 'PNG')
        return SimpleUploadedFile(name, buffer.getvalue(), content_type='image/png')

    def _post_photo(self, **extra):
        data = {'first_name': 'A', 'last_name': 'B', 'email': 'a@example.com'}
        data.update(extra)
        return self.client.post(reverse('accounts:profile_edit'), data)

    def test_png_photo_is_saved_in_the_database_and_served(self):
        user = make_user('staff1')
        self.client.login(username='staff1', password=PASSWORD)
        self.assertEqual(self._post_photo(profile_photo=self._png()).status_code, 302)
        photo = ProfilePhoto.objects.get(user=user)
        self.assertEqual(photo.content_type, 'image/png')
        response = self.client.get(reverse('accounts:profile_photo', args=[user.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'image/png')
        self.assertEqual(response.content[:4], b'\x89PNG')

    def test_photo_can_be_replaced_and_removed(self):
        user = make_user('staff1')
        self.client.login(username='staff1', password=PASSWORD)
        self._post_photo(profile_photo=self._png())
        self._post_photo(profile_photo=self._png('again.png'))
        self.assertEqual(ProfilePhoto.objects.filter(user=user).count(), 1)
        self._post_photo(remove_photo='on')
        self.assertFalse(ProfilePhoto.objects.filter(user=user).exists())

    def test_photo_needs_login_and_missing_photo_is_404(self):
        user = make_user('staff1')
        url = reverse('accounts:profile_photo', args=[user.pk])
        self.assertEqual(self.client.get(url).status_code, 302)
        self.client.login(username='staff1', password=PASSWORD)
        self.assertEqual(self.client.get(url).status_code, 404)
