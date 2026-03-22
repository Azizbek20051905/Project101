# Generated manually for Project101 workspace ownership refactor

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('projects', '0009_add_members_comments_notifications'),
    ]

    operations = [
        migrations.RenameField(
            model_name='project',
            old_name='user',
            new_name='owner_user',
        ),
        migrations.RenameField(
            model_name='project',
            old_name='team',
            new_name='owner_team',
        ),
    ]
