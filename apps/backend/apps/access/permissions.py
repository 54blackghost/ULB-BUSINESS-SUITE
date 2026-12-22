"""
Contrôle d'accès multi-tenant — LE point de passage obligatoire de toute route
`/organizations/{organization_id}/...`.

Pour chaque requête, côté serveur :
1. l'utilisateur est authentifié (token Clerk vérifié) ;
2. il possède une adhésion ACTIVE à l'organisation de l'URL, elle-même ACTIVE ;
   sinon -> 404 (on ne révèle pas l'existence d'une organisation à un non-membre) ;
3. son rôle contient la permission exigée par la vue pour la méthode HTTP ;
   sinon -> 403.

Le résultat est exposé à la vue via `request.organization` et `request.membership`.
Les vues ne doivent JAMAIS lire un organization_id ailleurs (corps, query string).

Pour un logiciel FX, la vue déclare aussi `required_module` (code ou tuple de codes,
« l'un d'eux suffit ») : sans module utilisable -> 403 `module_inactive`.

Usage :

    class MembersView(APIView):
        permission_classes = [OrganizationPermission]
        required_permissions = {"GET": "members.view", "POST": "members.invite"}
"""

from __future__ import annotations

from rest_framework.exceptions import NotAuthenticated, NotFound, PermissionDenied
from rest_framework.permissions import BasePermission

from common.exceptions import ForbiddenError


def get_active_membership(user, organization_id):
    from apps.organizations.models import Membership, Organization

    return (
        Membership.objects.select_related("organization", "role")
        .filter(
            organization_id=organization_id,
            user=user,
            status=Membership.Status.ACTIVE,
            organization__status=Organization.Status.ACTIVE,
        )
        .first()
    )


class OrganizationPermission(BasePermission):
    def has_permission(self, request, view) -> bool:
        if not request.user or not request.user.is_authenticated:
            raise NotAuthenticated()

        organization_id = view.kwargs.get("organization_id")
        if organization_id is None:  # erreur de configuration : refuser par défaut
            raise PermissionDenied()

        membership = get_active_membership(request.user, organization_id)
        if membership is None:
            raise NotFound("Organisation introuvable.")

        request.membership = membership
        request.organization = membership.organization

        # Double authentification exigée par la plateforme ou par l'organisation.
        # La preuve vient du token signé (claim fva), jamais d'une donnée du client.
        from django.conf import settings

        if settings.MFA_REQUIRED_FOR_ALL or membership.organization.require_mfa:
            from apps.identity.mfa import require_mfa

            require_mfa(request, "Cette organisation exige la double authentification. "
                                 "Activez-la dans votre compte pour continuer.")

        # Logiciel FX : la route n'existe pour l'organisation que si le module est
        # activé ET couvert par un abonnement vivant (un abonnement expiré coupe l'accès
        # immédiatement, sans attendre une tâche de maintenance).
        required_module = getattr(view, "required_module", None)
        if required_module:
            from apps.modules_registry.services import usable_module_codes

            wanted = {required_module} if isinstance(required_module, str) else set(required_module)
            if not wanted & usable_module_codes(membership.organization):
                raise ForbiddenError("Ce logiciel n'est pas activé pour votre organisation.", code="module_inactive",
                                     details={"modules": sorted(wanted)})

        required = getattr(view, "required_permissions", None)
        if required is None:
            raise PermissionDenied()  # une vue sans politique explicite est fermée
        needed = required.get(request.method) if isinstance(required, dict) else required
        if needed is None and request.method == "HEAD":
            needed = required.get("GET")
        if needed is None and request.method != "OPTIONS":
            raise PermissionDenied()
        if needed and needed not in membership.role.permission_codenames():
            raise PermissionDenied("Votre rôle ne permet pas cette action.")
        return True


def has_perm(membership, codename: str) -> bool:
    return codename in membership.role.permission_codenames()
