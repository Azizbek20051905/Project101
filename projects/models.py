from django.db import models
from django.conf import settings


class Tag(models.Model):
    """Tag for categorizing projects (e.g. AI, Web, Python). Scoped per workspace with optional color."""

    workspace = models.ForeignKey(
        'Workspace',
        on_delete=models.CASCADE,
        related_name='tags',
        null=True,
        blank=True,
    )
    name = models.CharField(max_length=50)
    slug = models.SlugField(max_length=50, allow_unicode=False)
    color = models.CharField(max_length=20, default='#6b7280')

    class Meta:
        ordering = ['name']
        unique_together = [['workspace', 'slug']]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            from django.utils.text import slugify
            self.slug = slugify(self.name)[:50] or 'tag'
        super().save(*args, **kwargs)


class Workspace(models.Model):
    """Workspace: personal (one per user) or team. Every project belongs to exactly one workspace."""

    name = models.CharField(max_length=200)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='owned_workspaces',
    )
    is_personal = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.name


class WorkspaceMember(models.Model):
    """User's membership in a workspace with a role."""

    class Role(models.TextChoices):
        OWNER = 'owner', 'Owner'
        ADMIN = 'admin', 'Admin'
        MEMBER = 'member', 'Member'

    workspace = models.ForeignKey(
        Workspace,
        on_delete=models.CASCADE,
        related_name='members',
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='workspace_memberships',
    )
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.MEMBER)
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-joined_at']
        unique_together = [('workspace', 'user')]

    def __str__(self):
        return f'{self.user.username} in {self.workspace.name} ({self.role})'


class WorkspaceInvitation(models.Model):
    """Invitation to join a workspace by email."""

    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        ACCEPTED = 'accepted', 'Accepted'

    workspace = models.ForeignKey(
        Workspace,
        on_delete=models.CASCADE,
        related_name='invitations',
    )
    email = models.EmailField()
    token = models.CharField(max_length=64, unique=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        unique_together = [('workspace', 'email')]

    def __str__(self):
        return f'{self.email} → {self.workspace.name}'


class Activity(models.Model):
    """Workspace and project activity log (e.g. project created, status moved, member joined)."""

    class Action(models.TextChoices):
        PROJECT_CREATED = 'project_created', 'Project created'
        PROJECT_MOVED = 'project_moved', 'Project moved'
        PROJECT_EDITED = 'project_edited', 'Project edited'
        PROJECT_DELETED = 'project_deleted', 'Project deleted'
        MEMBER_JOINED = 'member_joined', 'Member joined workspace'
        COMMENT_ADDED = 'comment_added', 'Comment added'

    workspace = models.ForeignKey(
        Workspace,
        on_delete=models.CASCADE,
        related_name='activities',
        null=True,
        blank=True,
    )
    project = models.ForeignKey(
        'Project',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='activity_logs',
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='activities',
    )
    action = models.CharField(max_length=30, choices=Action.choices)
    message = models.CharField(max_length=500)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name_plural = 'Activities'

    def __str__(self):
        return f'{self.action}: {self.message[:50]}'


class Team(models.Model):
    """Team for collaboration; has owner and members."""

    name = models.CharField(max_length=200)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='owned_teams',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.name


class TeamMembership(models.Model):
    """User's membership in a team with a role."""

    class Role(models.TextChoices):
        OWNER = 'owner', 'Owner'
        ADMIN = 'admin', 'Admin'
        MEMBER = 'member', 'Member'

    team = models.ForeignKey(
        Team,
        on_delete=models.CASCADE,
        related_name='memberships',
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='team_memberships',
    )
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.MEMBER)
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-joined_at']
        unique_together = [('team', 'user')]

    def __str__(self):
        return f'{self.user.username} in {self.team.name} ({self.role})'


class TeamInvitation(models.Model):
    """Invitation to join a team by email."""

    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        ACCEPTED = 'accepted', 'Accepted'

    team = models.ForeignKey(
        Team,
        on_delete=models.CASCADE,
        related_name='invitations',
    )
    email = models.EmailField()
    token = models.CharField(max_length=64, unique=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        unique_together = [('team', 'email')]

    def __str__(self):
        return f'{self.email} → {self.team.name}'


class Project(models.Model):
    """A project in the tracking system. Belongs to exactly one workspace."""

    class Status(models.TextChoices):
        IDEA = 'idea', 'Idea'
        PROGRESS = 'progress', 'In Progress'
        DONE = 'done', 'Done'

    workspace = models.ForeignKey(
        Workspace,
        on_delete=models.CASCADE,
        related_name='projects',
    )
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.IDEA,
    )
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='created_projects',
    )
    tags = models.ManyToManyField(
        'Tag',
        related_name='projects',
        blank=True,
    )
    members = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name='assigned_projects',
        blank=True,
    )

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)


