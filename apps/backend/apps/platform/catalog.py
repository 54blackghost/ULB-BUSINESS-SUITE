"""
Rôles et permissions de l'équipe ULB (administration de la plateforme).

Ces rôles sont DISTINCTS des rôles d'organisation (Owner, Admin… d'une entreprise
cliente) : ils donnent accès à la console `/platform`, transverse à tous les tenants.

Source de vérité versionnée avec le code. Pour ajouter un droit : le déclarer dans
PERMISSIONS, l'attribuer dans ROLE_PERMISSIONS, puis l'exiger dans
`required_platform_permissions` d'une vue.

Règle anti-escalade : un membre de l'équipe ne peut accorder, modifier ou retirer
qu'un rôle de rang STRICTEMENT inférieur au sien — sauf le Propriétaire, qui gère tout
(y compris d'autres Propriétaires), dans la limite « jamais zéro Propriétaire actif ».
"""

OWNER = "owner"
ADMIN = "admin"
SUPPORT = "support"

ROLE_LABELS = {OWNER: "Propriétaire", ADMIN: "Administrateur", SUPPORT: "Support"}
RANKS = {OWNER: 100, ADMIN: 80, SUPPORT: 40}

PERMISSIONS: dict[str, str] = {
    "platform.overview.view": "Voir le tableau de bord de la plateforme",
    "platform.organizations.view": "Voir toutes les organisations",
    "platform.organizations.manage": "Suspendre / réactiver une organisation",
    "platform.subscriptions.manage": "Attribuer une offre à une organisation",
    "platform.users.view": "Voir tous les utilisateurs",
    "platform.users.manage": "Désactiver / réactiver un compte utilisateur",
    "platform.staff.view": "Voir l'équipe ULB",
    "platform.staff.manage": "Donner / retirer un accès à la console",
    "platform.audit.view": "Consulter le journal d'audit global",
}

_SUPPORT = {"platform.overview.view", "platform.organizations.view", "platform.users.view"}
_ADMIN = _SUPPORT | {"platform.organizations.manage", "platform.subscriptions.manage", "platform.users.manage",
                     "platform.staff.view", "platform.staff.manage", "platform.audit.view"}

ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    SUPPORT: frozenset(_SUPPORT),
    ADMIN: frozenset(_ADMIN),
    OWNER: frozenset(PERMISSIONS),
}


def permissions_for(role: str) -> frozenset[str]:
    return ROLE_PERMISSIONS.get(role, frozenset())


def can_manage_role(actor_role: str, target_role: str) -> bool:
    if actor_role == OWNER:
        return True
    return RANKS.get(actor_role, 0) > RANKS.get(target_role, 0)
