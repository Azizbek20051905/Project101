import json
from datetime import date
from django.shortcuts import render, get_object_or_404, redirect
from django.urls import reverse, reverse_lazy
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.contrib.auth.models import User
from django.views.generic import (
    ListView,
    DetailView,
    CreateView,
    UpdateView,
    DeleteView,
)
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods

from .models import (
    Project,
    ProjectActivity,
    ProjectComment,
    Attachment,
    Tag,
    Notification,
    Feedback,
    Profile,
    UserStreak,
    Workspace,
    WorkspaceMember,
    WorkspaceInvitation,
    Activity,
)
from .forms import (
    FeedbackForm,
    ProfileEditForm,
    EmailUpdateForm,
    PasswordChangeForm,
    NotificationPreferencesForm,
    DeleteAccountForm,
    WorkspaceCreateForm,
    WorkspaceInviteForm,
    ProjectCommentForm,
)
from .utils import get_challenge_week, get_weekly_streak, get_contribution_data, get_activity_heatmap_data, get_user_growth_stats, update_user_streak_on_completion


WORKSPACE_SESSION_KEY = 'project101_workspace'


def _get_or_create_personal_workspace(user):
    """Get or create the personal workspace for a user."""
    if not user or not user.is_authenticated:
        return None
    ws, _ = Workspace.objects.get_or_create(
        owner=user,
        is_personal=True,
        defaults={'name': 'Personal'},
    )
    if not WorkspaceMember.objects.filter(workspace=ws, user=user).exists():
        WorkspaceMember.objects.create(workspace=ws, user=user, role=WorkspaceMember.Role.OWNER)
    return ws


def _get_workspaces_for_user(user):
    """Workspaces the user is a member of (personal first, then others by name)."""
    if not user or not user.is_authenticated:
        return Workspace.objects.none()
    return Workspace.objects.filter(members__user=user).distinct().order_by('-is_personal', 'name')


def _get_workspace_role(workspace, user):
    """Return WorkspaceMember role string or None."""
    if not user or not user.is_authenticated:
        return None
    m = WorkspaceMember.objects.filter(workspace=workspace, user=user).first()
    return m.role if m else None


def _get_current_workspace(request):
    """
    Return (workspace_id, workspace_obj). URL param ?workspace=<id> takes precedence; then session.
    On /projects with no ?workspace=, use personal workspace.
    """
    if not request.user.is_authenticated:
        return (None, None)
    personal = _get_or_create_personal_workspace(request.user)
    if not personal:
        return (None, None)
    path = (request.path or '').rstrip('/')
    on_project_list = (path == '/projects')
    ws_param = request.GET.get('workspace')
    if ws_param:
        try:
            wid = int(ws_param)
            if WorkspaceMember.objects.filter(workspace_id=wid, user=request.user).exists():
                workspace = Workspace.objects.filter(pk=wid).first()
                if workspace:
                    request.session[WORKSPACE_SESSION_KEY] = {'workspace_id': wid}
                    return (wid, workspace)
        except (TypeError, ValueError):
            pass
    if on_project_list and not ws_param:
        request.session[WORKSPACE_SESSION_KEY] = {'workspace_id': personal.pk}
        return (personal.pk, personal)
    sess = request.session.get(WORKSPACE_SESSION_KEY)
    if isinstance(sess, dict) and sess.get('workspace_id'):
        wid = sess['workspace_id']
        if WorkspaceMember.objects.filter(workspace_id=wid, user=request.user).exists():
            workspace = Workspace.objects.filter(pk=wid).first()
            if workspace:
                return (wid, workspace)
    request.session[WORKSPACE_SESSION_KEY] = {'workspace_id': personal.pk}
    return (personal.pk, personal)


def _set_current_workspace(request, workspace_id):
    """Set current workspace id in session."""
    if workspace_id:
        request.session[WORKSPACE_SESSION_KEY] = {'workspace_id': workspace_id}
    else:
        personal = _get_or_create_personal_workspace(request.user)
        if personal:
            request.session[WORKSPACE_SESSION_KEY] = {'workspace_id': personal.pk}


def _can_edit_workspace_project(workspace, user):
    """Owner and Admin can edit/delete; Member can only update status."""
    role = _get_workspace_role(workspace, user)
    return role in (WorkspaceMember.Role.OWNER, WorkspaceMember.Role.ADMIN)


def _can_invite_to_workspace(workspace, user):
    return _get_workspace_role(workspace, user) in (WorkspaceMember.Role.OWNER, WorkspaceMember.Role.ADMIN)


def _can_manage_workspace_members(workspace, user):
    return _can_invite_to_workspace(workspace, user)


def _get_project_queryset(request):
    """Projects for the current workspace only."""
    if not request.user.is_authenticated:
        return Project.objects.none()
    workspace_id, _ = _get_current_workspace(request)
    if not workspace_id:
        return Project.objects.none()
    return Project.objects.filter(workspace_id=workspace_id).order_by('-created_at')


def _can_access_project(request, project):
    """True if request.user may view this project."""
    if not request.user.is_authenticated:
        return False
    if request.user.is_superuser:
        return True
    return WorkspaceMember.objects.filter(workspace=project.workspace, user=request.user).exists()


def _can_edit_project(request, project):
    """True if request.user may edit/delete project (full control)."""
    if not request.user.is_authenticated:
        return False
    if request.user.is_superuser:
        return True
    return _can_edit_workspace_project(project.workspace, request.user)


def _log_activity(request, action, project=None, message=None, extra=None):
    """Create a ProjectActivity log entry."""
    if message is None and project:
        message = f'Project "{project.title}"' if project else 'Project'
    ProjectActivity.objects.create(
        project=project,
        action=action,
        message=message or action,
        user=request.user if request.user.is_authenticated else None,
    )


def _log_workspace_activity(workspace, user, action, message, project=None):
    """
    Create a workspace-scoped Activity record for the timeline feed.
    action: Activity.Action (project_created, project_moved, comment_added, member_joined, etc.)
    """
    if not workspace:
        return
    Activity.objects.create(
        workspace=workspace,
        user=user,
        project=project,
        action=action,
        message=message[:500] if message else '',
    )


def _broadcast_project_refresh(project):
    """Notify WebSocket clients viewing this project's workspace to refetch the project list."""
    if not project or not getattr(project, 'workspace_id', None):
        return
    from channels.layers import get_channel_layer
    from asgiref.sync import async_to_sync
    group = f'projects_workspace_{project.workspace_id}'
    try:
        channel_layer = get_channel_layer()
        if channel_layer:
            async_to_sync(channel_layer.group_send)(group, {'type': 'project_refresh'})
    except Exception:
        pass


