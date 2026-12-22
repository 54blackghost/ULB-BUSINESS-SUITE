"""
Utilisateur interne de ULB Core.

Clerk est la source de vérité de l'identité (inscription, mot de passe, MFA, sessions).
Ce modèle est une projection locale, liée par `clerk_user_id` (immuable), jamais par
l'email (qui peut changer). Les seuls comptes avec mot de passe local sont les comptes
staff de l'admin Django.
"""

import uuid

from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models


class UserManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, email: str | None = None, password: str | None = None, **extra):
        email = self.normalize_email(email).lower() if email else None
        user = self.model(email=email, **extra)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, email: str, password: str, **extra):
        extra.update(is_staff=True, is_superuser=True, email_verified=True)
        return self.create_user(email=email, password=password, **extra)


class User(AbstractBaseUser, PermissionsMixin):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    clerk_user_id = models.CharField(max_length=64, unique=True, null=True, blank=True)
    # Unique car Clerk garantit l'unicité de l'email principal par instance.
    email = models.EmailField(max_length=254, unique=True, null=True, blank=True)
    email_verified = models.BooleanField(default=False)
    first_name = models.CharField(max_length=150, blank=True)
    last_name = models.CharField(max_length=150, blank=True)
    avatar_url = models.URLField(max_length=2048, blank=True)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    # Indicatif (synchronisé depuis Clerk) : la 2FA est-elle configurée sur le compte ?
    # Les décisions d'accès reposent sur le token de session (claim fva), jamais sur ce champ.
    mfa_enabled = models.BooleanField(default=False)
    # Horodatage Clerk (ms) de la dernière mise à jour appliquée : ignore les webhooks obsolètes.
    clerk_updated_at = models.BigIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS: list[str] = []

    class Meta:
        db_table = "users"
        ordering = ["created_at"]

    def __str__(self) -> str:
        return self.email or self.clerk_user_id or str(self.id)

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()
