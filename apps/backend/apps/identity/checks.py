"""
Vérifications au démarrage (`manage.py runserver`, `check`) : une configuration Clerk
incomplète ne doit pas se manifester seulement par des 401 incompréhensibles.
"""

from django.conf import settings
from django.core.checks import Error, Warning, register


@register("ulb")
def clerk_configuration(app_configs, **kwargs):
    issues = []
    if not settings.CLERK_ISSUER:
        issues.append(Error(
            "CLERK_ISSUER est vide : TOUTES les requêtes authentifiées seront refusées (401).",
            hint="Renseignez dans apps/backend/.env la Frontend API URL de Clerk, "
                 "ex. CLERK_ISSUER=https://xxx.clerk.accounts.dev, puis redémarrez.",
            id="ulb.E001"))
    elif not settings.CLERK_ISSUER.startswith("https://"):
        issues.append(Error("CLERK_ISSUER doit commencer par https://.", id="ulb.E002"))
    if not settings.CLERK_SECRET_KEY:
        issues.append(Warning(
            "CLERK_SECRET_KEY est vide : les nouveaux comptes seront créés sans email ni nom.",
            hint="Renseignez la clé secrète (sk_test_… / sk_live_…) puis lancez "
                 "`python manage.py sync_clerk_profiles`.",
            id="ulb.W001"))
    return issues
