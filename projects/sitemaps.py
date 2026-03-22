from django.contrib.sitemaps import Sitemap
from django.urls import reverse
from django.contrib.auth import get_user_model
from .models import Profile

class StaticViewSitemap(Sitemap):
    """Sitemap for static/important public views like landing and demo."""
    priority = 1.0
    changefreq = 'daily'

    def items(self):
        return ['landing', 'demo']

    def location(self, item):
        return reverse(item)

class ProfileSitemap(Sitemap):
    """Sitemap for public user profile pages."""
    priority = 0.5
    changefreq = 'weekly'

    def items(self):
        User = get_user_model()
        # Only include users with active profiles
        return User.objects.filter(is_active=True).order_by('id')

    def location(self, obj):
        return reverse('public_profile', args=[obj.username])
