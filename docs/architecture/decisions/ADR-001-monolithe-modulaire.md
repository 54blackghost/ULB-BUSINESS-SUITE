# ADR-001 — Monolithe modulaire Django

**Date** : 2026-12-22 · **Statut** : Acceptée

## Contexte
Sept logiciels doivent partager identités, organisations, permissions et abonnements. Sept backends indépendants multiplieraient coûts, latence inter-services, incohérences et maintenance pour une petite équipe.

## Décision
Un seul backend Django, découpé en domaines (`apps/backend/apps/*`) avec frontières strictes : chaque domaine a ses modèles, services, API ; communication par services publics ou événements.

## Conséquences
- Transactions ACID entre domaines, déploiement unique, tests simples.
- Discipline nécessaire : pas d'import des modèles d'un autre domaine pour les modifier.
- Un domaine pourra être extrait en service indépendant si son volume le justifie (les événements facilitent cette extraction).
