# BillFX — Facturation

> Devis, factures, avoirs et encaissements, avec une numérotation légale et des montants infalsifiables.

Code : [apps/backend/apps/billfx](../../apps/backend/apps/billfx) · Interface : [BillFXPages.jsx](../../apps/web/src/pages/billfx/BillFXPages.jsx), [DocumentPrintPage.jsx](../../apps/web/src/pages/billfx/DocumentPrintPage.jsx) · Tests : [test_billfx.py](../../apps/backend/tests/test_billfx.py), [billing.test.js](../../apps/web/src/lib/billing.test.js) · Décision : [ADR-008](../architecture/decisions/ADR-008-facturation-immuable.md)

> Les factures de BillFX sont celles que **nos clients** émettent à **leurs** clients. Elles n'ont rien à voir
> avec les factures d'abonnement émises par ULB (`subscriptions.Invoice`, écran « Abonnement »).

## Fonctionnalités (V1)

| Écran | Route web | Contenu |
|---|---|---|
| Tableau de bord | `/apps/billfx` | À encaisser, en retard, facturé et encaissé ce mois, devis en attente ; factures en retard ; derniers documents |
| Devis | `/apps/billfx/quotes` | Recherche (numéro, client), filtre statut, « mes documents » |
| Factures | `/apps/billfx/invoices` | Factures **et avoirs** ; filtre « en retard » ; reste dû |
| Création | `/apps/billfx/new/quote` · `/new/invoice` | Client, dates, lignes (article du catalogue ou saisie libre, quantité, unité, prix, remise, TVA), aperçu des totaux, notes, conditions. Pré-remplissage `?contact=<id>&lead=<id>` |
| Fiche | `/apps/billfx/documents/:id` | Actions selon le statut, lignes, récapitulatif TVA, coordonnées, documents liés, paiements |
| Modification | `/apps/billfx/documents/:id/edit` | **Brouillons uniquement** |
| Impression / PDF | `/apps/billfx/documents/:id/print` | Mise en page A4, hors navigation, « Enregistrer en PDF » du navigateur |
| Paiements | `/apps/billfx/payments` | Tous les encaissements, filtre moyen, paiements annulés |
| Articles | `/apps/billfx/products` | Catalogue : nom, unité, prix HT, TVA, archivage |
| Paramètres | `/apps/billfx/settings` | Préfixes, TVA par défaut, délai de paiement, validité des devis, mentions légales (RCCM, n° contribuable, banque / Mobile Money, pied de page) |

Les documents liés apparaissent aussi sur la **fiche contact** et sur la **fiche opportunité RelanceFX**,
avec un bouton « Devis » pré-rempli.

## Cycle de vie

```
Devis    draft ──send──▶ sent ──accept──▶ accepted ──convert──▶ (facture brouillon)
           │               └──decline──▶ declined
           └──accept / decline / convert directement possibles
Facture  draft ──issue──▶ issued ──paiement──▶ partially_paid ──paiement──▶ paid
                            └──cancel (sans paiement)──▶ cancelled  +  Avoir (issued)
```

| Règle | Détail | Code d'erreur |
|---|---|---|
| Seul un brouillon se modifie ou se supprime | Une facture émise est **immuable**, y compris dans l'admin Django | `409 document_locked` |
| Annulation = avoir | Une facture émise s'annule en émettant un avoir du même montant, lié à la facture, avec motif | — |
| Pas d'annulation avec encaissement | Annuler d'abord les paiements | `409 invoice_has_payments` |
| Conversion unique | Un devis ne produit qu'une facture ; un devis refusé ne se facture pas | `409 quote_already_converted`, `409 invalid_status` |
| Actions typées | `issue` sur un devis, `send` sur une facture… sont refusés | `400 invalid_document_kind` |
| Document non vide | Au moins une ligne ; une facture doit avoir un total positif | `400 document_empty`, `400 invoice_amount_invalid` |
| Dates cohérentes | Validité ≥ date du devis ; échéance ≥ date d'émission | `400 invalid_dates` |
| Statuts calculés | « En retard » (facture ouverte, échéance dépassée) et « Expiré » (devis envoyé, validité dépassée) sont calculés à la lecture (`is_overdue`, `is_expired`), jamais stockés | — |

## Numérotation

Format `PRÉFIXE-ANNÉE-NNNNN` (ex. `FAC-2026-00001`), séquence par **organisation, type et année**.

- **Factures et avoirs** : numéro attribué **à l'émission**, sous verrou (`SELECT … FOR UPDATE` sur
  `DocumentSequence`), dans la **même transaction** que l'émission. Si l'émission échoue (quota, date
  invalide…), l'incrément est annulé avec elle : **aucun trou**, aucun doublon (contrainte unique en base).
