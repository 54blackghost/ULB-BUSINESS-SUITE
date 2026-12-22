"""
Amorce les données de référence de ULB Core (idempotent, relançable sans risque) :
permissions, rôles système, catalogue des 7 logiciels FX, offres commerciales.

    python manage.py bootstrap_core
"""

from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.access.services import sync_catalog
from apps.modules_registry.models import Module
from apps.subscriptions.models import Plan, PlanModule

MODULES = [
    # code, nom, accroche, catégorie, icône
    ("adsfx", "AdsFX", "Pilotez vos campagnes publicitaires", "Publicité", "megaphone"),
    ("sendfx", "SendFX", "Campagnes marketing email et SMS", "Marketing", "send"),
    ("teambox", "TeamBox", "Toutes vos conversations client au même endroit", "Communication", "inbox"),
    ("relancefx", "RelanceFX", "Suivez vos prospects jusqu'à la vente", "CRM", "target"),
    ("billfx", "BillFX", "Devis et factures professionnels", "Facturation", "receipt"),
    ("countfx", "CountFX", "Comptabilité simple et conforme", "Comptabilité", "calculator"),
    ("screentimefx", "ScreenTimeFX", "Suivi des tâches et de la productivité", "Productivité", "clock"),
]

PLANS = [
    {"code": "starter", "name": "Starter", "price": Decimal("0"), "trial_days": 0, "sort_order": 1,
     "description": "Pour démarrer gratuitement.", "limits": {"max_users": 3},
     "features": ["3 utilisateurs", "RelanceFX et BillFX", "30 factures par mois", "Support communautaire"],
     "modules": ["relancefx", "billfx"],
     # Quotas par module dans l'offre gratuite (absent = illimité)
     "module_limits": {"relancefx": {"max_leads": 100}, "billfx": {"max_invoices_per_month": 30}}},
    {"code": "business", "name": "Business", "price": Decimal("25000"), "trial_days": 14, "sort_order": 2,
     "description": "Pour les PME en croissance.", "limits": {"max_users": 15},
     "features": ["15 utilisateurs", "5 logiciels", "Support prioritaire", "14 jours d'essai"],
     "modules": ["relancefx", "billfx", "teambox", "sendfx", "countfx"]},
    {"code": "suite", "name": "Suite complète", "price": Decimal("60000"), "trial_days": 14, "sort_order": 3,
     "description": "Toute la suite ULB, sans compromis.", "limits": {"max_users": 50},
     "features": ["50 utilisateurs", "Les 7 logiciels", "Support dédié", "14 jours d'essai"],
     "modules": [m[0] for m in MODULES]},
]


class Command(BaseCommand):
    help = "Amorce permissions, rôles système, logiciels et offres (idempotent)."

    @transaction.atomic
    def handle(self, *args, **options):
        rbac = sync_catalog()
        self.stdout.write(f"RBAC : {rbac['permissions']} permissions, {rbac['roles']} rôles système.")

        for order, (code, name, tagline, category, icon) in enumerate(MODULES, start=1):
            Module.objects.update_or_create(code=code, defaults={
                "name": name, "tagline": tagline, "category": category, "icon": icon, "sort_order": order,
                "description": f"{name} — {tagline}.", "status": Module.Status.BETA, "is_public": True})
        self.stdout.write(f"Logiciels : {len(MODULES)}.")

        for spec in PLANS:
            spec = dict(spec)
            module_codes = spec.pop("modules")
            module_limits = spec.pop("module_limits", {})
            plan, _ = Plan.objects.update_or_create(code=spec.pop("code"), defaults={**spec, "currency": "XOF"})
            wanted = set(Module.objects.filter(code__in=module_codes).values_list("id", flat=True))
            PlanModule.objects.filter(plan=plan).exclude(module_id__in=wanted).delete()
            existing = set(PlanModule.objects.filter(plan=plan).values_list("module_id", flat=True))
            PlanModule.objects.bulk_create([PlanModule(plan=plan, module_id=m) for m in wanted - existing])
            for pm in PlanModule.objects.filter(plan=plan).select_related("module"):
                limits = module_limits.get(pm.module.code, {})
                if pm.limits != limits:
                    pm.limits = limits
                    pm.save(update_fields=["limits"])
        self.stdout.write(f"Offres : {len(PLANS)}.")
        self.stdout.write(self.style.SUCCESS("ULB Core amorcé."))
