"""
WSGI config for project101.
"""
import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'project101.settings')

application = get_wsgi_application()
