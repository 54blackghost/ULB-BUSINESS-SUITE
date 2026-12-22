# Guide du développeur backend

## Règles d'or

1. **Logique métier dans `services.py`, jamais dans les vues.** Une vue : valider → contrôler l'accès → appeler un service → sérialiser.
2. **Toute route d'organisation** a la forme `organizations/<uuid:organization_id>/…`, utilise `permission_classes = [OrganizationPermission]` et déclare `required_permissions` pour **chaque** méthode.
3. **Toute requête de données d'entreprise** filtre par `request.organization`. Jamais d'id d'organisation lu dans le corps ou la query string.
4. **Sérialiseurs d'écriture** : hériter de `StrictSerializer` / `StrictModelSerializer`.
5. **Action sensible** → `audit.services.record(...)`. **Fait métier utile à d'autres domaines** → `events.publisher.publish(...)`.
6. **Erreur métier** → lever `DomainError` / `ForbiddenError` / `ConflictError` / `NotFoundError` avec un `code` stable (le frontend le traduit).
7. **Chaque nouvelle route d'organisation est ajoutée à `ORG_ROUTES`** dans `tests/test_tenant_isolation.py`.

## Ajouter un endpoint (exemple)

```python
# apps/organizations/views.py
class TeamStatsView(APIView):
    permission_classes = [OrganizationPermission]
    required_permissions = {"GET": "members.view"}

    @extend_schema(responses={200: dict}, tags=["members"])
    def get(self, request, organization_id):
        count = Membership.objects.filter(organization=request.organization,  # ← toujours
                                          status=Membership.Status.ACTIVE).count()
        return Response({"active_members": count})
```

```python
# apps/organizations/urls.py
path(f"{org}team-stats/", views.TeamStatsView.as_view(), name="team-stats"),
```

```python
# tests/test_tenant_isolation.py
ORG_ROUTES = [..., ("get", "{org}/team-stats/")]
```

## Ajouter une permission

1. L'ajouter à `PERMISSIONS` dans [apps/access/catalog.py](../../apps/backend/apps/access/catalog.py) et aux rôles système concernés.
2. `python manage.py bootstrap_core`.
3. L'utiliser dans `required_permissions`. Ajouter un cas dans `test_role_permission_matrix`.

## Ajouter un logiciel FX comme domaine (ex. BillFX)

```
apps/backend/apps/billfx/
  models.py      # chaque modèle : organization = ForeignKey("organizations.Organization", ...)
  services.py    # vérifier que le module est actif : "billfx" in active_module_codes(org)
  serializers.py, views.py, urls.py, handlers.py, tests/
```

- Enregistrer l'app dans `INSTALLED_APPS` et ses URLs dans `config/urls.py`.
- Ajouter ses permissions (`billfx.invoices.view`, …) au catalogue.
- Toute vue BillFX déclare `required_module = "billfx"` (en plus de `required_permissions`) : `OrganizationPermission` renvoie `403 module_inactive` si le logiciel n'est pas activé ou plus couvert par l'abonnement. Un tuple (`("relancefx", "teambox")`) signifie « l'un des deux suffit ».
- Les données visibles par défaut doivent respecter la règle « mes ressources » si une permission `*.view_all` existe (voir `visible_leads` dans [relancefx/services.py](../../apps/backend/apps/relancefx/services.py)).
- Résoudre tout identifiant reçu via un service qui filtre par organisation (`get_contact`, `resolve_assignee`…), jamais par `Model.objects.get(id=…)`.
- Ajouter les routes du logiciel à `ORG_ROUTES` dans `test_tenant_isolation.py`, et un test « module inactif ⇒ 403 ».
- Exemples complets : `apps/relancefx`, `apps/teambox`, et le contrat front/back dans `tests/test_web_contract.py`.
- Communiquer avec les autres logiciels par événements (`invoice.created`, `payment.confirmed`…), pas par import direct de leurs modèles.

## Tester

```powershell
cd apps\backend
.\.venv\Scripts\python -m pytest              # tous les tests
.\.venv\Scripts\python -m pytest -k invitation # un sous-ensemble
.\.venv\Scripts\ruff check .                   # lint (inclut des règles de sécurité Bandit)
```

Fixtures disponibles ([tests/conftest.py](../../apps/backend/tests/conftest.py)) :

| Fixture | Usage |
|---|---|
| `actor("email")` | Utilisateur + client API authentifié par un **vrai** JWT RS256 |
| `create_org(client, "Nom")` | Crée une organisation via l'API, renvoie son id |
| `add_member(org_id, client, "role")` | Ajoute directement un membre avec un rôle système |
| `make_token(sub, **claims)` | Forge un token (pour tester les rejets) |
| `django_capture_on_commit_callbacks` | Exécute les actions post-commit (emails) |

Pour chaque fonctionnalité, tester au minimum : le cas nominal, le refus pour un rôle insuffisant (403), l'invisibilité pour une autre organisation (404).

## Base de données

- Dev : SQLite par défaut (aucune installation). PostgreSQL recommandé dès qu'il est disponible : renseigner `DATABASE_URL`.
- Toute modification de modèle : `python manage.py makemigrations <app>` puis relire la migration générée avant de la committer.
- Les contraintes d'intégrité critiques sont déclarées dans `Meta.constraints` (la base les garantit, même en cas de bug applicatif ou de requêtes concurrentes).
