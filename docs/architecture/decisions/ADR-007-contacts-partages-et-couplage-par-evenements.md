# ADR-007 — Contacts partagés et couplage des logiciels par événements

**Date** : 2026-12-22 · **Statut** : Acceptée

## Contexte
RelanceFX et TeamBox manipulent les mêmes clients. Dupliquer un carnet d'adresses par logiciel
créerait des doublons et des incohérences ; à l'inverse, des imports croisés de modèles entre
logiciels rendraient impossible leur activation indépendante (un client peut n'acheter que TeamBox).

## Décision
1. Un domaine **`contacts`** fait partie du socle partagé. Il est accessible dès qu'au moins un
   logiciel qui l'utilise est actif (`required_module = ("relancefx", "teambox")`).
2. Les logiciels ne se référencent **jamais par clé étrangère** : `Lead.source_reference` et
   `Conversation.lead_reference` sont de simples UUID. Chaque domaine ne lit que ses propres tables.
3. Les réactions inter-logiciels passent par l'**Outbox** (`lead.created`, `lead.converted`…). Le
   handler consommateur revérifie que la ressource référencée appartient à la **même organisation**.
4. L'accès à un logiciel est contrôlé par `OrganizationPermission.required_module`
   (activé **et** couvert par l'abonnement), en plus des permissions RBAC.

## Conséquences
- Désactiver un logiciel ne casse pas les autres ; ses données restent intactes et redeviennent
  visibles à la réactivation.
- Une référence peut pointer vers une ressource supprimée : l'interface la traite comme absente.
- Les futurs logiciels (BillFX, SendFX…) réutilisent `contacts` et s'abonnent aux événements
  existants sans modifier RelanceFX ni TeamBox.
