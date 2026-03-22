from django import forms
from django.contrib.auth.forms import (
    UserCreationForm,
    AuthenticationForm,
    PasswordChangeForm as AuthPasswordChangeForm,
)
from django.contrib.auth.models import User

from .models import Feedback, Profile, Team, Workspace, ProjectComment


class LoginForm(AuthenticationForm):
    """Login form with placeholders."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].widget.attrs.update({
            'placeholder': 'Username',
            'autocomplete': 'username',
        })
        self.fields['password'].widget.attrs.update({
            'placeholder': 'Password',
            'autocomplete': 'current-password',
        })


class FeedbackForm(forms.ModelForm):
    """Contact / feedback form — production-ready."""

    # Honeypot: bots fill this, humans leave it blank
    website = forms.CharField(required=False, widget=forms.HiddenInput())

    class Meta:
        model = Feedback
        fields = ('name', 'email', 'message', 'category', 'rating', 'screenshot')
        widgets = {
            'name': forms.TextInput(attrs={
                'placeholder': 'Your name',
                'autocomplete': 'name',
                'maxlength': '200',
                'class': 'form-input',
            }),
            'email': forms.EmailInput(attrs={
                'placeholder': 'your@email.com',
                'autocomplete': 'email',
                'class': 'form-input',
            }),
            'message': forms.Textarea(attrs={
                'placeholder': 'Describe your feedback, bug or idea in detail…',
                'rows': 6,
                'maxlength': '5000',
                'class': 'form-input',
                'name': 'message',
            }),
            'category': forms.Select(attrs={'class': 'form-input'}),
            'rating': forms.HiddenInput(),   # controlled by star JS in template
            'screenshot': forms.FileInput(attrs={
                'accept': 'image/png,image/jpeg,image/webp',
                'style': 'display:none',   # hidden — drop zone covers it
            }),
        }

    def clean_website(self):
        """Honeypot check — reject if filled."""
        val = self.cleaned_data.get('website', '')
        if val:
            raise forms.ValidationError('Spam detected.')
        return val

    def clean_rating(self):
        val = self.cleaned_data.get('rating')
        if val is not None and val not in range(1, 6):
            raise forms.ValidationError('Rating must be between 1 and 5.')
        return val

    def clean_screenshot(self):
        file = self.cleaned_data.get('screenshot')
        if file:
            if file.size > 5 * 1024 * 1024:
                raise forms.ValidationError('Screenshot must be smaller than 5 MB.')
            allowed = ('image/png', 'image/jpeg', 'image/webp')
            ct = getattr(file, 'content_type', '')
            if ct and ct not in allowed:
                raise forms.ValidationError('Only PNG, JPG, or WebP images are allowed.')
        return file


class RegisterForm(UserCreationForm):
    """Registration form with username, email, and password."""

    email = forms.EmailField(required=True)

    class Meta:
        model = User
        fields = ('username', 'email', 'password1', 'password2')
        widgets = {
            'username': forms.TextInput(attrs={'placeholder': 'Username', 'autocomplete': 'username'}),
            'email': forms.EmailInput(attrs={'placeholder': 'you@example.com', 'autocomplete': 'email'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['password1'].widget.attrs.update({
            'placeholder': 'Password (min 8 characters)',
            'autocomplete': 'new-password',
        })
        self.fields['password2'].widget.attrs.update({
            'placeholder': 'Confirm password',
            'autocomplete': 'new-password',
        })

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data['email']
        if commit:
            user.save()
        return user


class ProfileEditForm(forms.Form):
    """Edit profile: User (username, email) + Profile (bio, website, github, avatar)."""

    username = forms.CharField(
        max_length=150,
        required=True,
        widget=forms.TextInput(attrs={
            'placeholder': 'Username',
            'autocomplete': 'username',
            'class': 'form-input',
        }),
    )
    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={
            'placeholder': 'you@example.com',
            'autocomplete': 'email',
            'class': 'form-input',
        }),
    )
    bio = forms.CharField(
        required=False,
        max_length=500,
        widget=forms.Textarea(attrs={
            'placeholder': 'Short bio...',
            'rows': 3,
            'class': 'form-input',
        }),
    )
    website = forms.URLField(
        required=False,
        widget=forms.URLInput(attrs={
            'placeholder': 'https://your-website.com',
            'class': 'form-input',
        }),
    )
    github = forms.URLField(
        required=False,
        widget=forms.URLInput(attrs={
            'placeholder': 'https://github.com/username',
            'class': 'form-input',
        }),
    )
    avatar = forms.ImageField(
        required=False,
        widget=forms.ClearableFileInput(attrs={
            'accept': 'image/*',
            'class': 'form-input',
        }),
    )

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        if user:
            self.fields['username'].initial = user.username
            self.fields['email'].initial = user.email
            profile = getattr(user, 'profile', None)
            if profile:
                self.fields['bio'].initial = profile.bio
                self.fields['website'].initial = profile.website
                self.fields['github'].initial = profile.github

    def clean_username(self):
        username = self.cleaned_data.get('username', '').strip()
        if not username:
            raise forms.ValidationError('Username is required.')
        if self.user and User.objects.filter(username=username).exclude(pk=self.user.pk).exists():
            raise forms.ValidationError('This username is already taken.')
        return username

    def save(self):
        user = self.user
        if not user:
            return
        user.username = self.cleaned_data['username']
        user.email = self.cleaned_data['email']
        user.save(update_fields=['username', 'email'])
        profile, _ = Profile.objects.get_or_create(user=user)
        profile.bio = self.cleaned_data.get('bio', '') or ''
        profile.website = self.cleaned_data.get('website', '') or ''
        profile.github = self.cleaned_data.get('github', '') or ''
        if self.cleaned_data.get('avatar'):
            profile.avatar = self.cleaned_data['avatar']
        profile.save()
        return profile


class EmailUpdateForm(forms.Form):
    """Update email (Account section)."""

    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={
            'placeholder': 'you@example.com',
            'class': 'form-input',
        }),
    )

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        if user:
            self.fields['email'].initial = user.email

    def clean_email(self):
        email = self.cleaned_data.get('email', '').strip()
        if self.user and User.objects.filter(email=email).exclude(pk=self.user.pk).exists():
            raise forms.ValidationError('This email is already in use.')
        return email

    def save(self):
        if self.user:
            self.user.email = self.cleaned_data['email']
            self.user.save(update_fields=['email'])
        return self.user


class PasswordChangeForm(AuthPasswordChangeForm):
    """Change password (Security section) with styled widgets."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ('old_password', 'new_password1', 'new_password2'):
            if name in self.fields:
                self.fields[name].widget.attrs['class'] = 'form-input'


