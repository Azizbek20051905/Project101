from .models import Project, Profile, Workspace, WorkspaceMember


WORKSPACE_SESSION_KEY = 'project101_workspace'


def user_profile(request):
    """Ensure authenticated user has a Profile and expose it as user_profile in templates."""
    if request.user.is_authenticated:
        profile, _ = Profile.objects.get_or_create(user=request.user)
        return {'user_profile': profile}
    return {'user_profile': None}


def challenge_progress(request):
    """Add challenge progress (X/101) to template context — completed count in user's personal workspace."""
    if request.user.is_authenticated:
        if request.user.is_superuser:
            completed = Project.objects.filter(status=Project.Status.DONE).count()
        else:
            personal = Workspace.objects.filter(owner=request.user, is_personal=True).first()
            if personal:
                completed = Project.objects.filter(workspace=personal, status=Project.Status.DONE).count()
            else:
                completed = 0
        return {'challenge_completed': completed, 'challenge_total': 101}
    return {'challenge_completed': 0, 'challenge_total': 101}


def _get_or_create_personal_workspace(user):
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


def workspace_context(request):
    """Current workspace and user's workspaces for navbar. URL ?workspace=<id> overrides session."""
    if not request.user.is_authenticated:
        return {
            'current_workspace': None,
            'current_workspace_id': None,
            'current_team': None,
            'current_team_id': None,
            'user_teams': [],
            'user_workspaces': [],
            'current_team_members': [],
        }
    personal = _get_or_create_personal_workspace(request.user)
    path = (request.path or '').rstrip('/')
    on_project_list_page = (path == '/projects')
    ws_param = request.GET.get('workspace')
    current_workspace = None

    if ws_param:
        try:
            wid = int(ws_param)
            if WorkspaceMember.objects.filter(workspace_id=wid, user=request.user).exists():
                current_workspace = Workspace.objects.filter(pk=wid).first()
                if current_workspace:
                    request.session[WORKSPACE_SESSION_KEY] = {'workspace_id': wid}
        except (TypeError, ValueError):
            pass
    if on_project_list_page and not ws_param:
        request.session[WORKSPACE_SESSION_KEY] = {'workspace_id': personal.pk if personal else None}
        current_workspace = personal
    if current_workspace is None:
        sess = request.session.get(WORKSPACE_SESSION_KEY)
        if isinstance(sess, dict) and sess.get('workspace_id'):
            try:
                w = Workspace.objects.get(pk=sess['workspace_id'])
                if WorkspaceMember.objects.filter(workspace=w, user=request.user).exists():
                    current_workspace = w
            except Workspace.DoesNotExist:
                pass
        if current_workspace is None:
            current_workspace = personal

    user_workspaces = list(Workspace.objects.filter(members__user=request.user).distinct().order_by('-is_personal', 'name'))
    current_team_members = []
    if current_workspace:
        def _user_dict(u):
            if not u:
                return None
            try:
                avatar = getattr(u, 'profile', None) and getattr(u.profile, 'avatar', None)
                url = avatar.url if avatar else None
            except Exception:
                url = None
            return {'id': u.pk, 'username': u.username, 'avatar_url': url}
        members = current_workspace.members.select_related('user', 'user__profile').order_by('user__username')
        current_team_members = [_user_dict(m.user) for m in members]

    return {
        'current_workspace': current_workspace,
        'current_workspace_id': current_workspace.pk if current_workspace else None,
        'current_team': current_workspace,
        'current_team_id': current_workspace.pk if current_workspace else None,
        'user_teams': user_workspaces,
        'user_workspaces': user_workspaces,
        'current_team_members': current_team_members,
    }
