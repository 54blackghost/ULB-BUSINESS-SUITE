# Décisions d'architecture (ADR)

Chaque décision structurante est consignée ici : contexte, décision, conséquences.
On ne modifie pas une ADR acceptée ; on en écrit une nouvelle qui la remplace.

| N° | Décision | Statut |
|---|---|---|
| [001](ADR-001-monolithe-modulaire.md) | Monolithe modulaire Django | Acceptée |
| [002](ADR-002-clerk-authentification.md) | Clerk pour l'identité, Django pour l'autorisation | Acceptée |
| [003](ADR-003-javascript-frontend.md) | JavaScript (et non TypeScript) pour le frontend | Acceptée |
| [004](ADR-004-sans-infrastructure.md) | Pas de Docker / CI / Celery à cette étape | Acceptée (temporaire) |
| [005](ADR-005-rls-differe.md) | PostgreSQL RLS différé, isolation applicative testée | Acceptée (temporaire) |
| [006](ADR-006-outbox.md) | Transactional Outbox pour les événements métier | Acceptée |
| [007](ADR-007-contacts-partages-et-couplage-par-evenements.md) | Contacts partagés, logiciels couplés par événements | Acceptée |
| [008](ADR-008-facturation-immuable.md) | Facturation : documents immuables, numérotation sans trou, montants serveur | Acceptée |
| [009](ADR-009-comptabilite-ecritures-definitives.md) | Comptabilité : écritures définitives, clôture de période, comptabilisation par événements | Acceptée |
| [010](ADR-010-temps-declare-sans-surveillance.md) | ScreenTimeFX : temps déclaré par le collaborateur, aucune surveillance d'écran | Acceptée |
