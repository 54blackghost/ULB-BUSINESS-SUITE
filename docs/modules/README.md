# Logiciels FX livrés

| Logiciel | Rôle | Documentation |
|---|---|---|
| **Contacts** (socle partagé) | Référentiel clients/prospects commun à RelanceFX, TeamBox, BillFX et aux futurs logiciels | ci-dessous |
| **RelanceFX** | CRM : pipeline, opportunités, relances | [relancefx.md](relancefx.md) |
| **TeamBox** | Boîte de réception partagée multi-canal | [teambox.md](teambox.md) |
| **BillFX** | Facturation : devis, factures, avoirs, paiements, catalogue | [billfx.md](billfx.md) |
| **CountFX** | Comptabilité : écritures, dépenses, trésorerie, balance, grand livre, résultat, export | [countfx.md](countfx.md) |
| **ScreenTimeFX** | Tâches et temps : projets, tableau Kanban, minuteur, feuilles de temps, rapports, export | [screentimefx.md](screentimefx.md) |
| **Console ULB** (administration de la plateforme) | Gestion des organisations, des comptes, des offres et de l'équipe ULB | [platform-console.md](platform-console.md) |

## Règles communes

1. **Logiciel actif obligatoire.** Chaque vue d'un logiciel déclare `required_module`. L'API renvoie
   `403 module_inactive` si le logiciel n'est pas **activé** par l'organisation **et** couvert par un
   **abonnement en cours** (un essai expiré bloque immédiatement l'accès). Voir
   [permissions.py](../../apps/backend/apps/access/permissions.py).
2. **Permission obligatoire** par méthode HTTP (`required_permissions`), comme pour le Core.
3. **Isolation** : toute donnée est filtrée par l'organisation de l'URL ; tout identifiant reçu dans le
   corps d'une requête (contact, étape, responsable, conversation d'origine) est revérifié dans
   l'organisation courante. Un identifiant d'une autre organisation est traité comme inexistant.
4. **Couplage par événements** entre logiciels ([ADR-007](../architecture/decisions/ADR-007-contacts-partages-et-couplage-par-evenements.md)).

## Contacts

Accessible dès que **RelanceFX, TeamBox ou BillFX** est actif.

| Élément | Détail |
|---|---|
| Champs | type (particulier / entreprise), prénom, nom, société, fonction, e-mail, téléphone, WhatsApp, ville, pays (ISO), adresse, origine, étiquettes (20 max), notes, responsable |
| Nom affiché | « Prénom Nom », sinon société, sinon e-mail/téléphone. Au moins un champ identifiant (nom, prénom, société, e-mail, téléphone ou WhatsApp) est exigé (`contact_empty`) |
| Doublons | À la création, même e-mail **ou** même téléphone dans l'organisation → `409 contact_duplicate` avec `details.existing_id`. L'interface propose d'ouvrir l'existant ou de « créer quand même » (`?allow_duplicate=true`) |
| Consentement marketing | `marketing_consent` + horodatage `marketing_consent_at` posé par le serveur (preuve pour les futures campagnes SendFX) |
| Suppression | **Archivage** uniquement (`DELETE` → `is_archived=true`), car les opportunités et conversations gardent leur historique. Action auditée |
| Événements | `contact.created`, `contact.updated` |

| Permission | Owner | Admin | Manager | Sales | Marketer | Accountant | Employee |
|---|---|---|---|---|---|---|---|
| `contacts.view` | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ | — |
| `contacts.manage` | ✔ | ✔ | ✔ | ✔ | — | ✔ | — |