class NotificationPreferencesForm(forms.Form):
    """Notification toggles (Notifications section)."""

    email_activity = forms.BooleanField(
        required=False,
        label='Email notifications for new activity',
    )
    weekly_reminder = forms.BooleanField(
        required=False,
        label='Weekly progress reminder',
    )
    completion_reminder = forms.BooleanField(
        required=False,
        label='Project completion reminder',
    )

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if user:
            profile = getattr(user, 'profile', None)
            if profile:
                self.fields['email_activity'].initial = profile.email_activity
                self.fields['weekly_reminder'].initial = profile.weekly_reminder
                self.fields['completion_reminder'].initial = profile.completion_reminder

    def save(self, user):
        profile, _ = Profile.objects.get_or_create(user=user)
        profile.email_activity = self.cleaned_data.get('email_activity', False)
        profile.weekly_reminder = self.cleaned_data.get('weekly_reminder', False)
        profile.completion_reminder = self.cleaned_data.get('completion_reminder', False)
        profile.save(update_fields=['email_activity', 'weekly_reminder', 'completion_reminder'])
        return profile


class DeleteAccountForm(forms.Form):
    """Confirm account deletion with password (Danger Zone)."""

    password = forms.CharField(
        widget=forms.PasswordInput(attrs={
            'placeholder': 'Your password',
            'class': 'form-input',
            'autocomplete': 'current-password',
        }),
        label='Confirm your password',
    )

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_password(self):
        from django.contrib.auth import authenticate
        password = self.cleaned_data.get('password')
        if self.user and not authenticate(username=self.user.username, password=password):
            raise forms.ValidationError('Incorrect password.')
        return password


class TeamCreateForm(forms.ModelForm):
    """Create a new team."""

    class Meta:
        model = Team
        fields = ('name',)
        widgets = {
            'name': forms.TextInput(attrs={
                'placeholder': 'Team name',
                'class': 'form-input',
                'maxlength': 200,
            }),
        }


class TeamInviteForm(forms.Form):
    """Invite a user to the team by email."""

    email = forms.EmailField(
        widget=forms.EmailInput(attrs={
            'placeholder': 'email@example.com',
            'class': 'form-input',
        }),
    )


class WorkspaceCreateForm(forms.ModelForm):
    """Create a new (team) workspace."""

    class Meta:
        model = Workspace
        fields = ('name',)
        widgets = {
            'name': forms.TextInput(attrs={
                'placeholder': 'Workspace name',
                'class': 'form-input',
                'maxlength': 200,
            }),
        }


class WorkspaceInviteForm(forms.Form):
    """Invite a user to the workspace by email."""

    email = forms.EmailField(
        widget=forms.EmailInput(attrs={
            'placeholder': 'email@example.com',
            'class': 'form-input',
        }),
    )


class ProjectCommentForm(forms.ModelForm):
    """Form to add a comment on a project."""

    class Meta:
        model = ProjectComment
        fields = ('text',)
        widgets = {
            'text': forms.Textarea(attrs={
                'placeholder': 'Write a comment...',
                'class': 'form-input',
                'rows': 3,
            }),
        }
