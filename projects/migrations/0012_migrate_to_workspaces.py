# Data migration: create workspaces from users/teams and assign projects

from django.db import migrations


def role_map(team_role):
    m = {'owner': 'owner', 'admin': 'admin', 'member': 'member'}
    return m.get(team_role, 'member')


def forward(apps, schema_editor):
    User = apps.get_model('auth', 'User')
    Workspace = apps.get_model('projects', 'Workspace')
    WorkspaceMember = apps.get_model('projects', 'WorkspaceMember')
    Team = apps.get_model('projects', 'Team')
    TeamMembership = apps.get_model('projects', 'TeamMembership')
    Project = apps.get_model('projects', 'Project')

    # 1. Personal workspace per user
    for user in User.objects.all():
        ws, _ = Workspace.objects.get_or_create(
            owner_id=user.pk,
            is_personal=True,
            defaults={'name': 'Personal'}
        )
        WorkspaceMember.objects.get_or_create(
            workspace=ws,
            user_id=user.pk,
            defaults={'role': 'owner'}
        )

    # 2. Team -> Workspace and members
    team_to_workspace = {}
    for team in Team.objects.select_related('owner').all():
        ws = Workspace.objects.create(
            name=team.name,
            owner_id=team.owner_id,
            is_personal=False
        )
        team_to_workspace[team.pk] = ws
        WorkspaceMember.objects.get_or_create(
            workspace=ws,
            user_id=team.owner_id,
            defaults={'role': 'owner'}
        )
        for tm in TeamMembership.objects.filter(team=team).exclude(user_id=team.owner_id):
            WorkspaceMember.objects.get_or_create(
                workspace=ws,
                user_id=tm.user_id,
                defaults={'role': role_map(tm.role)}
            )

    # 3. Assign projects to workspaces
    for project in Project.objects.all():
        if project.owner_user_id:
            personal = Workspace.objects.get(owner_id=project.owner_user_id, is_personal=True)
            project.workspace_id = personal.pk
            project.created_by_id = project.owner_user_id
        elif project.owner_team_id:
            project.workspace_id = team_to_workspace[project.owner_team_id].pk
            project.created_by_id = project.owner_user_id or Team.objects.get(pk=project.owner_team_id).owner_id
        project.save()


def reverse(apps, schema_editor):
    # Not reversible without storing old owner_user/owner_team
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('projects', '0011_add_workspace_models'),
    ]

    operations = [
        migrations.RunPython(forward, reverse),
    ]
