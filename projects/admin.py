from django.contrib import admin

from .models import (
    Project, ProjectActivity, ProjectComment, Attachment, Notification, Feedback, Tag, Profile,
    UserStreak,
    Team, TeamMembership, TeamInvitation,
    Workspace, WorkspaceMember, WorkspaceInvitation, Activity,
)


@admin.register(Tag)
class TagAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug', 'workspace', 'color')
    list_filter = ('workspace',)
    search_fields = ('name',)
    prepopulated_fields = {'slug': ('name',)}
    raw_id_fields = ('workspace',)


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ('title', 'workspace', 'created_by', 'status', 'start_date', 'end_date', 'created_at')
    list_filter = ('status', 'workspace', 'tags')
    search_fields = ('title', 'description')
    filter_horizontal = ('tags', 'members')


@admin.register(ProjectActivity)
class ProjectActivityAdmin(admin.ModelAdmin):
    list_display = ('message', 'action', 'project', 'user', 'created_at')
    list_filter = ('action',)
    readonly_fields = ('created_at',)


@admin.register(Team)
class TeamAdmin(admin.ModelAdmin):
    list_display = ('name', 'owner', 'created_at')
    search_fields = ('name',)
    raw_id_fields = ('owner',)


@admin.register(TeamMembership)
class TeamMembershipAdmin(admin.ModelAdmin):
    list_display = ('team', 'user', 'role', 'joined_at')
    list_filter = ('role',)
    raw_id_fields = ('team', 'user')


@admin.register(TeamInvitation)
class TeamInvitationAdmin(admin.ModelAdmin):
    list_display = ('team', 'email', 'status', 'created_at')
    list_filter = ('status',)
    raw_id_fields = ('team',)


@admin.register(Workspace)
class WorkspaceAdmin(admin.ModelAdmin):
    list_display = ('name', 'owner', 'is_personal', 'created_at')
    list_filter = ('is_personal',)
    search_fields = ('name',)
    raw_id_fields = ('owner',)


@admin.register(WorkspaceMember)
class WorkspaceMemberAdmin(admin.ModelAdmin):
    list_display = ('workspace', 'user', 'role', 'joined_at')
    list_filter = ('role',)
    raw_id_fields = ('workspace', 'user')


@admin.register(WorkspaceInvitation)
class WorkspaceInvitationAdmin(admin.ModelAdmin):
    list_display = ('workspace', 'email', 'status', 'created_at')
    list_filter = ('status',)
    raw_id_fields = ('workspace',)


@admin.register(Activity)
class ActivityAdmin(admin.ModelAdmin):
    list_display = ('action', 'workspace', 'project', 'user', 'message', 'created_at')
    list_filter = ('action',)
    raw_id_fields = ('workspace', 'project', 'user')


@admin.register(ProjectComment)
class ProjectCommentAdmin(admin.ModelAdmin):
    list_display = ('project', 'user', 'created_at')
    list_filter = ('created_at',)
    search_fields = ('text',)
    raw_id_fields = ('project', 'user')


@admin.register(Attachment)
class AttachmentAdmin(admin.ModelAdmin):
    list_display = ('get_filename', 'project', 'uploaded_by', 'created_at')
    list_filter = ('created_at',)
    search_fields = ('project__title',)
    raw_id_fields = ('project', 'uploaded_by')

    def get_filename(self, obj):
        return obj.get_filename()
    get_filename.short_description = 'File'


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ('user', 'workspace', 'message', 'is_read', 'created_at')
    list_filter = ('is_read',)
    search_fields = ('message',)
    raw_id_fields = ('user', 'workspace', 'project')


@admin.register(UserStreak)
class UserStreakAdmin(admin.ModelAdmin):
    list_display = ('user', 'current_streak', 'longest_streak', 'last_completed')
    search_fields = ('user__username',)
    raw_id_fields = ('user',)


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'website', 'github')
    search_fields = ('user__username', 'bio')
    raw_id_fields = ('user',)


@admin.register(Feedback)
class FeedbackAdmin(admin.ModelAdmin):
    list_display = ('name', 'email', 'category', 'rating_stars', 'status', 'has_screenshot', 'created_at')
    list_filter = ('status', 'category', 'rating', 'created_at')
    search_fields = ('name', 'email', 'message')
    readonly_fields = ('created_at', 'ip_address', 'screenshot_preview')
    list_editable = ('status',)
    date_hierarchy = 'created_at'
    ordering = ('-created_at',)
    actions = ['mark_as_read', 'mark_as_new']

    fieldsets = (
        ('Sender', {'fields': ('name', 'email', 'ip_address')}),
        ('Feedback', {'fields': ('category', 'rating', 'message')}),
        ('Screenshot', {'fields': ('screenshot', 'screenshot_preview')}),
        ('Status', {'fields': ('status', 'created_at')}),
    )

    def rating_stars(self, obj):
        if obj.rating:
            return '★' * obj.rating + '☆' * (5 - obj.rating)
        return '—'
    rating_stars.short_description = 'Rating'

    def has_screenshot(self, obj):
        return bool(obj.screenshot)
    has_screenshot.boolean = True
    has_screenshot.short_description = '📎'

    def screenshot_preview(self, obj):
        from django.utils.html import format_html
        if obj.screenshot:
            return format_html(
                '<img src="{}" style="max-width:320px;max-height:240px;border-radius:8px;" />',
                obj.screenshot.url,
            )
        return '—'
    screenshot_preview.short_description = 'Preview'

    @admin.action(description='Mark selected as Read')
    def mark_as_read(self, request, queryset):
        updated = queryset.update(status=Feedback.Status.READ)
        self.message_user(request, f'{updated} submission(s) marked as Read.')

    @admin.action(description='Mark selected as New')
    def mark_as_new(self, request, queryset):
        updated = queryset.update(status=Feedback.Status.NEW)
        self.message_user(request, f'{updated} submission(s) marked as New.')


# User is already registered by django.contrib.auth.admin.
# View all registered users in Django admin under "Authentication and Authorization" > "Users".
# Staff can also use the /users/ page in the app.