def _broadcast_project_update(project, action='updated', project_dict=None):
    """
    Send real-time project_update to workspace group so clients can update the Kanban in place.
    action: 'created' | 'updated' | 'deleted'
    project_dict: for 'created' pass _project_to_dict(project); for 'deleted' project may be None (pass project_id).
    """
    workspace_id = getattr(project, 'workspace_id', None) if project else None
    if not workspace_id and project:
        return
    if not workspace_id and action != 'deleted':
        return
    from channels.layers import get_channel_layer
    from asgiref.sync import async_to_sync
    group = f'projects_workspace_{workspace_id}'
    data = {
        'action': action,
        'project_id': project.pk if project else (project_dict or {}).get('id'),
    }
    if action == 'created' and project_dict:
        data['project'] = project_dict
        data['status'] = project_dict.get('status')
        data['status_display'] = project_dict.get('status_display')
    elif action == 'updated' and project:
        data['status'] = project.status
        data['status_display'] = project.get_status_display()
        if project_dict:
            data['project'] = project_dict
    elif action == 'deleted':
        data['project_id'] = project.pk if project else (project_dict or {}).get('project_id')
    try:
        channel_layer = get_channel_layer()
        if channel_layer:
            async_to_sync(channel_layer.group_send)(group, {'type': 'project_update', 'data': data})
    except Exception:
        pass


def _create_notification(user, message, project=None, link='', workspace=None):
    """Create an in-app notification for a user, scoped to a workspace."""
    if not user or user.pk is None:
        return
    ws = workspace
    if ws is None and project and getattr(project, 'workspace_id', None):
        ws = project.workspace
    Notification.objects.create(user=user, workspace=ws, project=project, message=message, link=link or '')


def _apply_project_members(project, user_ids, request_user):
    """Set project.members from list of user IDs. Only workspace members are allowed."""
    if user_ids is None:
        return
    from django.contrib.auth import get_user_model
    User = get_user_model()
    allowed = set(WorkspaceMember.objects.filter(workspace=project.workspace).values_list('user_id', flat=True))
    ids = [int(x) for x in user_ids if str(x).isdigit() and int(x) in allowed]
    project.members.set(User.objects.filter(pk__in=ids))


def _apply_project_tags(project, tag_input, default_color='#6b7280'):
    """
    Set project.tags from list of tag names or dicts {name, color?} or tag ids.
    Creates tags in project's workspace if needed.
    """
    if not tag_input or not isinstance(tag_input, list):
        return
    from django.utils.text import slugify
    workspace = getattr(project, 'workspace', None)
    tag_objs = []
    for item in tag_input:
        if isinstance(item, dict):
            name = (item.get('name') or '').strip()
            color = (item.get('color') or default_color).strip() or default_color
            tag_id = item.get('id')
        else:
            name = (str(item) or '').strip()
            color = default_color
            tag_id = None
        if not name and not tag_id:
            continue
        if tag_id and isinstance(tag_id, int):
            t = Tag.objects.filter(pk=tag_id).first()
            if t and (not workspace or t.workspace_id == workspace.id):
                tag_objs.append(t)
            continue
        if not name:
            continue
        slug = slugify(name)[:50] or 'tag'
        if workspace:
            tag, _ = Tag.objects.get_or_create(
                workspace=workspace, slug=slug,
                defaults={'name': name, 'color': color}
            )
        else:
            tag = Tag.objects.filter(workspace__isnull=True, slug=slug).first()
            if not tag:
                tag = Tag.objects.create(workspace=None, name=name, slug=slug, color=color)
        tag_objs.append(tag)
    if tag_objs:
        project.tags.set(tag_objs)


def _user_to_dict(u):
    """Serialize a user for JSON (id, username, avatar_url)."""
    if not u:
        return None
    url = None
    try:
        if hasattr(u, 'profile') and u.profile and u.profile.avatar:
            url = u.profile.avatar.url
    except Exception:
        pass
    return {'id': u.pk, 'username': u.username, 'avatar_url': url}


def _project_to_dict(project):
    """Serialize a Project to a JSON-suitable dict. Includes workspace_display and tags with color."""
    tags = []
    if hasattr(project, 'tags'):
        for t in project.tags.all():
            tags.append({'id': t.pk, 'name': t.name, 'slug': t.slug, 'color': t.color or '#6b7280'})
    members = []
    if hasattr(project, 'members'):
        for u in project.members.select_related('profile').all():
            members.append(_user_to_dict(u))
    workspace_display = (project.workspace.name if project.workspace else 'Personal')
    workspace_id = (project.workspace_id if project.workspace_id else None)
    return {
        'id': project.pk,
        'title': project.title,
        'description': project.description or '',
        'status': project.status,
        'status_display': project.get_status_display(),
        'start_date': project.start_date.isoformat() if project.start_date else None,
        'end_date': project.end_date.isoformat() if project.end_date else None,
        'created_at': project.created_at.isoformat() if project.created_at else None,
        'tags': tags,
        'members': members,
        'workspace_display': workspace_display,
        'workspace_id': workspace_id,
    }


def landing(request):
    """Public SaaS-style landing page (root /). Includes contact form context."""
    form = FeedbackForm()
    show_thanks = request.GET.get('sent') == '1'
    return render(request, 'landing.html', {'contact_form': form, 'show_thanks': show_thanks, 'scroll_to_contact': False})


def demo(request):
    """Demo dashboard: read-only kanban with example projects (no login required)."""
    return render(request, 'demo.html')





def contact_submit(request):
    """Accept POST from contact form; save Feedback, trigger notifications."""
    if request.method != 'POST':
        return redirect('contact')

    # ── Rate limiting: max 3 submissions per IP per 5 minutes ──
    from django.core.cache import cache
    ip = (
        request.META.get('HTTP_X_FORWARDED_FOR', '').split(',')[0].strip()
        or request.META.get('REMOTE_ADDR', '')
    )
    rate_key = f'feedback_rate_{ip}'
    count = cache.get(rate_key, 0)
    if count >= 3:
        from django.contrib import messages as django_messages
        django_messages.error(request, 'Too many submissions. Please wait a few minutes.')
        form = FeedbackForm(request.POST, request.FILES)
        return render(request, 'contact.html', {'form': form})

    form = FeedbackForm(request.POST, request.FILES)
    if form.is_valid():
        feedback = form.save(commit=False)
        # Store IP for reference / spam tracking
        feedback.ip_address = ip or None
        feedback.save()

        # Increment rate-limit counter (expires in 5 minutes)
        cache.set(rate_key, count + 1, 5 * 60)

        # Fire-and-forget notifications (silently skip if not configured)
        try:
            from .feedback_utils import send_feedback_email, send_feedback_telegram
            send_feedback_email(feedback)
            send_feedback_telegram(feedback)
        except Exception:
            pass  # Never break form submit due to notification failure

        from django.contrib import messages as django_messages
        django_messages.success(request, 'Thanks! Your feedback has been received. 🎉')
        return redirect('/?sent=1#contact')

    # Invalid form — re-render landing with errors
    return render(request, 'landing.html', {'contact_form': form, 'scroll_to_contact': True})



