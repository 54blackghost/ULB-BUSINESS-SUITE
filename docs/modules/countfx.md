# CountFX — Comptabilité

> Une comptabilité en partie double tenue presque toute seule : les factures et paiements BillFX
> sont passés automatiquement, les dépenses se saisissent en une ligne, et les écritures validées
> sont définitives.

Code : [apps/backend/apps/countfx](../../apps/backend/apps/countfx) · Interface : [CountFXPages.jsx](../../apps/web/src/pages/countfx/CountFXPages.jsx) · Tests : [test_countfx.py](../../apps/backend/tests/test_countfx.py), [accounting.test.js](../../apps/web/src/lib/accounting.test.js) · Décision : [ADR-009](../architecture/decisions/ADR-009-comptabilite-ecritures-definitives.md)

> **À faire valider par un expert-comptable.** Le plan comptable fourni est un **SYSCOHADA simplifié**
> (les comptes utiles à une TPE/PME de services). CountFX produit des états indicatifs (balance,
> grand livre, compte de résultat) et un export pour le cabinet comptable ; il ne remplace ni les
> écritures d'inventaire ni la liasse fiscale.

## Fonctionnalités (V1)

| Écran | Route web | Contenu |
|---|---|---|
| Tableau de bord | `/apps/countfx` | Résultat du mois et de l'exercice, trésorerie (banque, caisse, Mobile Money), TVA à reverser (estimation), créances clients, dettes fournisseurs, brouillons, opérations BillFX à traiter, rattrapage BillFX |
| Écritures | `/apps/countfx/entries` | Recherche (libellé, pièce, référence), filtres journal / statut / origine / période |
| Saisie | `/apps/countfx/entries/new` · `/:id/edit` | Journal, date, libellé, référence, lignes débit/crédit avec **indicateur d'équilibre** (BigInt, au centime) ; brouillons uniquement en modification |
| Fiche écriture | `/apps/countfx/entries/:id` | Lignes, auteur et validateur, valider / supprimer (brouillon), **contre-passer** (validée) |
| Dépense | `/apps/countfx/expenses/new` | Nature (compte de charge ou d'immobilisation), montant HT, TVA déductible, règlement (espèces, Mobile Money, virement… ou **non payée**) : écriture validée immédiatement |
| Grand livre | `/apps/countfx/ledger?account=<id>` | Solde d'ouverture, mouvements, solde progressif, solde de clôture (2 000 lignes max, sinon `truncated`) |
| Balance | `/apps/countfx/trial-balance` | Mouvements et soldes par compte, contrôle d'équilibre |
| Résultat | `/apps/countfx/income-statement` | Produits (classe 7), charges (classe 6), bénéfice ou perte |
| Plan comptable | `/apps/countfx/accounts` | Comptes par classe, création, renommage, désactivation ; journaux (lecture seule) |
| Paramètres | `/apps/countfx/settings` | Date de clôture, mois de début d'exercice, compte de ventes ; **export CSV** |

## Plan comptable et journaux par défaut

Créés à l'activation (`ensure_setup`, idempotent) — voir [chart.py](../../apps/backend/apps/countfx/chart.py).

| Compte | Usage automatique |
|---|---|
| 411 Clients | Factures (débit), paiements (crédit) |
| 401 Fournisseurs | Dépenses non payées |
| 4431 TVA facturée | TVA des factures BillFX |
| 4452 TVA récupérable | TVA des dépenses |
| 521 Banque · 552 Mobile Money · 571 Caisse | Trésorerie |
| 706 Prestations de services | Compte de ventes par défaut (modifiable : tout compte actif de classe 7) |

| Journal | Type | Contrepartie |
|---|---|---|
| VT Ventes | ventes | — |
| AC Achats | achats | — |
| BQ Banque | trésorerie | 521 (virement, carte, chèque, autre) |
| CA Caisse | trésorerie | 571 (espèces) |
| MM Mobile Money | trésorerie | 552 |
| OD Opérations diverses | général | — |

Les comptes indispensables aux automatismes (et le compte de ventes configuré) ne peuvent pas être
désactivés (`409 account_required`). Un compte n'est jamais supprimé : désactivé, il garde son historique
mais ne peut plus recevoir d'écriture (`account_inactive` à la validation).

## Écritures

```
brouillon ──(valider : équilibre, comptes actifs, période ouverte)──▶ validée ──(contre-passer)──▶ + écriture inverse
    │                                                                    (définitive)
    └── modifier / supprimer (aucun numéro consommé)
```

- **Numérotation** `JOURNAL-ANNÉE-00001` attribuée **à la validation**, sous verrou, sans trou (même
  principe que BillFX). Un brouillon supprimé ne consomme aucun numéro.
- **Validation** : au moins deux lignes non nulles, débit = crédit > 0 (`entry_empty`,
  `entry_unbalanced` avec le détail des totaux), chaque ligne d'un seul côté et positive (contraintes
  en base : `countfx_line_positive`, `countfx_line_one_side`).
- **Correction** : une écriture validée n'est ni modifiable ni supprimable (`409 entry_locked`), y compris
  dans l'admin Django. On la **contre-passe** (`countfx.reverse`) : une écriture inverse validée, datée au
  plus tôt du jour de l'originale, reliée à celle-ci. Une écriture ne se contre-passe qu'une fois ; une
  contre-passation ne se contre-passe pas (`already_reversed`).
