"""
Format d'erreur uniforme de l'API.

Toute erreur renvoyée par l'API a la forme :

    {
      "error": {
        "code": "permission_denied",
        "message": "Message lisible.",
        "details": {...} | null,
        "request_id": "..."
      }
    }

Les erreurs inattendues (500) ne divulguent jamais de trace ni de détail interne :
elles sont journalisées côté serveur avec le request_id pour l'investigation.
"""

from __future__ import annotations

import logging

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404
from rest_framework import exceptions, status
from rest_framework.response import Response
from rest_framework.views import exception_handler, set_rollback

logger = logging.getLogger("ulb.errors")


class DomainError(exceptions.APIException):
    """
    Erreur métier levée par les services (couche domaine).

    Les services ne connaissent pas HTTP, mais chaque erreur porte un code
    stable que le frontend peut traduire, et un statut HTTP par défaut.
    """

    status_code = status.HTTP_400_BAD_REQUEST
    default_code = "domain_error"
    default_detail = "Opération refusée."

    def __init__(self, message: str | None = None, *, code: str | None = None, status_code: int | None = None,
                 details: dict | None = None):
        super().__init__(detail=message or self.default_detail, code=code or self.default_code)
        if status_code is not None:
            self.status_code = status_code
        self.error_code = code or self.default_code
        self.details = details


class ConflictError(DomainError):
    status_code = status.HTTP_409_CONFLICT
    default_code = "conflict"


class ForbiddenError(DomainError):
    status_code = status.HTTP_403_FORBIDDEN
    default_code = "permission_denied"
    default_detail = "Vous n'avez pas l'autorisation d'effectuer cette action."


class NotFoundError(DomainError):
    status_code = status.HTTP_404_NOT_FOUND
    default_code = "not_found"
    default_detail = "Ressource introuvable."


class PaymentRequiredError(DomainError):
    status_code = status.HTTP_402_PAYMENT_REQUIRED
    default_code = "payment_required"


_CODE_BY_EXCEPTION = {
    exceptions.NotAuthenticated: "not_authenticated",
    exceptions.AuthenticationFailed: "authentication_failed",
    exceptions.PermissionDenied: "permission_denied",
    exceptions.NotFound: "not_found",
    exceptions.MethodNotAllowed: "method_not_allowed",
    exceptions.NotAcceptable: "not_acceptable",
    exceptions.UnsupportedMediaType: "unsupported_media_type",
    exceptions.Throttled: "rate_limited",
    exceptions.ValidationError: "validation_error",
    exceptions.ParseError: "parse_error",
}


def _request_id(context) -> str | None:
    request = context.get("request")
    return getattr(request, "request_id", None) if request is not None else None


def api_exception_handler(exc, context):
    # Normalise les exceptions Django en exceptions DRF.
    if isinstance(exc, Http404):
        exc = exceptions.NotFound()
    elif isinstance(exc, DjangoPermissionDenied):
        exc = exceptions.PermissionDenied()
    elif isinstance(exc, DjangoValidationError):
        exc = exceptions.ValidationError(detail=exc.message_dict if hasattr(exc, "error_dict") else exc.messages)

    response = exception_handler(exc, context)

    if response is None:
        # Erreur inattendue : on journalise, on annule la transaction, on ne divulgue rien.
        logger.exception("Erreur non gérée", exc_info=exc)
        set_rollback()
        return Response(
            {"error": {"code": "server_error", "message": "Une erreur interne est survenue.",
                       "details": None, "request_id": _request_id(context)}},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    if isinstance(exc, DomainError):
        code, message, details = exc.error_code, str(exc.detail), exc.details
    elif isinstance(exc, exceptions.ValidationError):
        code, message, details = "validation_error", "Les données envoyées sont invalides.", response.data
    else:
        code = _CODE_BY_EXCEPTION.get(type(exc), getattr(exc, "default_code", "error"))
        message = str(exc.detail) if hasattr(exc, "detail") else "Erreur."
        details = None
        if isinstance(exc, exceptions.Throttled) and exc.wait is not None:
            details = {"retry_after_seconds": int(exc.wait)}

    response.data = {"error": {"code": code, "message": message, "details": details,
                               "request_id": _request_id(context)}}
    return response