def public_profile(request, username):
    """Public profile at /u/<username>: completed count, progress, recent activity."""
    from django.contrib.auth import get_user_model
    User = get_user_model()
    profile_user = get_object_or_404(User, username=username)
    profile_obj = Profile.objects.filter(user=profile_user).first()
    personal_ws = Workspace.objects.filter(owner=profile_user, is_personal=True).first()
    qs = Project.objects.filter(workspace=personal_ws) if personal_ws else Project.objects.none()
    completed = qs.filter(status=Project.Status.DONE).count()
    activities = ProjectActivity.objects.filter(
        user=profile_user
    ).select_related('project').order_by('-created_at')[:20]
    context = {
        'profile_user': profile_user,
        'profile': profile_obj,
        'completed_count': completed,
        'challenge_total': 101,
        'total_projects': qs.count(),
        'recent_activities': activities,
    }
    return render(request, 'profile/public_profile.html', context)


@login_required(login_url='/accounts/login/')
def account_settings(request):
    """Account settings page: edit profile (own profile only). Two-column layout."""
    user = request.user
    profile_obj = getattr(user, 'profile', None)
    if not profile_obj:
        Profile.objects.get_or_create(user=user)
        profile_obj = user.profile

    qs = _get_project_queryset(request)
    total_projects = qs.count()
    projects_created = total_projects
    projects_completed = qs.filter(status=Project.Status.DONE).count()
    projects_in_progress = qs.filter(status=Project.Status.PROGRESS).count()
    recent_activities = ProjectActivity.objects.filter(
        user=user
    ).select_related('project').order_by('-created_at')[:10]

    if request.method == 'POST':
        form = ProfileEditForm(
            request.POST,
            request.FILES,
            user=user,
        )
        if form.is_valid():
            form.save()
            return redirect(reverse('account_settings') + '?updated=1')
    else:
        form = ProfileEditForm(user=user)

    context = {
        'form': form,
        'profile': profile_obj,
        'total_projects': total_projects,
        'projects_created': projects_created,
        'projects_completed': projects_completed,
        'projects_in_progress': projects_in_progress,
        'challenge_total': 101,
        'recent_activities': recent_activities,
        'show_success': request.GET.get('updated') == '1',
    }
    return render(request, 'account/settings.html', context)


@login_required(login_url='/accounts/login/')
def settings_page(request):
    """Unified settings page at /settings/ with sections: Profile, Account, Security, Notifications, Danger Zone."""
    user = request.user
    profile_obj = getattr(user, 'profile', None)
    if not profile_obj:
        Profile.objects.get_or_create(user=user)
        profile_obj = user.profile

    section = request.GET.get('section', 'profile').lower()
    if section not in ('profile', 'account', 'security', 'notifications', 'danger'):
        section = 'profile'

    success_message = None
    error_message = None

    profile_form = ProfileEditForm(user=user)
    email_form = EmailUpdateForm(user=user)
    pwd_form = PasswordChangeForm(user=user)
    notif_form = NotificationPreferencesForm(user=user)
    delete_form = DeleteAccountForm(user=user)

    if request.method == 'POST':
        form_section = (request.POST.get('form_section') or '').lower()
        if form_section == 'profile':
            profile_form = ProfileEditForm(request.POST, request.FILES, user=user)
            if profile_form.is_valid():
                profile_form.save()
                success_message = 'Profile updated successfully.'
            else:
                section = 'profile'
        elif form_section == 'account':
            email_form = EmailUpdateForm(request.POST, user=user)
            if email_form.is_valid():
                email_form.save()
                success_message = 'Email updated successfully.'
            else:
                section = 'account'
        elif form_section == 'security':
            pwd_form = PasswordChangeForm(user=user, data=request.POST)
            if pwd_form.is_valid():
                from django.contrib.auth import update_session_auth_hash
                pwd_form.save()
                update_session_auth_hash(request, pwd_form.user)
                success_message = 'Password changed successfully.'
            else:
                section = 'security'
        elif form_section == 'notifications':
            notif_form = NotificationPreferencesForm(request.POST, user=user)
            if notif_form.is_valid():
                notif_form.save(user)
                success_message = 'Notification preferences saved.'
            else:
                section = 'notifications'
        elif form_section == 'delete':
            delete_form = DeleteAccountForm(request.POST, user=user)
            if delete_form.is_valid():
                user.delete()
                from django.contrib.auth import logout
                logout(request)
                return redirect(reverse('landing') + '?deleted=1')
            else:
                section = 'danger'
                errs = delete_form.errors.get('__all__') or delete_form.errors.get('password')
                error_message = errs[0] if errs else 'Incorrect password.'

    connected_providers = []
    try:
        from allauth.socialaccount.models import SocialAccount
        for sa in user.socialaccount_set.all():
            connected_providers.append(sa.provider)
    except Exception:
        pass

    context = {
        'section': section,
        'profile': profile_obj,
        'profile_form': profile_form,
        'email_form': email_form,
        'password_form': pwd_form,
        'notification_form': notif_form,
        'delete_form': delete_form,
        'success_message': success_message,
        'error_message': error_message,
        'connected_providers': connected_providers,
    }
    return render(request, 'settings/settings.html', context)


# --- Workspace (team) collaboration ---

@login_required(login_url='/accounts/login/')
def team_list(request):
    """List workspaces the user belongs to (Personal + team workspaces)."""
    from django.db.models import Count
    workspaces = _get_workspaces_for_user(request.user).annotate(
        member_count=Count('members', distinct=True),
        project_count=Count('projects', distinct=True),
    )
    context = {'workspaces': workspaces}
    return render(request, 'teams/team_list.html', context)


