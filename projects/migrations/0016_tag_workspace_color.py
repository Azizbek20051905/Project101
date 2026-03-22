# Tag: add workspace and color; then backfill workspace and switch to unique_together (workspace, slug)

from django.db import migrations, models
import django.db.models.deletion


def backfill_tag_workspace(apps, schema_editor):
    Tag = apps.get_model('projects', 'Tag')
    Project = apps.get_model('projects', 'Project')
    Workspace = apps.get_model('projects', 'Workspace')
    for tag in Tag.objects.filter(workspace__isnull=True):
        # Assign to first project's workspace that has this tag
        proj = Project.objects.filter(tags=tag).first()
        if proj and proj.workspace_id:
            tag.workspace_id = proj.workspace_id
            tag.save(update_fields=['workspace_id'])
        else:
            first_ws = Workspace.objects.first()
            if first_ws:
                tag.workspace_id = first_ws.id
                tag.save(update_fields=['workspace_id'])


class Migration(migrations.Migration):

    dependencies = [
        ('projects', '0015_add_attachment_model'),
    ]

    operations = [
        migrations.AddField(
            model_name='tag',
            name='workspace',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name='tags',
                to='projects.workspace',
            ),
        ),
        migrations.AddField(
            model_name='tag',
            name='color',
            field=models.CharField(default='#6b7280', max_length=20),
        ),
        migrations.RunPython(backfill_tag_workspace, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='tag',
            name='slug',
            field=models.SlugField(allow_unicode=False, max_length=50),
        ),
        migrations.AlterField(
            model_name='tag',
            name='name',
            field=models.CharField(max_length=50),
        ),
        migrations.AlterUniqueTogether(
            name='tag',
            unique_together={('workspace', 'slug')},
        ),
    ]