- Les écritures **issues de BillFX** ne se contre-passent pas à la main (`entry_managed_by_billfx`) : on
  corrige dans BillFX (avoir, annulation de paiement), ce qui génère l'écriture correctrice.

## Dépenses (saisie simplifiée)

| Règlement | Écriture validée |
|---|---|
| Payée (espèces, Mobile Money, virement…) | journal de trésorerie : D charge (HT) + D 4452 (TVA) / C trésorerie (TTC) |
| Non payée | journal AC : D charge (HT) + D 4452 (TVA) / C 401 (TTC) |

Seuls les comptes de classe 6 (charges) et 2 (immobilisations) sont acceptés (`account_invalid`) ; date
future refusée. Publie `expense.recorded`.

## Comptabilisation automatique des opérations BillFX

CountFX s'abonne aux événements BillFX ([ADR-007](../architecture/decisions/ADR-007-contacts-partages-et-couplage-par-evenements.md)) :

| Événement | Écriture (journal) |
|---|---|
| `invoice.created` | VT : D 411 (TTC) / C compte de ventes (HT) / C 4431 (TVA) |
| `credit_note.issued` | VT : écriture inverse de la facture |
| `payment.confirmed` | CA / MM / BQ selon le moyen : D trésorerie / C 411 |
| `payment.voided` | contre-passation de l'écriture du paiement |

Garanties :

- **Idempotence** : chaque écriture porte sa source (`source_type`, `source_reference`, unique en base) ;
  un événement rejoué ne crée rien (`skipped`).
- **Rien n'est inventé** : une devise différente de celle de l'organisation, des montants incohérents
  (HT + TVA ≠ TTC) ou un paiement annulé dont l'écriture d'origine est introuvable sont **mis de côté**
  (« Opérations BillFX non comptabilisées » sur le tableau de bord) au lieu d'être passés. L'utilisateur
  saisit l'écriture en OD puis marque l'opération comme traitée.
- Les identifiants reçus sont revérifiés dans l'organisation de l'événement.
- **Période clôturée** : une opération BillFX datée dans une période close est passée au **premier jour
  ouvert** (la clôture n'est jamais contournée, et l'opération n'est pas perdue).
- Sans CountFX actif, aucune écriture n'est créée. À l'**activation** de CountFX (`module.activated`),
  l'historique BillFX de l'organisation est rattrapé ; le bouton « Rattraper l'historique BillFX »
  (`countfx.manage`, limité à 10/heure, audité) relance ce rattrapage sans risque de doublon.

## Clôture de période

`lock_date` (paramètres, `countfx.settings`) : aucune écriture ne peut être créée, modifiée, validée ou
contre-passée à cette date ou avant (`409 period_locked`).

- Date future refusée (`lock_date_invalid`) ; clôture refusée s'il reste des brouillons dans la période
  (`drafts_in_period`).
- **Rouvrir** une période (reculer ou effacer la date) est réservé au **propriétaire** de l'organisation
  (`403 period_reopen_forbidden`).
- Chaque modification des paramètres est auditée avec la valeur précédente.

## États

- **Balance** : classes 1 à 5 en cumul depuis l'origine jusqu'à la date de fin ; classes 6 à 9 sur la
  période seulement (pas d'écriture de clôture d'exercice en V1). Indicateur `balanced`.
- **Résultat** : produits (7) − charges (6) sur la période.
- **Période par défaut** : de l'ouverture de l'exercice en cours (mois paramétré) à aujourd'hui ;
  période maximale 10 ans (`invalid_dates`).
- Seules les écritures **validées** entrent dans les états.

## Export CSV

`GET exports/entries.csv?from=&to=` (`countfx.export`, 30/heure, **audité** `countfx.exported`) :
écritures validées, séparateur `;`, virgule décimale, BOM UTF-8 (ouverture directe dans Excel), colonnes
proches du FEC (JournalCode, JournalLib, EcritureNum, EcritureDate, CompteNum, CompteLib, PieceRef, EcritureLib,
Debit, Credit, ValidDate). Les cellules commençant par `= + - @` ou une tabulation sont préfixées d'une
apostrophe (**anti-injection de formules**). Côté interface, le fichier est téléchargé en mémoire avec le
token (`api.download`) : aucune URL contenant un secret.

## Permissions

| Permission | Owner / Admin | Accountant | Manager | Marketer / Sales / Employee |
|---|---|---|---|---|
| `countfx.view` | ✓ | ✓ | ✓ | — |
| `countfx.manage` (saisie, validation, dépenses, rattrapage) | ✓ | ✓ | — | — |
| `countfx.reverse` | ✓ | ✓ | — | — |
| `countfx.export` | ✓ | ✓ | — | — |
| `countfx.settings` (plan comptable, compte de ventes, clôture) | ✓ | ✓ | — | — |

Rouvrir une période clôturée : propriétaire uniquement. CountFX est inclus dans les offres **Business**
et **Suite**.

## Limites connues (V1)

- Mono-devise : les opérations en devise étrangère sont signalées, pas converties.
- Pas d'écritures d'inventaire automatiques (amortissements, stocks, provisions), ni de clôture /
  réouverture d'exercice (report à nouveau) : les comptes de gestion sont simplement bornés à la période.
- Pas de lettrage, de rapprochement bancaire ni d'import de relevés.
- TVA à reverser = estimation (4431 − 4452), sans gestion des régimes ni des déclarations.
- Les dépenses ne gèrent qu'une nature et un taux par saisie (sinon : écriture manuelle).
