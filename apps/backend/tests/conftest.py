"""
Fixtures de test.

Les tokens Clerk sont signés avec une vraie paire RSA générée pour la session de tests,
et le JWKS est servi via le vrai chemin de code (seul l'appel HTTP est remplacé).
On teste donc la vérification cryptographique réelle, pas un simulacre.
"""

import io
import time
import uuid

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from django.conf import settings
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.access.services import get_system_role
from apps.identity.models import User
from apps.organizations.models import Membership

KID = "test-kid-1"


@pytest.fixture(scope="session")
def rsa_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture(autouse=True)
def clerk_jwks(monkeypatch, rsa_key):
    from apps.identity import clerk

    public_jwk = jwt.algorithms.RSAAlgorithm.to_jwk(rsa_key.public_key(), as_dict=True)
    public_jwk.update(kid=KID, use="sig", alg="RS256")
    monkeypatch.setattr(clerk, "_http_get_json", lambda url, headers=None: {"keys": [public_jwk]})
    clerk.jwks_cache.clear()
    yield
    clerk.jwks_cache.clear()


@pytest.fixture(autouse=True)
def core_catalog(db):
    call_command("bootstrap_core", stdout=io.StringIO())


@pytest.fixture
def make_token(rsa_key):
    def _make(sub: str, *, key=None, algorithm="RS256", headers=None, **overrides) -> str:
        now = int(time.time())
        claims = {"sub": sub, "iss": settings.CLERK_ISSUER, "iat": now, "nbf": now - 1, "exp": now + 60,
                  "azp": "http://localhost:5173", "sid": "sess_test"}
        claims.update(overrides)
        claims = {k: v for k, v in claims.items() if v is not None}
        return jwt.encode(claims, key or rsa_key, algorithm=algorithm, headers=headers or {"kid": KID})

    return _make


@pytest.fixture
def actor(make_token):
    """Fabrique un utilisateur et un client API authentifié en son nom."""

    def _actor(email: str, *, verified: bool = True) -> APIClient:
        user = User.objects.create_user(email=email, clerk_user_id=f"user_{uuid.uuid4().hex[:24]}",
                                        email_verified=verified, first_name=email.split("@")[0])
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {make_token(user.clerk_user_id)}")
        client.user = user
        return client

    return _actor


@pytest.fixture
def create_org():
    def _create(client: APIClient, name: str = "Acme SARL") -> str:
        response = client.post("/api/v1/organizations/", {"name": name, "country_code": "CI"}, format="json")
        assert response.status_code == 201, response.content
        return response.json()["id"]

    return _create


@pytest.fixture
def add_member():
    def _add(org_id: str, client: APIClient, role_slug: str) -> Membership:
        return Membership.objects.create(organization_id=org_id, user=client.user, role=get_system_role(role_slug))

    return _add


@pytest.fixture
def crm_org(actor, create_org):
    """Organisation en essai Business avec RelanceFX et TeamBox activés. Renvoie (owner, org_id)."""

    def _make(email: str = "owner@crm.test", name: str = "CRM SARL"):
        owner = actor(email)
        org_id = create_org(owner, name)
        assert owner.post(f"/api/v1/organizations/{org_id}/subscription/checkout/", {"plan_code": "business"},
                          format="json").status_code == 200
        for code in ("relancefx", "teambox"):
            assert owner.post(f"/api/v1/organizations/{org_id}/modules/{code}/activate/").status_code == 200
        return owner, org_id

    return _make


@pytest.fixture
def make_contact():
    def _make(client: APIClient, org_id: str, **data) -> str:
        payload = {"first_name": "Awa", "last_name": "Koné", "phone": "+225 07 00 00 00 01", **data}
        r = client.post(f"/api/v1/organizations/{org_id}/contacts/?allow_duplicate=true", payload, format="json")
        assert r.status_code == 201, r.content
        return r.json()["id"]

    return _make
