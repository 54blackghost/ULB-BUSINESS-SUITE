from django.urls import path

from . import views

urlpatterns = [
    path("modules/", views.ModuleListView.as_view(), name="modules"),
    path("modules/<slug:module_code>/", views.ModuleDetailView.as_view(), name="module-detail"),
    path("organizations/<uuid:organization_id>/modules/", views.OrganizationModuleListView.as_view(),
         name="organization-modules"),
    path("organizations/<uuid:organization_id>/modules/<slug:module_code>/activate/",
         views.ModuleActivateView.as_view(), name="module-activate"),
    path("organizations/<uuid:organization_id>/modules/<slug:module_code>/deactivate/",
         views.ModuleDeactivateView.as_view(), name="module-deactivate"),
]
