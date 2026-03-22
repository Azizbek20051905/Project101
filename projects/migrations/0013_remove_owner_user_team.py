# Remove legacy owner fields and make workspace required

from django.db import migrations, models
import django.db.models.deletion


def ensure_no_null_workspace(apps, schema_editor):
    """Ensure every project has a workspace (data migration 0012 should have set it)."""
    Project = apps.get_model('projects', 'Project')
    Workspace = apps.get_model('projects', 'Workspace')
    for p in Project.objects.filter(workspace__isnull=True):
        # Fallback: assign to first personal workspace (should not happen if 0012 ran)
        first_personal = Workspace.objects.filter(is_personal=True).first()
        if first_personal:
            p.workspace = first_personal
            p.save(update_fields=['workspace_id'])


class Migration(migrations.Migration):

    dependencies = [
        ('projects', '0012_migrate_to_workspaces'),
    ]

    operations = [
        migrations.RunPython(ensure_no_null_workspace, migrations.RunPython.noop),
        migrations.RemoveField(model_name='project', name='owner_team'),
        migrations.RemoveField(model_name='project', name='owner_user'),
        migrations.AlterField(
            model_name='project',
            name='workspace',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name='projects',
                to='projects.workspace',
            ),
        ),
    ]
