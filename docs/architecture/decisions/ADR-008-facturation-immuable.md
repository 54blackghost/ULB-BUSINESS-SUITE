# ADR-008 — Facturation : documents immuables, numérotation sans trou, montants calculés par le serveur

**Date** : 2026-12-22 · **Statut** : Acceptée

## Contexte
BillFX produit des pièces comptables pour nos clients (PME d'Afrique francophone, droit OHADA et règles
fiscales nationales). Partout, une facture émise doit rester inaltérable et les factures doivent être
numérotées de façon continue. Une erreur ou une fraude sur un montant a des conséquences fiscales pour
le client. Le projet n'a, à ce stade, ni stockage de fichiers ni service d'envoi d'e-mails (ADR-004).

## Décision
1. **Immuabilité** : seul un brouillon est modifiable ou supprimable. Une facture émise s'annule
   uniquement par un **avoir** du même montant, lié et motivé ; un paiement ne se supprime jamais, il
   s'annule avec motif. Ces règles s'appliquent aussi dans l'admin Django.
2. **Numérotation** : factures et avoirs reçoivent leur numéro **à l'émission**, depuis une table de
   séquences verrouillée (`SELECT … FOR UPDATE`) dans la transaction d'émission ; un échec annule
   l'incrément. Une contrainte unique protège contre tout doublon. La date d'émission est fixée par le
   serveur (pas d'antidatage). Les devis, sans obligation de continuité, sont numérotés à la création.
3. **Montants** : calculés exclusivement côté serveur en `Decimal`, arrondi au demi supérieur par ligne,
   à la précision de la devise (unité pour le franc CFA). Les API d'écriture n'acceptent aucun montant,
   statut ou numéro. L'interface affiche un aperçu calculé avec les mêmes règles (BigInt), non transmis.
4. **Instantanés** : coordonnées client et vendeur figées à l'envoi / l'émission.
5. **PDF** : produit par le navigateur à partir d'une page imprimable dédiée, sans dépendance serveur.
6. **Couplage** : BillFX réagit à `lead.converted` (devis brouillon, jamais envoyé automatiquement) et
   publie `payment.confirmed` pour CountFX, selon ADR-007.

## Conséquences
- Corriger une facture émise demande deux opérations (avoir + nouvelle facture) : c'est voulu.
- Pas de PDF archivé côté serveur : la valeur probante repose sur les données immuables en base et le
  journal d'audit. Une génération et un archivage serveur (WeasyPrint/ReportLab + stockage objet)
  pourront être ajoutés sans changer le modèle.
- Les exigences propres à chaque pays (facture normalisée, mentions obligatoires, e-invoicing) devront
  être traitées par une analyse pays par pays avant la commercialisation.
- Sur SQLite (développement), `SELECT FOR UPDATE` est sans effet ; la garantie de concurrence vaut sur
  PostgreSQL, la cible de production.
