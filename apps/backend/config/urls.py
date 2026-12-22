"""
Routage racine de ULB Core.

Toute l'API vit sous /api/v1/. Chaque domaine expose son propre urls.py.
La documentation OpenAPI et l'admin Django ne sont montés que s'ils sont
explicitement activés (désactivés par défaut en production).
"""

from django.conf import settings
from django.contrib import admin
from django.urls import include, path

api_v1 = [
    path("", include("common.urls")),
    path("", include("apps.identity.urls")),
    path("", include("apps.organizations.urls")),
    path("", include("apps.access.urls")),
    path("", include("apps.modules_registry.urls")),
    path("", include("apps.subscriptions.urls")),
    path("", include("apps.notifications.urls")),
    path("", include("apps.audit.urls")),
    path("", include("apps.platform.urls")),
    # Répertoire partagé et logiciels FX
    path("", include("apps.contacts.urls")),
    path("", include("apps.relancefx.urls")),
    path("", include("apps.teambox.urls")),
    path("", include("apps.billfx.urls")),
    path("", include("apps.countfx.urls")),
    path("", include("apps.screentimefx.urls")),
]

urlpatterns = [path("api/v1/", include(api_v1))]

if settings.API_DOCS_ENABLED:
    from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

    urlpatterns += [
        path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
        path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    ]

if settings.ADMIN_ENABLED:
    urlpatterns += [path(settings.ADMIN_URL_PATH, admin.site.urls)]
