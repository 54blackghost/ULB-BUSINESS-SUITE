# ADR-004 — Pas de Docker, CI/CD ni Celery à cette étape

**Date** : 2026-12-22 · **Statut** : Acceptée (temporaire)

## Contexte
Demande explicite : se concentrer sur un frontend et un backend qui communiquent bien, avec une sécurité forte. Le poste de développement n'a ni PostgreSQL ni Redis installés.

## Décision
- Lancement local par `python manage.py runserver` et `pnpm dev`.
- SQLite toléré en développement local uniquement ; `config/settings/prod.py` exige PostgreSQL.
- Pas de Celery : les événements sont traités par `python manage.py process_outbox` (ou automatiquement après commit en dev). Redis optionnel (cache / rate limiting).

## Conséquences
- Le code est déjà prêt pour PostgreSQL, Redis et un worker : les brancher ne demande que de la configuration.
- À réintroduire avant la bêta : Docker Compose (reproductibilité), GitHub Actions (lint, tests, audit de dépendances), Celery ou worker supervisé.
