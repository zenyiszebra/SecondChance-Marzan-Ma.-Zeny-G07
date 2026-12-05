from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.core.files.uploadedfile import UploadedFile

from .models import ProfilePhoto, User

MAX_PHOTO_MB = 2
ALLOWED_PHOTO_FORMATS = ('JPEG', 'PNG', 'WEBP')
PHOTO_CONTENT_TYPES = {'JPEG': 'image/jpeg', 'PNG': 'image/png', 'WEBP': 'image/webp'}


class BootstrapFormMixin:
    """Adds Bootstrap classes to every widget."""

    def apply_bootstrap(self):
        for field in self.fields.values():
            css = 'form-select' if isinstance(field.widget, forms.Select) else 'form-control'
            existing = field.widget.attrs.get('class', '')
            field.widget.attrs['class'] = f'{existing} {css}'.strip()


class RegisterForm(BootstrapFormMixin, UserCreationForm):
    # Admin is not offered here: admins are created with `createsuperuser`.
    role = forms.ChoiceField(
        label='Register as',
        choices=[c for c in User.Role.choices if c[0] != User.Role.ADMIN],
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ('first_name', 'last_name', 'username', 'email', 'contact_number', 'role')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ('first_name', 'last_name', 'email'):
            self.fields[name].required = True
        self.apply_bootstrap()

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('An account with this email already exists.')
        return email


class LoginForm(BootstrapFormMixin, AuthenticationForm):
    error_messages = {
        **AuthenticationForm.error_messages,
        'invalid_login': 'Invalid username or password. Please try again.',
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.apply_bootstrap()


class ProfileForm(BootstrapFormMixin, forms.ModelForm):
    # Not a model field: the picture is saved in its own table (see ProfilePhoto).
    profile_photo = forms.ImageField(
        required=False, label='Profile photo', help_text='JPEG, PNG, or WebP, up to 2 MB.'
    )
    remove_photo = forms.BooleanField(required=False, label='Remove my current photo')

    class Meta:
        model = User
        fields = ('first_name', 'last_name', 'email', 'contact_number')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ('first_name', 'last_name', 'email'):
            self.fields[name].required = True
        self.apply_bootstrap()
        self.fields['remove_photo'].widget.attrs['class'] = 'form-check-input'

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        taken = User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk)
        if taken.exists():
            raise forms.ValidationError('Another account already uses this email.')
        return email

    def clean_profile_photo(self):
        photo = self.cleaned_data.get('profile_photo')
        if isinstance(photo, UploadedFile):
            if photo.size > MAX_PHOTO_MB * 1024 * 1024:
                raise forms.ValidationError(f'Photo must be {MAX_PHOTO_MB} MB or smaller.')
            # forms.ImageField has already opened the file with Pillow and checked it is a real image.
            image_format = getattr(getattr(photo, 'image', None), 'format', None)
            if image_format not in ALLOWED_PHOTO_FORMATS:
                raise forms.ValidationError('Photo must be a JPEG, PNG, or WebP image.')
        return photo

    def save(self, commit=True):
        user = super().save(commit=commit)
        if commit:
            photo = self.cleaned_data.get('profile_photo')
            if isinstance(photo, UploadedFile):
                photo.seek(0)
                ProfilePhoto.objects.update_or_create(
                    user=user,
                    defaults={
                        'data': photo.read(),
                        'content_type': PHOTO_CONTENT_TYPES[photo.image.format],
                    },
                )
            elif self.cleaned_data.get('remove_photo'):
                ProfilePhoto.objects.filter(user=user).delete()
        return user
