# ADR-005 — PostgreSQL Row-Level Security différé

**Date** : 2026-12-22 · **Statut** : Acceptée (temporaire)

## Contexte
La spécification recommande RLS « comme couche supplémentaire, après définition rigoureuse du contexte de connexion ». Aucun PostgreSQL n'est disponible pour développer et **tester** cette couche ; une RLS non testée donnerait une fausse impression de sécurité (et peut casser des requêtes inter-organisations légitimes comme « mes organisations »).

## Décision
Isolation applicative stricte et testée dès maintenant (point d'entrée unique `OrganizationPermission`, filtrage systématique, tests d'intrusion sur chaque route). RLS ajoutée dès que PostgreSQL est en place.

## Plan de mise en œuvre de la RLS
1. Rôle PostgreSQL applicatif non propriétaire des tables, sans `BYPASSRLS`.
2. Dans `OrganizationPermission`, après vérification de l'adhésion : `SELECT set_config('app.current_organization_id', %s, true)` (portée transaction, compatible `ATOMIC_REQUESTS`).
3. Migration activant `ENABLE` + `FORCE ROW LEVEL SECURITY` sur les tables à `organization_id`, politique `USING (organization_id = current_setting('app.current_organization_id', true)::uuid)`.
4. Rôle distinct (ou politique dédiée) pour les requêtes légitimement transverses (liste de mes adhésions, webhooks, worker outbox).
5. Rejouer toute la suite de tests sur PostgreSQL + tests spécifiques qui contournent volontairement le filtre applicatif.
