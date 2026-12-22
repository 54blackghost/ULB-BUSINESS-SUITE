"""
Double authentification (MFA / 2FA) — lecture et exigences côté serveur.

Clerk gère l'enrôlement (application d'authentification TOTP, codes de secours…)
et la vérification du second facteur. Le backend, lui, ne fait JAMAIS confiance au
frontend : il lit la preuve dans le token de session signé, claim `fva`
(« factor verification age ») présent par défaut dans les tokens v2 :

    fva = [minutes depuis le 1er facteur, minutes depuis le 2nd facteur]
    -1 en seconde position = aucun second facteur vérifié dans cette session.

Trois niveaux d'exigence :
- `has_verified_mfa`  : la session a été ouverte (ou re-vérifiée) avec un second facteur ;
- `require_mfa`       : idem, sinon 403 `mfa_required` (l'utilisateur doit activer la 2FA) ;
- `require_recent_mfa`: second facteur vérifié il y a moins de N minutes, sinon 403
  `reverification_required` avec, dans `details`, l'indice standard Clerk : le hook
  React `useReverification` affiche alors la fenêtre de re-vérification et rejoue la requête.

Un token sans `fva` exploitable est traité comme « pas de second facteur » (refus par défaut).
"""

from __future__ import annotations

from common.exceptions import ForbiddenError

SECOND_FACTOR = "second_factor"


def second_factor_age(request) -> int | None:
    """Minutes écoulées depuis la vérification du second facteur, ou None s'il ne l'a pas été."""
    claims = getattr(getattr(request, "auth", None), "claims", None)
    if not isinstance(claims, dict):
        return None
    fva = claims.get("fva")
    if not isinstance(fva, list | tuple) or len(fva) != 2:
        return None
    age = fva[1]
    # bool est un int en Python : on l'exclut explicitement.
    if isinstance(age, bool) or not isinstance(age, int) or age < 0:
        return None
    return age


def has_verified_mfa(request) -> bool:
    return second_factor_age(request) is not None


def reverification_hint(max_age_minutes: int) -> dict:
    """Corps reconnu par `useReverification` (@clerk/shared, `isReverificationHint`)."""
    return {"clerk_error": {"type": "forbidden", "reason": "reverification-error",
                            "metadata": {"reverification": {"level": SECOND_FACTOR,
                                                            "afterMinutes": int(max_age_minutes)}}}}


def request_reverification(request, max_age_minutes: int) -> None:
    """
    Comme `require_recent_mfa`, mais une session SANS preuve de second facteur reçoit
    aussi l'indice de re-vérification (et non `mfa_required`) : la fenêtre Clerk demande
    alors le code et « élève » la session. À utiliser quand on sait que l'utilisateur vient
    d'enrôler un second facteur (sa session, ouverte avant, porte encore fva[1] = -1).
    """
    age = second_factor_age(request)
    if age is None or age > max_age_minutes:
        raise ForbiddenError("Confirmez votre identité avec votre second facteur pour continuer.",
                             code="reverification_required", details=reverification_hint(max_age_minutes))


def require_mfa(request, message: str | None = None) -> None:
    if not has_verified_mfa(request):
        raise ForbiddenError(message or "La double authentification est obligatoire pour cette action.",
                             code="mfa_required")


def require_recent_mfa(request, max_age_minutes: int) -> None:
    age = second_factor_age(request)
    if age is None:
        require_mfa(request)
    if age > max_age_minutes:
        raise ForbiddenError("Confirmez votre identité avec votre second facteur pour continuer.",
                             code="reverification_required", details=reverification_hint(max_age_minutes))
