# ADR-009 — Comptabilité : écritures définitives, clôture, comptabilisation par événements

- **Statut** : Acceptée
- **Date** : 2026-12-22
- **Contexte lié** : [ADR-006](ADR-006-outbox.md) (Outbox), [ADR-007](ADR-007-contacts-partages-et-couplage-par-evenements.md) (couplage par événements), [ADR-008](ADR-008-facturation-immuable.md) (facturation immuable)

## Contexte

CountFX tient la comptabilité en partie double des organisations. Une comptabilité n'a de valeur que si
elle est **probante** : on doit pouvoir prouver qu'une écriture n'a pas été réécrite après coup, qu'aucune
période arrêtée n'a été modifiée, et que les ventes facturées dans BillFX se retrouvent en comptabilité,
une fois et une seule. Les utilisateurs cibles (TPE/PME, souvent sans comptable interne) ont besoin
d'automatismes, mais une écriture fausse générée automatiquement est pire qu'une écriture absente.

## Décision

1. **Brouillon puis validation.** Une écriture se saisit en brouillon (déséquilibre toléré), puis est
   **validée** par le serveur : au moins deux lignes, débit = crédit > 0, comptes actifs, période ouverte.
   Le numéro `JOURNAL-ANNÉE-NNNNN` est attribué à la validation, sous verrou, sans trou (même mécanisme
   que l'ADR-008).
2. **Écriture validée = définitive.** Ni modification ni suppression, par l'API comme par l'admin Django.
   La seule correction possible est la **contre-passation** (écriture inverse validée, liée à l'originale,
   une seule fois), soumise à une permission distincte (`countfx.reverse`). Les écritures issues de
   BillFX ne se contre-passent pas à la main : on corrige à la source (avoir, annulation de paiement).
3. **Invariants en base** en plus des règles applicatives : montants ≥ 0, une ligne n'a qu'un côté
   (`CheckConstraint`), unicité du numéro par journal, unicité de la source d'une écriture automatique.
4. **Clôture de période** (`lock_date`) : aucune écriture créée, modifiée, validée ou contre-passée à
   cette date ou avant. La clôture exige l'absence de brouillons dans la période ; la **réouverture** est
   réservée au propriétaire ; chaque changement est audité avec sa valeur précédente. Une opération
   automatique tombant dans une période close est passée au premier jour ouvert : la clôture n'est jamais
   contournée et l'opération n'est pas perdue.
5. **Comptabilisation par événements.** CountFX n'importe aucun modèle BillFX : il s'abonne à
   `invoice.created`, `credit_note.issued`, `payment.confirmed` et `payment.voided` (Outbox). Chaque
   écriture porte sa source (`source_type` + `source_reference`, unique) : les rejeux sont sans effet. Le
   même code sert au rattrapage de l'historique à l'activation et au bouton « Rattraper ».
6. **Signaler plutôt qu'inventer.** Une opération que CountFX ne sait pas passer correctement (devise
   étrangère, HT + TVA ≠ TTC, écriture d'origine introuvable) est enregistrée comme
   « non comptabilisée » et présentée à l'utilisateur, au lieu d'être passée avec des montants supposés.
7. **Montants exacts** : `Decimal` côté serveur ; l'indicateur d'équilibre côté interface utilise des
   entiers (BigInt, centimes), jamais de flottants. Le serveur reste seul juge.
8. **Export audité et neutralisé** : l'export CSV est soumis à une permission dédiée, limité en débit,
   audité, et chaque cellule susceptible d'être interprétée comme une formule par un tableur est
   neutralisée.

## Conséquences

- ✅ Piste d'audit fiable : toute correction laisse une trace (écriture inverse + journal d'audit).
- ✅ BillFX et CountFX restent découplés ; désactiver CountFX ne casse pas la facturation, et le
  réactiver rattrape l'historique.
- ✅ Les erreurs de saisie ne peuvent pas corrompre les états : seules les écritures validées, donc
  équilibrées, y entrent.
- ⚠️ Corriger une erreur demande deux écritures (contre-passation + nouvelle saisie) : c'est la pratique
  comptable normale, expliquée dans l'interface.
- ⚠️ Mono-devise en V1 : les opérations en devise étrangère demandent une saisie manuelle.
- ⚠️ Sur SQLite (développement), `select_for_update` est sans effet ; l'absence de trou dans la
  numérotation sous forte concurrence n'est garantie qu'avec PostgreSQL.
- 🔜 Écritures d'inventaire, clôture d'exercice avec report à nouveau, lettrage et rapprochement
  bancaire feront l'objet de décisions ultérieures.