class ProjectComment(models.Model):
    """Comment on a project."""

    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name='comments',
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='project_comments',
    )
    text = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']

    def __str__(self):
        return f'{self.user.username} on {self.project_id}'


class Attachment(models.Model):
    """File attachment on a project (documents, images, design files)."""

    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name='attachments',
    )
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='project_attachments',
    )
    file = models.FileField(upload_to='project_files/')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.get_filename()} on project {self.project_id}'

    def get_filename(self):
        """Return the original file name for display."""
        if self.file:
            return self.file.name.split('/')[-1]
        return ''


class Notification(models.Model):
    """In-app notification for a user, scoped to a workspace."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notifications',
    )
    workspace = models.ForeignKey(
        Workspace,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='notifications',
    )
    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='notifications',
    )
    message = models.CharField(max_length=500)
    link = models.CharField(max_length=255, blank=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.user_id}: {self.message[:50]}'


class ProjectActivity(models.Model):
    """Activity log for project actions."""

    class Action(models.TextChoices):
        CREATED = 'created', 'Project created'
        STATUS_CHANGED = 'status_changed', 'Status changed'
        EDITED = 'edited', 'Project edited'
        DELETED = 'deleted', 'Project deleted'
        COMMENT_ADDED = 'comment_added', 'Added comment'
        MEMBERS_ASSIGNED = 'members_assigned', 'Members assigned'

    project = models.ForeignKey(
        Project,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='activities',
    )
    action = models.CharField(max_length=20, choices=Action.choices)
    message = models.CharField(max_length=255)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name_plural = 'Project activities'


class UserStreak(models.Model):
    """Tracks consecutive weeks with at least one project completed (for 101 challenge motivation)."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='streak',
    )
    current_streak = models.IntegerField(default=0)
    longest_streak = models.IntegerField(default=0)
    last_completed = models.DateField(null=True, blank=True)

    class Meta:
        verbose_name_plural = 'User streaks'

    def __str__(self):
        return f'{self.user.username}: {self.current_streak} weeks (best {self.longest_streak})'


class Profile(models.Model):
    """User profile: avatar, bio, social links (OneToOne per User)."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='profile',
    )
    avatar = models.ImageField(
        upload_to='avatars/',
        blank=True,
        null=True,
    )
    bio = models.TextField(blank=True, max_length=500)
    website = models.URLField(blank=True, max_length=200)
    github = models.URLField(blank=True, max_length=200)
    # Notification preferences
    email_activity = models.BooleanField(default=True, help_text='Email on new activity')
    weekly_reminder = models.BooleanField(default=False, help_text='Weekly progress reminder')
    completion_reminder = models.BooleanField(default=True, help_text='Project completion reminder')

    def __str__(self):
        return f'Profile of {self.user.username}'


class Feedback(models.Model):
    """Contact / feedback form submission — production-ready."""

    class Category(models.TextChoices):
        BUG = 'bug', '🐞 Bug Report'
        IDEA = 'idea', '💡 Feature Idea'
        FEEDBACK = 'feedback', '💬 General Feedback'
        OTHER = 'other', '❓ Other'

    class Status(models.TextChoices):
        NEW = 'new', 'New'
        READ = 'read', 'Read'

    RATING_CHOICES = [(i, str(i)) for i in range(1, 6)]

    name = models.CharField(max_length=200)
    email = models.EmailField()
    message = models.TextField(max_length=5000)
    category = models.CharField(
        max_length=20,
        choices=Category.choices,
        default=Category.FEEDBACK,
    )
    rating = models.IntegerField(
        choices=RATING_CHOICES,
        null=True,
        blank=True,
        help_text='User rating 1–5',
    )
    screenshot = models.ImageField(
        upload_to='feedback_screenshots/',
        null=True,
        blank=True,
        help_text='Optional screenshot (PNG/JPG, max 5MB)',
    )
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.NEW,
        db_index=True,
    )
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Feedback'
        verbose_name_plural = 'Feedback submissions'

    def __str__(self):
        return f'[{self.get_category_display()}] {self.name} ({self.email})'
