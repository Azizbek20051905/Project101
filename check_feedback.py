import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'project101.settings')
django.setup()

from projects.models import Feedback

count = Feedback.objects.count()
latest = Feedback.objects.order_by('-created_at')[:5]

print(f"Total: {count}")
for f in latest:
    print(f"- {f.name} ({f.category}): {f.message[:30]}...")