@login_required(login_url='/accounts/login/')
def team_create(request):
    """Create a new (team) workspace; creator becomes owner."""
    if request.method == 'POST':
        form = WorkspaceCreateForm(request.POST)
        if form.is_valid():
            workspace = form.save(commit=False)
            workspace.owner = request.user
            workspace.is_personal = False
            workspace.save()
            WorkspaceMember.objects.create(workspace=workspace, user=request.user, role=WorkspaceMember.Role.OWNER)
            _set_current_workspace(request, workspace.pk)
            return redirect(reverse('team_detail', args=[workspace.pk]))
    else:
        form = WorkspaceCreateForm()
    return render(request, 'teams/team_form.html', {'form': form})


@login_required(login_url='/accounts/login/')
def team_detail(request, pk):
    """Workspace dashboard: members, projects, invites. pk is workspace id."""
    workspace = get_object_or_404(Workspace, pk=pk)
    membership = WorkspaceMember.objects.filter(workspace=workspace, user=request.user).first()
    if not membership:
        return redirect(reverse('team_list'))
    _set_current_workspace(request, workspace.pk)
    members = workspace.members.select_related('user').order_by('-joined_at')
    projects = Project.objects.filter(workspace=workspace).order_by('-created_at').prefetch_related('tags')
    pending_invites = workspace.invitations.filter(status=WorkspaceInvitation.Status.PENDING)
    can_invite = _can_invite_to_workspace(workspace, request.user)
    can_manage = _can_manage_workspace_members(workspace, request.user)
    context = {
        'workspace': workspace,
        'team': workspace,
        'membership': membership,
        'members': members,
        'projects': projects,
        'pending_invites': pending_invites,
        'invite_form': WorkspaceInviteForm() if can_invite else None,
        'can_invite': can_invite,
        'can_manage': can_manage,
    }
    return render(request, 'teams/team_detail.html', context)


@login_required(login_url='/accounts/login/')
def team_invite(request, pk):
    """Send workspace invite by email (owner/admin)."""
    workspace = get_object_or_404(Workspace, pk=pk)
    if not _can_invite_to_workspace(workspace, request.user):
        return redirect(reverse('team_detail', args=[workspace.pk]))
    if request.method != 'POST':
        return redirect(reverse('team_detail', args=[workspace.pk]))
    form = WorkspaceInviteForm(request.POST)
    if form.is_valid():
        email = form.cleaned_data['email'].strip().lower()
        if WorkspaceMember.objects.filter(workspace=workspace, user__email__iexact=email).exists():
            from django.contrib import messages
            messages.error(request, 'User is already a member.')
        else:
            import secrets
            token = secrets.token_urlsafe(32)
            inv = WorkspaceInvitation.objects.filter(workspace=workspace, email__iexact=email).first()
            if inv:
                inv.token = token
                inv.status = WorkspaceInvitation.Status.PENDING
                inv.save()
            else:
                inv = WorkspaceInvitation.objects.create(workspace=workspace, email=email, token=token, status=WorkspaceInvitation.Status.PENDING)
            from django.contrib import messages
            messages.success(request, f'Invitation sent to {email}. Share link: /invite/{inv.token}/')
    return redirect(reverse('team_detail', args=[workspace.pk]))


def invite_accept(request, token):
    """Accept workspace invite by token (logged-in user or redirect to login)."""
    inv = get_object_or_404(WorkspaceInvitation, token=token, status=WorkspaceInvitation.Status.PENDING)
    if not request.user.is_authenticated:
        return redirect(reverse('account_login') + '?next=' + request.get_full_path())
    if WorkspaceMember.objects.filter(workspace=inv.workspace, user=request.user).exists():
        inv.status = WorkspaceInvitation.Status.ACCEPTED
        inv.save()
        return redirect(reverse('team_detail', args=[inv.workspace_id]))
    if request.user.email.lower() != inv.email.lower():
        from django.contrib import messages
        messages.warning(request, f'Invitation was sent to {inv.email}. You are logged in as {request.user.email}.')
    WorkspaceMember.objects.create(workspace=inv.workspace, user=request.user, role=WorkspaceMember.Role.MEMBER)
    inv.status = WorkspaceInvitation.Status.ACCEPTED
    inv.save()
    _log_workspace_activity(inv.workspace, request.user, Activity.Action.MEMBER_JOINED, f"{request.user.username} joined the workspace", project=None)
    _set_current_workspace(request, inv.workspace_id)
    return redirect(reverse('team_detail', args=[inv.workspace_id]))


@login_required(login_url='/accounts/login/')
def team_remove_member(request, pk, user_id):
    """Remove a member from workspace (owner/admin). Cannot remove owner."""
    workspace = get_object_or_404(Workspace, pk=pk)
    if not _can_manage_workspace_members(workspace, request.user):
        return redirect(reverse('team_detail', args=[workspace.pk]))
    membership = get_object_or_404(WorkspaceMember, workspace=workspace, user_id=user_id)
    if membership.role == WorkspaceMember.Role.OWNER:
        from django.contrib import messages
        messages.error(request, 'Cannot remove the workspace owner.')
        return redirect(reverse('team_detail', args=[workspace.pk]))
    membership.delete()
    return redirect(reverse('team_detail', args=[workspace.pk]))


@login_required(login_url='/accounts/login/')
def team_change_role(request, pk, user_id):
    """Change workspace member role (owner/admin)."""
    workspace = get_object_or_404(Workspace, pk=pk)
    if not _can_manage_workspace_members(workspace, request.user):
        return redirect(reverse('team_detail', args=[workspace.pk]))
    membership = get_object_or_404(WorkspaceMember, workspace=workspace, user_id=user_id)
    new_role = request.POST.get('role')
    if new_role in dict(WorkspaceMember.Role.choices) and new_role != WorkspaceMember.Role.OWNER:
        membership.role = new_role
        membership.save(update_fields=['role'])
    return redirect(reverse('team_detail', args=[workspace.pk]))


@login_required(login_url='/accounts/login/')
def set_workspace(request):
    """Set current workspace and redirect to project list with URL param ?workspace=<id> (or no param for personal)."""
    ws_id = request.GET.get('workspace') or request.POST.get('workspace')
    if ws_id == 'personal' or not ws_id:
        personal = _get_or_create_personal_workspace(request.user)
        if personal:
            _set_current_workspace(request, personal.pk)
        return redirect(reverse('project_list'))
    try:
        wid = int(ws_id)
        if WorkspaceMember.objects.filter(workspace_id=wid, user=request.user).exists():
            _set_current_workspace(request, wid)
            return redirect(reverse('project_list') + '?workspace=' + str(wid))
    except (TypeError, ValueError):
        pass
    return redirect(reverse('project_list'))


def contact(request):
    """Standalone contact page (optional). On success redirects with ?sent=1."""
    if request.method == 'POST':
        form = FeedbackForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect(reverse('contact') + '?sent=1')
    else:
        form = FeedbackForm()
    show_thanks = request.GET.get('sent') == '1'
    return render(request, 'contact.html', {'form': form, 'show_thanks': show_thanks})


