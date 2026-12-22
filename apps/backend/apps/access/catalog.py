"""
Catalogue officiel des permissions et des rôles système de ULB Core.

C'est la SOURCE DE VÉRITÉ versionnée avec le code. La commande
`python manage.py bootstrap_core` la synchronise en base (idempotent).

Pour ajouter une permission : l'ajouter ici, l'attribuer aux rôles concernés,
relancer bootstrap_core, puis l'utiliser dans `required_permissions` d'une vue.
"""

PERMISSIONS: list[tuple[str, str, str]] = [
    # (codename, libellé, module)
    ("organization.view", "Voir l'organisation", "core"),
    ("organization.update", "Modifier l'organisation", "core"),
    ("organization.delete", "Désactiver l'organisation", "core"),
    ("members.view", "Voir les membres", "core"),
    ("members.invite", "Inviter des membres", "core"),
    ("members.update", "Modifier le rôle des membres", "core"),
    ("members.remove", "Retirer des membres", "core"),
    ("roles.view", "Voir les rôles", "core"),
    ("roles.manage", "Créer et modifier les rôles personnalisés", "core"),
    ("modules.view", "Voir les logiciels", "core"),
    ("modules.activate", "Activer / désactiver les logiciels", "core"),
    ("subscriptions.view", "Voir l'abonnement", "core"),
    ("subscriptions.manage", "Gérer l'abonnement", "core"),
    ("billing.view", "Voir les factures ULB", "core"),
    ("billing.manage", "Gérer les paiements ULB", "core"),
    ("audit.view", "Consulter le journal d'audit", "core"),
    ("integrations.view", "Voir les intégrations", "core"),
    ("integrations.manage", "Gérer les intégrations", "core"),
    # Répertoire de contacts partagé (utilisé par RelanceFX, TeamBox, puis BillFX, SendFX…)
    ("contacts.view", "Voir les contacts", "contacts"),
    ("contacts.manage", "Créer, modifier et archiver les contacts", "contacts"),
    # RelanceFX (CRM)
    ("relancefx.view", "Accéder à RelanceFX (ses propres opportunités)", "relancefx"),
    ("relancefx.view_all", "Voir toutes les opportunités de l'équipe", "relancefx"),
    ("relancefx.manage", "Créer et faire avancer les opportunités et relances", "relancefx"),
    ("relancefx.pipeline", "Configurer les étapes du pipeline", "relancefx"),
    # TeamBox (communication)
    ("teambox.view", "Accéder à TeamBox (conversations assignées ou libres)", "teambox"),
    ("teambox.view_all", "Voir toutes les conversations", "teambox"),
    ("teambox.reply", "Répondre et gérer les conversations", "teambox"),
    ("teambox.assign", "Assigner des conversations à d'autres membres", "teambox"),
    # BillFX (facturation)
    ("billfx.view", "Accéder à BillFX (ses propres devis et factures)", "billfx"),
    ("billfx.view_all", "Voir tous les devis, factures et paiements", "billfx"),
    ("billfx.manage", "Créer des devis et factures, gérer le catalogue", "billfx"),
    ("billfx.payments", "Enregistrer et annuler des paiements", "billfx"),
    ("billfx.cancel", "Annuler une facture émise (avoir)", "billfx"),
    ("billfx.settings", "Configurer la facturation (numérotation, mentions légales)", "billfx"),
    # CountFX (comptabilité) — commune à l'organisation, pas de visibilité « mes écritures »
    ("countfx.view", "Consulter la comptabilité (écritures, balance, grand livre, résultat)", "countfx"),
    ("countfx.manage", "Saisir et valider des écritures et des dépenses", "countfx"),
    ("countfx.reverse", "Contre-passer une écriture validée", "countfx"),
    ("countfx.export", "Exporter les écritures (CSV)", "countfx"),
    ("countfx.settings", "Plan comptable, compte de ventes et clôture de période", "countfx"),
    # ScreenTimeFX (tâches et temps) — temps déclarés uniquement, jamais de surveillance (ADR-010)
    ("screentimefx.view", "Accéder à ScreenTimeFX (ses projets, ses tâches, ses temps)", "screentimefx"),
    ("screentimefx.work", "Créer et faire avancer des tâches, déclarer son temps", "screentimefx"),
    ("screentimefx.manage", "Gérer les projets, les membres et l'attribution des tâches", "screentimefx"),
    ("screentimefx.view_all", "Voir tous les projets et les temps de toute l'équipe", "screentimefx"),
    ("screentimefx.export", "Exporter les temps (CSV)", "screentimefx"),
]

ALL = [p[0] for p in PERMISSIONS]

_BASE = ["organization.view", "modules.view"]
_CRM_FULL = ["contacts.view", "contacts.manage", "relancefx.view", "relancefx.view_all", "relancefx.manage",
             "relancefx.pipeline", "teambox.view", "teambox.view_all", "teambox.reply", "teambox.assign"]
_BILLING_FULL = ["billfx.view", "billfx.view_all", "billfx.manage", "billfx.payments", "billfx.cancel",
                 "billfx.settings"]
_ACCOUNTING_FULL = ["countfx.view", "countfx.manage", "countfx.reverse", "countfx.export", "countfx.settings"]
_WORK = ["screentimefx.view", "screentimefx.work"]  # tout collaborateur : ses tâches et son temps
_WORK_LEAD = _WORK + ["screentimefx.manage", "screentimefx.view_all", "screentimefx.export"]

SYSTEM_ROLES: list[dict] = [
    {"slug": "owner", "name": "Owner", "rank": 100, "description": "Contrôle total de l'organisation.",
     "permissions": ALL},
    {"slug": "admin", "name": "Admin", "rank": 90, "description": "Gestion complète de l'entreprise.",
     "permissions": [p for p in ALL if p != "organization.delete"]},
    {"slug": "manager", "name": "Manager", "rank": 70, "description": "Gestion des équipes.",
     "permissions": _BASE + ["members.view", "members.invite", "roles.view", "subscriptions.view", "audit.view",
                             "integrations.view"] + _CRM_FULL
                   + ["billfx.view", "billfx.view_all", "billfx.manage", "countfx.view"] + _WORK_LEAD},
    {"slug": "accountant", "name": "Accountant", "rank": 50, "description": "Accès financier.",
     "permissions": _BASE + ["members.view", "subscriptions.view", "billing.view", "billing.manage",
                             "contacts.view", "contacts.manage"] + _BILLING_FULL + _ACCOUNTING_FULL
                   + _WORK + ["screentimefx.view_all", "screentimefx.export"]},
    {"slug": "marketer", "name": "Marketer", "rank": 40, "description": "Accès marketing.",
     "permissions": _BASE + ["members.view", "integrations.view", "contacts.view", "relancefx.view",
                             "relancefx.view_all", "teambox.view"] + _WORK},
    # Un commercial voit SES opportunités, pas celles de ses collègues ni la comptabilité.
    {"slug": "sales", "name": "Sales", "rank": 40, "description": "Accès commercial.",
     "permissions": _BASE + ["members.view", "contacts.view", "contacts.manage", "relancefx.view",
                             "relancefx.manage", "teambox.view", "teambox.reply", "billfx.view", "billfx.manage"]
                   + _WORK},
    {"slug": "employee", "name": "Employee", "rank": 10, "description": "Accès limité.",
     "permissions": _BASE + ["teambox.view", "teambox.reply"] + _WORK},
]

OWNER_ROLE_SLUG = "owner"
