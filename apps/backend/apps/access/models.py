"""
RBAC : permissions atomiques, rôles (système ou personnalisés par organisation).

- Une Permission est un droit atomique identifié par un `codename` stable (ex. members.invite).
- Un Role système (organization=NULL, is_system=True) est partagé par toutes les organisations
  et n'est modifiable que par le code (catalog.py).
- Un Role personnalisé appartient à UNE organisation et n'est visible que d'elle.
"""

from django.db import models
from django.db.models import Q

from common.models import UUIDModel


class Permission(UUIDModel):
    codename = models.CharField(max_length=100, unique=True)
    name = models.CharField(max_length=150)
    module = models.CharField(max_length=50, db_index=True)
    description = models.TextField(blank=True)

    class Meta:
        db_table = "permissions"
        ordering = ["module", "codename"]

    def __str__(self) -> str:
        return self.codename


class Role(UUIDModel):
    organization = models.ForeignKey("organizations.Organization", null=True, blank=True,
                                     on_delete=models.CASCADE, related_name="roles")
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=100)
    description = models.TextField(blank=True, max_length=1000)
    is_system = models.BooleanField(default=False)
    # Rang des rôles système (owner=100 ... employee=10) : sert à l'affichage et au tri.
    rank = models.PositiveSmallIntegerField(default=0)
    permissions = models.ManyToManyField(Permission, through="RolePermission", related_name="roles")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "roles"
        ordering = ["-rank", "name"]
        constraints = [
            models.UniqueConstraint(fields=["organization", "slug"], condition=Q(organization__isnull=False),
                                    name="uniq_role_slug_per_org"),
            models.UniqueConstraint(fields=["slug"], condition=Q(organization__isnull=True),
                                    name="uniq_system_role_slug"),
            models.CheckConstraint(condition=Q(is_system=False) | Q(organization__isnull=True),
                                   name="system_role_has_no_org"),
        ]

    def __str__(self) -> str:
        return self.name

    def permission_codenames(self) -> frozenset[str]:
        cached = getattr(self, "_codenames_cache", None)
        if cached is None:
            cached = frozenset(self.permissions.values_list("codename", flat=True))
            self._codenames_cache = cached
        return cached


class RolePermission(UUIDModel):
    role = models.ForeignKey(Role, on_delete=models.CASCADE)
    permission = models.ForeignKey(Permission, on_delete=models.CASCADE)

    class Meta:
        db_table = "role_permissions"
        constraints = [models.UniqueConstraint(fields=["role", "permission"], name="uniq_role_permission")]