@login_required(login_url='/accounts/login/')
def dashboard(request):
    """Dashboard: user's stats, streak, contribution graph; superusers get platform analytics."""
    qs = _get_project_queryset(request)
    completed = qs.filter(status=Project.Status.DONE).count()
    workspace_id, _ = _get_current_workspace(request)
    # Workspace-scoped activity timeline (only from current workspace)
    if workspace_id:
        recent_activities = Activity.objects.filter(workspace_id=workspace_id).select_related(
            'user', 'project'
        ).order_by('-created_at')[:25]
    else:
        recent_activities = Activity.objects.none()
    user_streak = None
    try:
        user_streak = UserStreak.objects.get(user=request.user)
    except UserStreak.DoesNotExist:
        pass
    context = {
        'total_projects': qs.count(),
        'projects_idea': qs.filter(status=Project.Status.IDEA).count(),
        'projects_in_progress': qs.filter(status=Project.Status.PROGRESS).count(),
        'projects_done': completed,
        'completed_count': completed,
        'challenge_total': 101,
        'challenge_week': get_challenge_week(request.user),
        'weekly_streak': get_weekly_streak(request.user),
        'user_streak': user_streak,
        'contribution_data': get_contribution_data(request.user),
        'activity_heatmap_data': get_activity_heatmap_data(request.user),
        'recent_activities': recent_activities,
        'is_superuser': request.user.is_superuser,
    }
    if request.user.is_superuser:
        from django.contrib.auth import get_user_model
        from django.utils import timezone
        User = get_user_model()
        today = timezone.now().date()
        all_projects = Project.objects.all()
        context['admin_total_users'] = User.objects.count()
        context['admin_total_projects'] = all_projects.count()
        context['admin_projects_created_today'] = all_projects.filter(
            created_at__date=today
        ).count()
        context['admin_projects_completed'] = all_projects.filter(
            status=Project.Status.DONE
        ).count()
        context['platform_activity_feed'] = ProjectActivity.objects.select_related(
            'project', 'user'
        ).order_by('-created_at')[:25]
        context['user_growth_stats'] = get_user_growth_stats()
    return render(request, 'home.html', context)


class UserListView(LoginRequiredMixin, UserPassesTestMixin, ListView):
    """List registered users (staff only)."""
    model = User
    context_object_name = 'user_list'
    template_name = 'users/user_list.html'
    ordering = ['-date_joined']

    def test_func(self):
        return self.request.user.is_staff


class ProjectListView(LoginRequiredMixin, ListView):
    """List projects (own or all for superuser), optionally filtered by status."""
    model = Project
    context_object_name = 'project_list'
    template_name = 'projects/project_list.html'

    def get_queryset(self):
        qs = _get_project_queryset(self.request).prefetch_related('tags')
        status = self.request.GET.get('status', '').lower()
        if status in dict(Project.Status.choices):
            qs = qs.filter(status=status)
        tag_slugs = self.request.GET.getlist('tag')
        if tag_slugs:
            qs = qs.filter(tags__slug__in=tag_slugs).distinct()
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['current_status'] = self.request.GET.get('status', '').lower()
        workspace_id, _ = _get_current_workspace(self.request)
        from django.db.models import Q
        qs = Tag.objects.all()
        if workspace_id is not None:
            qs = qs.filter(Q(workspace_id=workspace_id) | Q(workspace__isnull=True))
        context['all_tags'] = qs.order_by('name')
        context['selected_tags'] = self.request.GET.getlist('tag')
        return context


class ProjectDetailView(LoginRequiredMixin, DetailView):
    """Show a single project with discussion (only if user has access)."""
    model = Project
    context_object_name = 'project'
    template_name = 'projects/project_detail.html'

    def get_queryset(self):
        return _get_project_queryset(self.request)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        project = context['project']
        context['comments'] = project.comments.select_related('user', 'user__profile').order_by('created_at')
        context['comment_form'] = ProjectCommentForm()
        context['attachments'] = project.attachments.select_related('uploaded_by').order_by('-created_at')
        context['project_tags'] = list(project.tags.all())
        return context


@login_required(login_url='/accounts/login/')
def add_comment(request, pk):
    """
    POST: create a new comment on the project. Redirects back to project detail.
    Only logged-in users with access to the project can comment.
    """
    project = get_object_or_404(Project, pk=pk)
    if not _can_access_project(request, project):
        return redirect(reverse('project_list'))
    if request.method != 'POST':
        return redirect(reverse('project_detail', args=[project.pk]))
    form = ProjectCommentForm(request.POST)
    if form.is_valid():
        comment = form.save(commit=False)
        comment.project = project
        comment.user = request.user
        comment.save()
        _log_activity(request, ProjectActivity.Action.COMMENT_ADDED, project=project, message=f'{request.user.username} commented on "{project.title}"')
        if project.workspace:
            _log_workspace_activity(project.workspace, request.user, Activity.Action.COMMENT_ADDED, f"{request.user.username} added a comment", project=project)
        for u in project.members.exclude(pk=request.user.pk):
            _create_notification(u, f'{request.user.username} commented on "{project.title}"', project=project, link=f'/projects/{project.pk}/')
        ws_owner = project.workspace.owner_id if project.workspace else None
        if ws_owner and ws_owner != request.user.pk:
            from django.contrib.auth import get_user_model
            owner = get_user_model().objects.filter(pk=ws_owner).first()
            if owner:
                _create_notification(owner, f'{request.user.username} commented on "{project.title}"', project=project, link=f'/projects/{project.pk}/')
    return redirect(reverse('project_detail', args=[project.pk]) + '#discussion')


@login_required(login_url='/accounts/login/')
def upload_attachment(request, pk):
    """
    POST: upload a file to the project. Only authenticated users with access to the project can upload.
    """
    project = get_object_or_404(Project, pk=pk)
    if not _can_access_project(request, project):
        return redirect(reverse('project_list'))
    if request.method != 'POST':
        return redirect(reverse('project_detail', args=[project.pk]) + '#attachments')
    uploaded_file = request.FILES.get('file')
    if not uploaded_file:
        return redirect(reverse('project_detail', args=[project.pk]) + '#attachments')
    Attachment.objects.create(
        project=project,
        uploaded_by=request.user,
        file=uploaded_file,
    )
    return redirect(reverse('project_detail', args=[project.pk]) + '#attachments')


