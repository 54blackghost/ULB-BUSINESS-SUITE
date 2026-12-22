from rest_framework import serializers

from common.serializers import StrictModelSerializer

from .models import User


class UserPublicSerializer(serializers.ModelSerializer):
    """Vue réduite d'un utilisateur, exposée aux autres membres d'une organisation."""

    full_name = serializers.CharField(read_only=True)

    class Meta:
        model = User
        fields = ["id", "email", "first_name", "last_name", "full_name", "avatar_url"]
        read_only_fields = fields


class MeSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(read_only=True)

    class Meta:
        model = User
        fields = ["id", "email", "email_verified", "first_name", "last_name", "full_name", "avatar_url", "mfa_enabled",
                  "created_at"]
        read_only_fields = fields


class MeUpdateSerializer(StrictModelSerializer):
    """
    Seuls le prénom et le nom sont modifiables localement.
    L'email, le mot de passe et la MFA se gèrent exclusivement dans Clerk.
    """

    class Meta:
        model = User
        fields = ["first_name", "last_name"]
        extra_kwargs = {"first_name": {"max_length": 150}, "last_name": {"max_length": 150}}
