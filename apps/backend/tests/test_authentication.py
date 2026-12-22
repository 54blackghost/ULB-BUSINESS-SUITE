"""Vérification des tokens Clerk : chaque attaque connue sur les JWT doit échouer."""

import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from rest_framework.test import APIClient

from apps.identity.models import User

ME = "/api/v1/me/"


def _client(token: str) -> APIClient:
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    return client


def test_valid_token_provisions_user_on_first_request(make_token):
    response = _client(make_token("user_abc123")).get(ME)
    assert response.status_code == 200
    assert User.objects.filter(clerk_user_id="user_abc123").count() == 1
    # Deuxième appel : même utilisateur, pas de doublon.
    _client(make_token("user_abc123")).get(ME)
    assert User.objects.filter(clerk_user_id="user_abc123").count() == 1


def test_missing_token_is_rejected():
    response = APIClient().get(ME)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_authenticated"


@pytest.mark.parametrize("overrides", [
    {"exp": int(time.time()) - 120},                  # expiré
    {"nbf": int(time.time()) + 600},                  # pas encore valide
    {"iss": "https://evil.example.com"},              # mauvais émetteur
    {"azp": "https://evil.example.com"},              # origine non autorisée
    {"sub": "not-a-clerk-id"},                        # sujet invalide
    {"nbf": None},                                    # claim obligatoire absent
])
def test_invalid_claims_are_rejected(make_token, overrides):
    overrides = dict(overrides)
    sub = overrides.pop("sub", "user_abc123")
    response = _client(make_token(sub, **overrides)).get(ME)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "authentication_failed"


def test_token_signed_by_another_key_is_rejected(make_token):
    attacker_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    assert _client(make_token("user_abc123", key=attacker_key)).get(ME).status_code == 401


def test_unknown_kid_is_rejected(make_token):
    assert _client(make_token("user_abc123", headers={"kid": "unknown"})).get(ME).status_code == 401


def test_alg_none_is_rejected():
    now = int(time.time())
    token = jwt.encode({"sub": "user_abc123", "iss": "https://clerk.test.ulb", "iat": now, "nbf": now,
                        "exp": now + 60}, key=None, algorithm="none", headers={"kid": "test-kid-1"})
    assert _client(token).get(ME).status_code == 401


def test_hs256_algorithm_confusion_is_rejected(rsa_key):
    """Attaque classique : signer en HMAC avec la clé PUBLIQUE comme secret."""
    from cryptography.hazmat.primitives import serialization

    public_pem = rsa_key.public_key().public_bytes(serialization.Encoding.PEM,
                                                   serialization.PublicFormat.SubjectPublicKeyInfo)
    now = int(time.time())
    header = {"alg": "HS256", "kid": "test-kid-1", "typ": "JWT"}
    import base64
    import hashlib
    import hmac
    import json

    def b64(data: bytes) -> str:
        return base64.urlsafe_b64encode(data).rstrip(b"=").decode()

    payload = {"sub": "user_abc123", "iss": "https://clerk.test.ulb", "iat": now, "nbf": now, "exp": now + 60,
               "azp": "http://localhost:5173"}
    signing_input = f"{b64(json.dumps(header).encode())}.{b64(json.dumps(payload).encode())}"
    signature = hmac.new(public_pem, signing_input.encode(), hashlib.sha256).digest()
    assert _client(f"{signing_input}.{b64(signature)}").get(ME).status_code == 401


def test_tampered_payload_is_rejected(make_token):
    header, payload, signature = make_token("user_abc123").split(".")
    forged = jwt.utils.base64url_encode(b'{"sub":"user_admin"}').decode()
    assert _client(f"{header}.{forged}.{signature}").get(ME).status_code == 401


def test_malformed_authorization_header():
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION="Bearer a b")
    assert client.get(ME).status_code == 401


def test_deactivated_user_is_rejected(make_token):
    User.objects.create_user(clerk_user_id="user_gone", email="gone@ulb.test", is_active=False)
    assert _client(make_token("user_gone")).get(ME).status_code == 401


def test_me_update_only_allows_names(actor):
    client = actor("alice@ulb.test")
    ok = client.patch(ME, {"first_name": "Alice"}, format="json")
    assert ok.status_code == 200 and ok.json()["first_name"] == "Alice"
    # Tentative de modification de champs protégés => rejet explicite.
    bad = client.patch(ME, {"email": "x@evil.com", "is_staff": True}, format="json")
    assert bad.status_code == 400
    client.user.refresh_from_db()
    assert client.user.email == "alice@ulb.test" and not client.user.is_staff



def test_clerk_requests_send_explicit_user_agent():
    """Cloudflare (devant l'API Clerk) rejette le User-Agent par défaut de urllib (erreur 1010)."""
    from apps.identity.clerk import USER_AGENT, _build_request

    req = _build_request("https://api.clerk.com/v1/users/user_x", {"Authorization": "Bearer x"})
    assert req.get_header("User-agent") == USER_AGENT
    assert "python-urllib" not in USER_AGENT.lower()


def test_user_without_email_gets_profile_refreshed(make_token, monkeypatch, settings):
    """Compte créé sans profil (clé secrète absente à l'époque) : complété à la requête suivante."""
    from apps.identity import services

    settings.CLERK_SECRET_KEY = "sk_test_dummy"
    User.objects.create_user(clerk_user_id="user_noemail")
    monkeypatch.setattr(services, "fetch_user", lambda _id: {
        "id": "user_noemail", "primary_email_address_id": "e1", "two_factor_enabled": True,
        "email_addresses": [{"id": "e1", "email_address": "Moi@ULB.test", "verification": {"status": "verified"}}]})
    assert _client(make_token("user_noemail")).get(ME).status_code == 200
    user = User.objects.get(clerk_user_id="user_noemail")
    assert user.email == "moi@ulb.test" and user.email_verified and user.mfa_enabled