class ProjectCreateView(LoginRequiredMixin, CreateView):
    """Create a new project; assign to current user or current team workspace."""
    model = Project
    fields = ['title', 'description', 'status', 'start_date', 'end_date']
    template_name = 'projects/project_form.html'
    success_url = reverse_lazy('project_list')

    def form_valid(self, form):
        _, workspace = _get_current_workspace(self.request)
        if workspace:
            form.instance.workspace = workspace
            form.instance.created_by = self.request.user
        response = super().form_valid(form)
        project = self.object
        if project and project.workspace:
            _log_workspace_activity(project.workspace, self.request.user, Activity.Action.PROJECT_CREATED, f"created project '{project.title}'", project=project)
            for wm in WorkspaceMember.objects.filter(workspace=project.workspace).exclude(user_id=self.request.user.pk):
                _create_notification(wm.user, f'{self.request.user.username} created project "{project.title}"', project=project, link=f'/projects/{project.pk}/')
        return response


class ProjectUpdateView(LoginRequiredMixin, UpdateView):
    """Edit an existing project (owner or team admin only; members can only update status via Kanban)."""
    model = Project
    fields = ['title', 'description', 'status', 'start_date', 'end_date']
    context_object_name = 'project'
    template_name = 'projects/project_form.html'
    success_url = reverse_lazy('project_list')

    def get_queryset(self):
        qs = _get_project_queryset(self.request)
        if self.request.user.is_superuser:
            return qs
        return qs.filter(workspace__members__user=self.request.user, workspace__members__role__in=[WorkspaceMember.Role.OWNER, WorkspaceMember.Role.ADMIN]).distinct()


class ProjectDeleteView(LoginRequiredMixin, DeleteView):
    """Delete a project (owner or team admin only)."""
    model = Project
    context_object_name = 'project'
    template_name = 'projects/project_confirm_delete.html'
    success_url = reverse_lazy('project_list')

    def get_queryset(self):
        qs = _get_project_queryset(self.request)
        if self.request.user.is_superuser:
            return qs
        return qs.filter(workspace__members__user=self.request.user, workspace__members__role__in=[WorkspaceMember.Role.OWNER, WorkspaceMember.Role.ADMIN]).distinct()


# --- JSON API (for interactive dashboard) ---

def _api_login_required(view_func):
    """Decorator: return 401 JSON if not authenticated (for Fetch API)."""
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return JsonResponse({'error': 'Authentication required'}, status=401)
        return view_func(request, *args, **kwargs)
    return wrapper


@login_required(login_url='/accounts/login/')
@require_http_methods(['POST'])
def update_project_status(request):
    """
    POST /projects/update-status/
    Body: JSON { project_id: int, status: "idea"|"progress"|"done" }
    Updates project status; returns JSON. User must have permission (workspace member).
    """
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'error': 'Invalid JSON'}, status=400)
    project_id = data.get('project_id')
    if project_id is None:
        return JsonResponse({'error': 'project_id is required'}, status=400)
    try:
        project_id = int(project_id)
    except (TypeError, ValueError):
        return JsonResponse({'error': 'project_id must be an integer'}, status=400)
    new_status = (data.get('status') or '').strip().lower()
    if new_status not in dict(Project.Status.choices):
        return JsonResponse({'error': 'Invalid status'}, status=400)
    project = get_object_or_404(Project, pk=project_id)
    if not _can_access_project(request, project):
        return JsonResponse({'error': 'Forbidden'}, status=403)
    old_status = project.status
    project.status = new_status
    project.save(update_fields=['status'])
    if old_status != new_status:
        _log_activity(request, ProjectActivity.Action.STATUS_CHANGED, project=project, message=f'"{project.title}" → {project.get_status_display()}')
        for u in project.members.exclude(pk=request.user.pk):
            _create_notification(u, f'{request.user.username} moved "{project.title}" to {project.get_status_display()}', project=project, link=f'/projects/{project.pk}/')
        if new_status == Project.Status.DONE:
            update_user_streak_on_completion(request.user)
    _broadcast_project_refresh(project)
    _broadcast_project_update(project, 'updated')
    if project.workspace:
        _log_workspace_activity(project.workspace, request.user, Activity.Action.PROJECT_MOVED, f"moved project to {project.get_status_display()}", project=project)
    return JsonResponse({
        'success': True,
        'project_id': project.pk,
        'status': project.status,
        'status_display': project.get_status_display(),
    })


@_api_login_required
@require_http_methods(['GET'])
def api_project_list(request):
    """GET /api/projects/?team=<id>&status=...&q=...&tag=... — list projects for workspace (?team= for team, omit for personal)."""
    qs = _get_project_queryset(request).prefetch_related('tags', 'members', 'members__profile')
    status = request.GET.get('status', '').lower()
    if status in dict(Project.Status.choices):
        qs = qs.filter(status=status)
    q = (request.GET.get('q') or '').strip()
    if q:
        from django.db.models import Q
        qs = qs.filter(Q(title__icontains=q) | Q(description__icontains=q))
    tag_slugs = request.GET.getlist('tag')
    if tag_slugs:
        qs = qs.filter(tags__slug__in=tag_slugs).distinct()
    return JsonResponse({'projects': [_project_to_dict(p) for p in qs]})


@_api_login_required
@require_http_methods(['POST'])
def api_project_create(request):
    """POST /api/projects/create/ — body: JSON { title, description?, status?, start_date?, end_date? }."""
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'error': 'Invalid JSON'}, status=400)
    title = (data.get('title') or '').strip()
    if not title:
        return JsonResponse({'error': 'Title is required'}, status=400)
    status = (data.get('status') or 'idea').lower()
    if status not in dict(Project.Status.choices):
        status = Project.Status.IDEA

    def parse_date(v):
        if not v:
            return None
        if isinstance(v, date):
            return v
        try:
            return date.fromisoformat(str(v).split('T')[0]) if v else None
        except (ValueError, TypeError):
            return None

    workspace_id, workspace = _get_current_workspace(request)
    if not workspace_id:
        personal = _get_or_create_personal_workspace(request.user)
        if personal:
            workspace_id = personal.pk
            workspace = personal
    if not workspace_id:
        return JsonResponse({'error': 'No workspace'}, status=400)
    ws_choice = data.get('workspace')
    if ws_choice not in (None, '', 'personal') and str(ws_choice).strip():
        try:
            wid = int(ws_choice)
            if WorkspaceMember.objects.filter(workspace_id=wid, user=request.user).exists():
                workspace = Workspace.objects.get(pk=wid)
                workspace_id = wid
        except (TypeError, ValueError, Workspace.DoesNotExist):
            pass
    project = Project(
        workspace_id=workspace_id,
        created_by=request.user,
        title=title,
        description=(data.get('description') or '').strip(),
        status=status,
        start_date=parse_date(data.get('start_date')),
        end_date=parse_date(data.get('end_date')),
    )
    project.save()
    _apply_project_tags(project, data.get('tags'))
    member_ids = data.get('members') or data.get('member_ids') or []
    _apply_project_members(project, member_ids, request.user)
    if project.status == Project.Status.DONE:
        update_user_streak_on_completion(request.user)
    _log_activity(request, ProjectActivity.Action.CREATED, project=project, message=f'Project "{project.title}" created')
    if project.workspace:
        _log_workspace_activity(project.workspace, request.user, Activity.Action.PROJECT_CREATED, f"created project '{project.title}'", project=project)
        for u in WorkspaceMember.objects.filter(workspace=project.workspace).exclude(user_id=request.user.pk):
            _create_notification(u.user, f'{request.user.username} created project "{project.title}"', project=project, link=f'/projects/{project.pk}/')
    for u in project.members.exclude(pk=request.user.pk):
        _create_notification(u, f'{request.user.username} assigned you to "{project.title}"', project=project, link=f'/projects/{project.pk}/')
    project_dict = _project_to_dict(project)
    _broadcast_project_refresh(project)
    _broadcast_project_update(project, 'created', project_dict)
    return JsonResponse(project_dict, status=201)


