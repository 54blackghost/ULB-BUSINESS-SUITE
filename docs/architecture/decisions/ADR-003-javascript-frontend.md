# ADR-003 — JavaScript pour le frontend

**Date** : 2026-12-22 · **Statut** : Acceptée

## Contexte
La spécification mentionne « React + JavaScript + Vite + TailwindCss » (version la plus récente du document) mais aussi « React + TypeScript » (Sprint 0, cahier des charges d'octobre).

## Décision
JavaScript, conformément au choix le plus récent. Compensations : validation stricte et systématique côté serveur (seule barrière qui compte), ESLint avec règles React et anti-XSS, catalogue d'endpoints unique, JSDoc sur les modules sensibles.

## Conséquences
- Moins de garanties à la compilation. Si l'équipe grandit ou que le package partagé `api-client` voit le jour, réévaluer TypeScript (migration progressive possible fichier par fichier, Vite le supporte nativement).
