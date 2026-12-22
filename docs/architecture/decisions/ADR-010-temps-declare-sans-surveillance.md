# ADR-010 — ScreenTimeFX : temps déclaré, sans surveillance des collaborateurs

- **Statut** : Acceptée
- **Date** : 2026-12-23
- **Contexte lié** : [ADR-007](ADR-007-contacts-partages-et-couplage-par-evenements.md) (couplage par événements)

## Contexte

Le cahier des charges décrit ScreenTimeFX comme le logiciel qui « permet au responsable de suivre les
tâches de l'équipe » et « suit le travail des collaborateurs ». Le nom évoque aussi les outils de
surveillance d'écran (captures périodiques, relevé des applications et des sites, détection d'inactivité).

Ces outils posent des problèmes sérieux :

- **juridiques** : la collecte de données sur l'activité des salariés est encadrée (information préalable,
  proportionnalité, finalité, durée de conservation, déclaration à l'autorité de protection des données
  dans de nombreux pays de la zone — Côte d'Ivoire, Sénégal… — comme sous le RGPD) ;
- **de sécurité** : des captures d'écran contiennent des mots de passe, des données clients, des messages
  privés ; les stocker crée une cible de très grande valeur, contraire à notre principe de minimisation ;
- **techniques** : une capture d'écran exige un agent installé sur chaque poste (hors du périmètre
  « web + API » actuel, [ADR-004](ADR-004-sans-infrastructure.md)) ;
- **de produit** : la confiance des équipes est la condition d'adoption d'un outil de suivi.

## Décision

1. **Le temps est déclaré par le collaborateur**, au minuteur (démarrer / arrêter) ou en saisie. Aucune
   capture d'écran, aucun relevé d'activité, d'applications, de sites, de frappes ou d'inactivité.
2. **Le suivi porte sur les tâches** : projets, tableau Kanban, attribution, échéances, estimation vs temps
   passé. C'est ce que le responsable pilote.
3. **L'auteur seul écrit son temps.** Un responsable (`screentimefx.view_all`) consulte les temps de
   l'équipe mais ne peut ni les créer, ni les modifier, ni les supprimer — y compris depuis l'admin Django.
   Un collaborateur voit exactement ce que son responsable voit de lui.
4. **Intégrité** : pas de date future, 24 h maximum par jour (contrôle sous verrou), un seul minuteur en
   cours (contrainte en base), verrouillage des temps au-delà d'une fenêtre paramétrable ; suppressions
   auditées.
5. **Visibilité par projet** : sans `view_all`, on ne voit que ses projets et ses propres temps.
6. Les indicateurs de l'équipe sont présentés comme une **charge** (temps déclaré / semaine de référence),
   pas comme une note de productivité individuelle.

## Conséquences

- ✅ Aucune donnée sensible captée à l'insu des personnes ; conformité facilitée (finalité claire :
  organisation du travail et suivi du temps passé par projet).
- ✅ Fonctionne entièrement dans le navigateur, sans agent à installer.
- ✅ Les temps déclarés sont fiables pour une future facturation au temps passé (`time.logged`).
- ⚠️ Le temps déclaré dépend de la rigueur de chacun ; c'est assumé (la confiance est un choix de produit).
- 🔜 Si un client exige un jour un suivi d'activité automatique, ce sera une décision distincte : agent
  explicite, consentement, information des salariés, données minimales, durée de conservation courte.