@_api_login_required
@require_http_methods(['PUT', 'PATCH'])
def api_project_update(request, pk):
    """PUT/PATCH /api/projects/update/<id>/ — status update allowed for team members; full edit for owner/admin."""
    project = get_object_or_404(Project, pk=pk)
    if not _can_access_project(request, project):
        return JsonResponse({'error': 'Forbidden'}, status=403)
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'error': 'Invalid JSON'}, status=400)
    # Workspace members (non-admin) can only update status
    if not _can_edit_project(request, project):
        if set(data.keys()) - {'status'}:
            return JsonResponse({'error': 'Only status can be updated'}, status=403)
        if 'status' in data:
            s = str(data['status']).lower()
            if s in dict(Project.Status.choices):
                old_status = project.status
                project.status = s
                project.save(update_fields=['status'])
                if old_status != project.status:
                    _log_activity(request, ProjectActivity.Action.STATUS_CHANGED, project=project, message=f'"{project.title}" → {project.get_status_display()}')
                    if project.workspace:
                        _log_workspace_activity(project.workspace, request.user, Activity.Action.PROJECT_MOVED, f"moved project to {project.get_status_display()}", project=project)
                    for u in project.members.exclude(pk=request.user.pk):
                        _create_notification(u, f'{request.user.username} moved "{project.title}" to {project.get_status_display()}', project=project, link=f'/projects/{project.pk}/')
                    if project.status == Project.Status.DONE:
                        update_user_streak_on_completion(request.user)
                _broadcast_project_refresh(project)
                _broadcast_project_update(project, 'updated')
        return JsonResponse(_project_to_dict(project))
    old_status = project.status
    if 'title' in data and data['title']:
        project.title = str(data['title']).strip()
    if 'description' in data:
        project.description = str(data.get('description') or '').strip()
    if 'status' in data:
        s = str(data['status']).lower()
        if s in dict(Project.Status.choices):
            project.status = s
    def _parse_date(v):
        if not v:
            return None
        if isinstance(v, date):
            return v
        try:
            return date.fromisoformat(str(v).split('T')[0]) if v else None
        except (ValueError, TypeError):
            return None
    if 'start_date' in data:
        project.start_date = _parse_date(data.get('start_date'))
    if 'end_date' in data:
        project.end_date = _parse_date(data.get('end_date'))
    if 'tags' in data:
        _apply_project_tags(project, data.get('tags'))
    if 'members' in data or 'member_ids' in data:
        prev_ids = set(project.members.values_list('pk', flat=True))
        _apply_project_members(project, data.get('members') or data.get('member_ids') or [], request.user)
        new_ids = set(project.members.values_list('pk', flat=True))
        for u in project.members.filter(pk__in=new_ids - prev_ids).exclude(pk=request.user.pk):
            _create_notification(u, f'{request.user.username} assigned you to "{project.title}"', project=project, link=f'/projects/{project.pk}/')
        if new_ids != prev_ids:
            _log_activity(request, ProjectActivity.Action.MEMBERS_ASSIGNED, project=project, message=f'Members updated on "{project.title}"')
    project.save()
    if old_status != project.status:
        _log_activity(request, ProjectActivity.Action.STATUS_CHANGED, project=project, message=f'"{project.title}" → {project.get_status_display()}')
        if project.workspace:
            _log_workspace_activity(project.workspace, request.user, Activity.Action.PROJECT_MOVED, f"moved project to {project.get_status_display()}", project=project)
        for u in project.members.exclude(pk=request.user.pk):
            _create_notification(u, f'{request.user.username} moved "{project.title}" to {project.get_status_display()}', project=project, link=f'/projects/{project.pk}/')
        if project.status == Project.Status.DONE:
            update_user_streak_on_completion(request.user)
    else:
        _log_activity(request, ProjectActivity.Action.EDITED, project=project, message=f'Project "{project.title}" edited')
        if project.workspace:
            _log_workspace_activity(project.workspace, request.user, Activity.Action.PROJECT_EDITED, f"edited project '{project.title}'", project=project)
    project_dict = _project_to_dict(project)
    _broadcast_project_refresh(project)
    _broadcast_project_update(project, 'updated', project_dict)
    return JsonResponse(project_dict)


@_api_login_required
@require_http_methods(['DELETE', 'POST'])
def api_project_delete(request, pk):
    """DELETE or POST /api/projects/delete/<id>/ — deletes project (owner or admin for team; owner for personal)."""
    project = get_object_or_404(Project, pk=pk)
    if not _can_edit_project(request, project):
        return JsonResponse({'error': 'Forbidden'}, status=403)
    title = project.title
    _broadcast_project_refresh(project)
    _broadcast_project_update(project, 'deleted')
    if project.workspace:
        _log_workspace_activity(project.workspace, request.user, Activity.Action.PROJECT_DELETED, f"deleted project '{title}'", project=None)
    project.delete()
    _log_activity(request, ProjectActivity.Action.DELETED, project=None, message=f'Project "{title}" deleted')
    return JsonResponse({'ok': True}, status=200)


