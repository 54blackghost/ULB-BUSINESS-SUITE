# ADR-002 — Clerk pour l'identité, Django pour l'autorisation

**Date** : 2026-12-22 · **Statut** : Acceptée

## Contexte
Inscription, Google, MFA, vérification email, réinitialisation, sessions : coûteux et risqués à développer soi-même.

## Décision
- Clerk = **authentification** (qui êtes-vous ?). Tokens de session RS256 courts.
- Django = **autorisation** (avez-vous le droit ?) : organisations, rôles, permissions, abonnements. Les Organisations Clerk ne sont **pas** utilisées : le modèle multi-tenant reste maîtrisé par ULB Core.
- Liaison par `clerk_user_id` (immuable), jamais par l'email.
- Synchronisation : webhook signé + provisioning à la première requête.

## Conséquences
- Dépendance à un fournisseur (réversible : seul `apps/identity` connaît Clerk).
- Chaque requête est vérifiée localement (JWKS en cache) : pas d'appel réseau à Clerk par requête.
- Coût Clerk à surveiller selon le nombre d'utilisateurs actifs.
