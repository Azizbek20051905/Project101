"""
URL configuration for project101.
"""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import path, include
from django.contrib.sitemaps.views import sitemap
from django.views.generic import TemplateView
from projects.sitemaps import StaticViewSitemap, ProfileSitemap

sitemaps = {
    'static': StaticViewSitemap,
    'profiles': ProfileSitemap,
}

"""
URL configuration for project101.
"""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import path, include
from django.contrib.sitemaps.views import sitemap
from django.views.generic import TemplateView
from projects.sitemaps import StaticViewSitemap, ProfileSitemap

sitemaps = {
    'static': StaticViewSitemap,
    'profiles': ProfileSitemap,
}

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('projects.urls')),
    path('accounts/', include('allauth.urls')),
    
    # SEO
    path('sitemap.xml', sitemap, {'sitemaps': sitemaps}, name='django.contrib.sitemaps.views.sitemap'),
    path('robots.txt', TemplateView.as_view(template_name="robots.txt", content_type="text/plain")),
]

handler404 = 'projects.views.custom_404'

if settings.DEBUG and getattr(settings, 'MEDIA_URL', None):
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
