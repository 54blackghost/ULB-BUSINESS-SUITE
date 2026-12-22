"""Sérialiseurs de base."""

from collections.abc import Mapping

from rest_framework import serializers


class StrictFieldsMixin:
    """
    Rejette tout champ inconnu ou en lecture seule envoyé par le client.

    DRF ignore silencieusement les champs inattendus par défaut : c'est une source
    classique de bugs et d'attaques par affectation de masse (« mass assignment »,
    ex. envoyer `"role": "owner"` ou `"organization": "<autre id>"`).
    Ici, la requête échoue explicitement.
    """

    def to_internal_value(self, data):
        if isinstance(data, Mapping):
            writable = {name for name, field in self.fields.items() if not field.read_only}
            unknown = sorted(set(data.keys()) - writable)
            if unknown:
                raise serializers.ValidationError({name: ["Champ non autorisé."] for name in unknown})
        return super().to_internal_value(data)


class StrictSerializer(StrictFieldsMixin, serializers.Serializer):
    pass


class StrictModelSerializer(StrictFieldsMixin, serializers.ModelSerializer):
    pass
