# RelanceFX — CRM

> Suivre chaque prospect, relancer au bon moment, mesurer la conversion.

Code : [apps/backend/apps/relancefx](../../apps/backend/apps/relancefx) · Interface : [RelanceFXPages.jsx](../../apps/web/src/pages/crm/RelanceFXPages.jsx) · Tests : [test_relancefx.py](../../apps/backend/tests/test_relancefx.py)

## Fonctionnalités (V1)

| Écran | Route web | Contenu |
|---|---|---|
| Pipeline | `/apps/relancefx` | Indicateurs (en cours, gagnées du mois, conversion 90 j, mes relances) + Kanban glisser-déposer. Les opportunités closes restent visibles 30 jours |
| Opportunités | `/apps/relancefx/leads` | Recherche, filtre statut, « mes opportunités », pagination |
| Fiche | `/apps/relancefx/leads/:id` | Étapes cliquables, Gagnée / Perdue (motif), modification, historique + notes, relances |
| Relances | `/apps/relancefx/followups` | À faire / en retard / aujourd'hui / à venir / terminées ; « toute l'équipe » pour les responsables |
| Paramètres | `/apps/relancefx/settings` | Étapes : renommer, probabilité, ordre, ajout, suppression |

## Modèle

```
PipelineStage (organisation, nom, kind open|won|lost, position, probabilité)
Lead          (organisation, contact, étape, statut, montant, devise, responsable,
               source, source_reference, clôture prévue, won_at / lost_at / lost_reason)
FollowUp      (lead, type, objet, échéance, assignée à, notes, done_at)
LeadActivity  (lead, kind, texte, métadonnées, auteur)  — historique en ajout seul
```

- Pipeline par défaut créé à l'activation du logiciel (événement `module.activated`) :
  Nouveau → Contacté → Qualifié → Proposition → Négociation → Gagné → Perdu.
- Le **statut** d'une opportunité découle du type de son étape : la déplacer vers l'étape « Gagné »
  la marque gagnée (`won_at`), etc. Il est impossible de modifier le statut directement.
- Garde-fous : au moins une étape de chaque type `won` et `lost` ; 20 étapes max ; une étape
  contenant des opportunités ne peut pas être supprimée.
- **Quota par offre** : `PlanModule.limits.max_leads` (Starter : 100 opportunités). La création
  verrouille la ligne de l'organisation pour que le quota ne puisse pas être dépassé par des requêtes
  simultanées → `409 quota_reached`.

## Visibilité et droits

| Permission | Effet |
|---|---|
| `relancefx.view` | Voir le pipeline. **Sans `view_all` : uniquement ses propres opportunités et relances** |
| `relancefx.view_all` | Voir toutes les opportunités ; assigner à un collègue ; supprimer une opportunité |
| `relancefx.manage` | Créer / modifier / déplacer, notes, relances |
| `relancefx.pipeline` | Configurer les étapes |

| Rôle | view | view_all | manage | pipeline |
|---|---|---|---|---|
| Owner, Admin, Manager | ✔ | ✔ | ✔ | ✔ |
| Sales | ✔ | — | ✔ | — |
| Marketer | ✔ | ✔ (lecture) | — | — |

- Un commercial ne peut créer ou réassigner une opportunité qu'à **lui-même** (`403 assign_forbidden`).
- Le responsable désigné doit être membre actif **et** avoir `relancefx.view`
  (`assignee_invalid` / `assignee_no_access`).
- Une opportunité d'un collègue renvoie **404** (et non 403) à qui n'a pas `view_all`.

## Événements

| Événement | Quand | Consommateurs actuels |
|---|---|---|
| `lead.created` | création (payload : lead, contact, source, source_reference) | TeamBox : lie la conversation d'origine |
| `lead.stage_changed` | changement d'étape | — |
| `lead.converted` | passage en « Gagné » | TeamBox (note) · futur BillFX (devis/facture) |
| `lead.lost` | passage en « Perdu » | — |

Chaque déplacement, gain, perte, note, réassignation et relance terminée alimente l'historique
(`LeadActivity`). Les suppressions et changements du pipeline sont inscrits au journal d'audit.