- Un brouillon de facture n'a pas de numéro : le supprimer ne crée pas de trou.
- **Devis** : numérotés dès la création (aucune obligation de séquence continue).
- La date d'une facture est **la date du jour à l'émission**, dans le fuseau de l'organisation ; elle ne
  peut pas être choisie (pas d'antidatage).

## Montants

Calculés **uniquement par le serveur** ([money.py](../../apps/backend/apps/billfx/money.py)) ; les sérialiseurs
d'écriture n'ont aucun champ de montant, de statut ou de numéro (tout champ inconnu → `400`).

1. Ligne : `HT = arrondi(quantité × prix × (1 − remise %))`, `TVA = arrondi(HT × taux %)`.
2. Document : sommes des lignes (le total imprimé est toujours la somme des montants imprimés).
3. Arrondi **au demi supérieur**, à la précision de la devise : **à l'unité** pour XOF, XAF, GNF, RWF,
   BIF, DJF, KMF, UGX… ; au centime sinon. Changer la devise d'un brouillon recalcule tout.
4. `Decimal` partout côté serveur ; côté interface, l'aperçu utilise une arithmétique exacte en `BigInt`
   ([billing.js](../../apps/web/src/lib/billing.js)) qui reproduit les mêmes règles (tests croisés).

Le récapitulatif par taux de TVA (`tax_breakdown`) figure sur la fiche et sur la version imprimée.

## Instantanés

À l'envoi d'un devis et à l'émission d'une facture, les coordonnées du **client** (contact) et du
**vendeur** (organisation + mentions légales des paramètres) sont figées dans `customer_snapshot` /
`seller_snapshot`. Modifier ensuite le contact ou l'organisation ne réécrit pas un document déjà
transmis. Un brouillon affiche toujours les données actuelles.

## Paiements

- Montant > 0, **≤ reste à payer**, date ≤ aujourd'hui et ≥ date de la facture ; arrondi à la devise.
- La facture est verrouillée pendant l'enregistrement : deux encaissements simultanés ne peuvent pas
  dépasser le solde.
- Moyens : espèces, **Mobile Money**, virement, carte, chèque, autre ; référence de transaction facultative.
- **Jamais supprimé** : une erreur se corrige par une **annulation motivée** (`void`), le paiement reste
  visible barré et le statut de la facture est recalculé.

## Modèle

```
BillingSettings  (organisation 1-1, préfixes, TVA par défaut, délais, mentions légales)
DocumentSequence (organisation, type, année, dernier numéro)
Product          (organisation, nom, unité, prix HT, TVA, archivé)
Document         (organisation, kind quote|invoice|credit_note, statut, numéro, contact, devise,
                  dates, totaux, amount_paid, instantanés, notes, conditions, source, source_reference,
                  related_document, responsable, horodatages, motif d'annulation)
DocumentLine     (document, position, article?, désignation, quantité, unité, prix, remise, TVA, montants)
Payment          (organisation, facture, montant, moyen, date, référence, enregistré par, annulation)
```

## Visibilité et droits

| Permission | Effet |
|---|---|
| `billfx.view` | Accéder à BillFX. **Sans `view_all` : uniquement ses propres documents** (et leurs paiements) |
| `billfx.view_all` | Voir tous les documents et paiements ; attribuer un document à un collègue |
| `billfx.manage` | Créer / modifier les brouillons, envoyer, convertir, émettre, dupliquer ; gérer le catalogue |
| `billfx.payments` | Enregistrer et annuler des paiements |
| `billfx.cancel` | Annuler une facture émise (avoir) |
| `billfx.settings` | Configurer numérotation, valeurs par défaut et mentions légales |

| Rôle | view | view_all | manage | payments | cancel | settings |
|---|---|---|---|---|---|---|
| Owner, Admin | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ |
| Accountant | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ |
| Manager | ✔ | ✔ | ✔ | — | — | — |
| Sales | ✔ | — | ✔ | — | — | — |
| Marketer, Employee | — | — | — | — | — | — |

Séparation des tâches : un commercial prépare et émet ses factures, mais n'encaisse pas et n'annule pas.
Le rôle **Accountant** reçoit aussi `contacts.manage` (créer la fiche d'un client à facturer).

## Quota par offre

`PlanModule.limits.max_invoices_per_month` — **Starter : 30 factures émises par mois** (Business et Suite :
illimité). Contrôlé à l'émission sous verrou de l'organisation → `409 quota_reached` ; la facture reste en
brouillon et ne consomme aucun numéro.

## Interconnexion

| Sens | Événement | Effet |
|---|---|---|
| RelanceFX → BillFX | `lead.converted` (opportunité gagnée) | **Devis brouillon** créé automatiquement (une ligne : intitulé et montant de l'opportunité), responsable = celui de l'opportunité s'il a accès à BillFX, notification « Devis prêt à envoyer ». Idempotent (un seul devis par opportunité). Ignoré si BillFX n'est pas utilisable. Contact et responsable revérifiés dans l'organisation de l'événement |
| BillFX → (CountFX) | `payment.confirmed` | Émis à chaque encaissement : point d'entrée de la future comptabilité |

Événements publiés : `quote.created`, `quote.sent`, `quote.accepted`, `quote.declined`, `invoice.drafted`,
`invoice.created` (à l'émission), `invoice.paid`, `invoice.cancelled`, `credit_note.issued`,
`payment.confirmed`, `payment.voided`.

## Audit

`billfx.invoice_issued`, `billfx.invoice_cancelled` (motif, n° d'avoir), `billfx.payment_recorded`,
`billfx.payment_voided` (motif), `billfx.draft_deleted`, `billfx.settings_updated`.

## Limites connues (V1)

- **Pas d'envoi par e-mail / WhatsApp** : « Marquer envoyé » trace l'envoi, le document est transmis
  via le PDF. Les connecteurs arriveront avec les Intégrations (comme pour TeamBox).
- **PDF via le navigateur** (pas de génération serveur, pas d'archivage du PDF) — voir ADR-008.
- Pas de lien public de consultation / acceptation de devis par le client final.
- Pas d'avoir partiel, d'acompte, de facture récurrente ni de relance automatique des impayés.
- Statistiques dans la devise par défaut de l'organisation uniquement.
- Conformité fiscale par pays (facture normalisée, e-invoicing, mentions spécifiques) à analyser pays par pays.