@_api_login_required
@require_http_methods(['GET'])
def api_activity_list(request):
    """GET /api/activity/ — returns recent activity (user's or all for superuser)."""
    if request.user.is_superuser:
        activities = ProjectActivity.objects.select_related('project', 'user').order_by('-created_at')[:30]
    else:
        activities = ProjectActivity.objects.filter(
            user=request.user
        ).select_related('project').order_by('-created_at')[:30]
    out = []
    for a in activities:
        out.append({
            'id': a.pk,
            'action': a.action,
            'message': a.message,
            'created_at': a.created_at.isoformat() if a.created_at else None,
        })
    return JsonResponse({'activities': out})


@_api_login_required
@require_http_methods(['GET', 'POST'])
def api_project_comments(request, pk):
    """GET /api/projects/<id>/comments/ — list comments. POST — add comment."""
    project = get_object_or_404(Project, pk=pk)
    if not _can_access_project(request, project):
        return JsonResponse({'error': 'Forbidden'}, status=403)
    if request.method == 'GET':
        comments = project.comments.select_related('user', 'user__profile').order_by('created_at')
        out = [{
            'id': c.pk,
            'user': _user_to_dict(c.user),
            'text': c.text,
            'created_at': c.created_at.isoformat() if c.created_at else None,
        } for c in comments]
        return JsonResponse({'comments': out})
    # POST
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'error': 'Invalid JSON'}, status=400)
    text = (data.get('text') or '').strip()
    if not text:
        return JsonResponse({'error': 'Text is required'}, status=400)
    comment = ProjectComment.objects.create(project=project, user=request.user, text=text)
    _log_activity(request, ProjectActivity.Action.COMMENT_ADDED, project=project, message=f'{request.user.username} commented on "{project.title}"')
    if project.workspace:
        _log_workspace_activity(project.workspace, request.user, Activity.Action.COMMENT_ADDED, f"{request.user.username} added a comment", project=project)
    for u in project.members.exclude(pk=request.user.pk):
        _create_notification(u, f'{request.user.username} commented on "{project.title}"', project=project, link=f'/projects/{project.pk}/')
    ws_owner = project.workspace.owner_id if project.workspace else None
    if ws_owner and ws_owner != request.user.pk:
        from django.contrib.auth import get_user_model
        owner = get_user_model().objects.filter(pk=ws_owner).first()
        if owner:
            _create_notification(owner, f'{request.user.username} commented on "{project.title}"', project=project, link=f'/projects/{project.pk}/')
    return JsonResponse({
        'id': comment.pk,
        'user': _user_to_dict(comment.user),
        'text': comment.text,
        'created_at': comment.created_at.isoformat() if comment.created_at else None,
    }, status=201)


@_api_login_required
@require_http_methods(['GET'])
def api_project_activity(request, pk):
    """GET /api/projects/<id>/activity/ — activity history for a project."""
    project = get_object_or_404(Project, pk=pk)
    if not _can_access_project(request, project):
        return JsonResponse({'error': 'Forbidden'}, status=403)
    activities = project.activities.select_related('user').order_by('-created_at')[:50]
    out = [{
        'id': a.pk,
        'action': a.action,
        'message': a.message,
        'user': _user_to_dict(a.user) if a.user else None,
        'created_at': a.created_at.isoformat() if a.created_at else None,
    } for a in activities]
    return JsonResponse({'activities': out})


@_api_login_required
@require_http_methods(['GET'])
def api_tag_list(request):
    """GET /api/tags/ — list tags for current workspace (for tag selector)."""
    workspace_id, _ = _get_current_workspace(request)
    from django.db.models import Q
    qs = Tag.objects.all()
    if workspace_id is not None:
        qs = qs.filter(Q(workspace_id=workspace_id) | Q(workspace__isnull=True))
    qs = qs.order_by('name')
    out = [{'id': t.pk, 'name': t.name, 'slug': t.slug, 'color': t.color or '#6b7280'} for t in qs]
    return JsonResponse({'tags': out})


@_api_login_required
@require_http_methods(['POST'])
def api_tag_create(request):
    """POST /api/tags/create/ — create a tag in current workspace. Body: { name, color? }."""
    workspace_id, workspace = _get_current_workspace(request)
    if not workspace_id:
        return JsonResponse({'error': 'No workspace'}, status=400)
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'error': 'Invalid JSON'}, status=400)
    name = (data.get('name') or '').strip()
    if not name:
        return JsonResponse({'error': 'Name is required'}, status=400)
    color = (data.get('color') or '#6b7280').strip() or '#6b7280'
    from django.utils.text import slugify
    slug = slugify(name)[:50] or 'tag'
    tag, created = Tag.objects.get_or_create(
        workspace_id=workspace_id, slug=slug,
        defaults={'name': name, 'color': color}
    )
    if not created:
        tag.color = color
        tag.name = name
        tag.save(update_fields=['color', 'name'])
    return JsonResponse({'id': tag.pk, 'name': tag.name, 'slug': tag.slug, 'color': tag.color or '#6b7280'}, status=201)


@_api_login_required
@require_http_methods(['GET'])
def api_team_members(request):
    """GET /api/team-members/ — assignable members for current workspace."""
    _, workspace = _get_current_workspace(request)
    if workspace:
        user_ids = list(WorkspaceMember.objects.filter(workspace=workspace).values_list('user_id', flat=True))
        users = list(request.user.__class__.objects.filter(pk__in=user_ids).select_related('profile'))
    else:
        users = [request.user]
    out = [_user_to_dict(u) for u in users]
    return JsonResponse({'members': out})


@_api_login_required
@require_http_methods(['GET'])
def api_notifications(request):
    """GET /api/notifications/ — recent notifications for current user in current workspace."""
    workspace_id, _ = _get_current_workspace(request)
    qs = Notification.objects.filter(user=request.user)
    if workspace_id is not None:
        qs = qs.filter(workspace_id=workspace_id)
    notifications = qs.select_related('project').order_by('-created_at')[:25]
    out = [{
        'id': n.pk,
        'message': n.message,
        'link': n.link,
        'read': n.is_read,
        'created_at': n.created_at.isoformat() if n.created_at else None,
    } for n in notifications]
    unread_count = qs.filter(is_read=False).count()
    return JsonResponse({'notifications': out, 'unread_count': unread_count})


@_api_login_required
@require_http_methods(['POST'])
def api_notification_mark_read(request, pk):
    """POST /api/notifications/<id>/read/ — mark notification as read."""
    n = get_object_or_404(Notification, pk=pk, user=request.user)
    n.is_read = True
    n.save(update_fields=['is_read'])
    return JsonResponse({'ok': True})


def custom_404(request, exception):
    """Custom 404 page handler."""
    return render(request, '404.html', status=404)
