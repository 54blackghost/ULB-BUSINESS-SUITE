"""Déclare l'authentification Clerk (Bearer JWT) dans le schéma OpenAPI."""

from drf_spectacular.extensions import OpenApiAuthenticationExtension


class ClerkJWTScheme(OpenApiAuthenticationExtension):
    target_class = "apps.identity.authentication.ClerkJWTAuthentication"
    name = "ClerkSession"

    def get_security_definition(self, auto_schema):
        return {"type": "http", "scheme": "bearer", "bearerFormat": "JWT",
                "description": "Token de session Clerk (RS256), obtenu côté frontend via getToken()."}
