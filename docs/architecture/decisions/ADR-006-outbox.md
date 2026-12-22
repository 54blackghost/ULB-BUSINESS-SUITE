# ADR-006 — Transactional Outbox

**Date** : 2026-12-22 · **Statut** : Acceptée

## Contexte
L'interconnexion des logiciels (prospect RelanceFX → facture BillFX → écriture CountFX) repose sur des événements. Publier directement vers une file après le commit risque de perdre des événements (crash entre commit et envoi) ; publier avant le commit risque d'émettre des événements pour des données annulées.

## Décision
Table `outbox_events` écrite dans la même transaction que la donnée métier ; un processeur (`process_outbox`, `SELECT … FOR UPDATE SKIP LOCKED`) exécute les handlers avec reprises et backoff. Les webhooks entrants sont dédupliqués (`processed_webhooks`, pattern Inbox).

## Conséquences
- Garantie « au moins une fois » : handlers idempotents obligatoires.
- Le transport pourra évoluer (Celery, Redis Streams…) sans modifier les domaines qui publient.
