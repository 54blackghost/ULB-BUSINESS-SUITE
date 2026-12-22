"""
Contrôle d'accès de la console plateforme — point de passage obligatoire de toute
route `/platform/...`.

Pour chaque requête, côté serveur :
1. utilisateur authentifié (token Clerk vérifié) ;
2. membre ACTIF de l'équipe ULB — sinon 404 : la console n'existe pas pour les autres ;
3. double authentification : la session doit avoir vérifié un second facteur
   (claim `fva`), il y a moins de PLATFORM_MFA_MAX_AGE_MINUTES — sinon 403
   `mfa_required` / `reverification_required` ;
4. le rôle possède la permission exigée par la vue pour la méthode HTTP — sinon 403 ;
5. toute écriture (POST/PATCH/PUT/DELETE) exige un second facteur vérifié depuis
   moins de PLATFORM_MFA_RECENT_MINUTES (re-vérification « step-up »).

Usage :

    class PlatformOrganizationsView(APIView):
        permission_classes = [PlatformPermission]
        required_platform_permissions = {"GET": "platform.organizations.view"}

Une vue sans `required_platform_permissions` est fermée.
"""

from __future__ import annotations

from django.conf import settings
from rest_framework.exceptions import NotAuthenticated, NotFound, PermissionDenied
from rest_framework.permissions import BasePermission

from apps.identity import mfa

from .services import get_active_staff

WRITE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


class PlatformPermission(BasePermission):
    def has_permission(self, request, view) -> bool:
        if not request.user or not request.user.is_authenticated:
            raise NotAuthenticated()

        staff = get_active_staff(request.user)
        if staff is None:
            raise NotFound()
        request.platform_staff = staff

        # Seule la vue « qui suis-je » répond sans 2FA : l'interface doit pouvoir
        # expliquer à un nouvel employé qu'il lui faut activer la double authentification.
        if getattr(view, "platform_mfa_exempt", False):
            return True

        mfa.require_mfa(request, "La console d'administration exige la double authentification.")

        required = getattr(view, "required_platform_permissions", None)
        if required is None:
            raise PermissionDenied()
        needed = required.get(request.method) if isinstance(required, dict) else required
        if needed is None and request.method == "HEAD":
            needed = required.get("GET")
        if needed is None and request.method != "OPTIONS":
            raise PermissionDenied()
        if needed and needed not in staff.permissions:
            raise PermissionDenied("Votre rôle dans l'équipe ULB ne permet pas cette action.")

        max_age = settings.PLATFORM_MFA_RECENT_MINUTES if request.method in WRITE_METHODS \
            else settings.PLATFORM_MFA_MAX_AGE_MINUTES
        mfa.require_recent_mfa(request, max_age)
        return True
