# TeamBox — boîte de réception partagée

> Toutes les conversations clients de l'équipe au même endroit, avec assignation et suivi.

Code : [apps/backend/apps/teambox](../../apps/backend/apps/teambox) · Interface : [TeamBoxPage.jsx](../../apps/web/src/pages/crm/TeamBoxPage.jsx) · Tests : [test_teambox.py](../../apps/backend/tests/test_teambox.py)

## Fonctionnalités (V1)

- Liste des conversations : compteurs (ouvertes, en attente, non assignées, à moi), recherche,
  filtres statut / assignation, rafraîchissement automatique toutes les 10 s.
- Fil de messages : **réponse**, **note interne** (jamais visible du client), **message reçu**
  (pour consigner un échange arrivé par un canal non encore connecté).
- Assignation : « Prendre » / « Libérer » ; un responsable peut assigner à n'importe quel agent ;
  l'agent assigné reçoit une notification.
- Statuts : ouverte → en attente client → fermée. Un message reçu rouvre une conversation fermée.
- Panneau latéral : coordonnées du contact, opportunités RelanceFX du contact et bouton
  **« Créer une opportunité »** (source `teambox`, rattachée à la conversation).

> **Limite V1 assumée** : aucun message n'est réellement envoyé sur WhatsApp, e-mail ou SMS.
> Les réponses sont **journalisées** (`delivery_status = logged`) et l'interface l'indique. Les
> connecteurs de canaux viendront avec le domaine Intégrations (secrets chiffrés, webhooks signés).

## Modèle

```
Conversation (organisation, contact, canal, objet, statut, assignée à, dernier message,
              aperçu, lead_reference, closed_at)
Message      (conversation, direction inbound|outbound|note, texte, auteur, is_system,
              delivery_status)
```

## Visibilité et droits

| Permission | Effet |
|---|---|
| `teambox.view` | Voir la boîte. **Sans `view_all` : conversations assignées à soi ou non assignées** |
| `teambox.view_all` | Voir toutes les conversations |
| `teambox.reply` | Créer une conversation, écrire, changer le statut, s'assigner / se libérer |
| `teambox.assign` | Assigner à un autre agent |

| Rôle | view | view_all | reply | assign |
|---|---|---|---|---|
| Owner, Admin, Manager | ✔ | ✔ | ✔ | ✔ |
| Sales, Employee | ✔ | — | ✔ | — |
| Marketer | ✔ | — | — | — |

- Répondre à une conversation non assignée vous l'assigne automatiquement.
- On ne peut assigner qu'un membre ayant `teambox.view`.

## Événements

| Événement | Quand |
|---|---|
| `conversation.received` | message entrant (création ou nouveau message) |
| `message.sent` | réponse sortante |
| `conversation.closed` | fermeture |

Réactions : sur `lead.created` avec `source = teambox`, la conversation désignée par
`source_reference` est liée à l'opportunité **seulement si elle appartient à la même organisation**
(un identifiant étranger est ignoré), puis une note système est ajoutée. Sur `lead.converted`, une
note « opportunité gagnée » est ajoutée à la conversation liée.
