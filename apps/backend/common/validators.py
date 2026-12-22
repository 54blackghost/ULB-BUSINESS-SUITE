"""Validateurs réutilisables (codes ISO, fuseaux horaires)."""

import re
import zoneinfo

from django.core.exceptions import ValidationError

_COUNTRY_RE = re.compile(r"^[A-Z]{2}$")
_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")


def validate_country_code(value: str) -> None:
    if not _COUNTRY_RE.match(value or ""):
        raise ValidationError("Code pays ISO 3166-1 alpha-2 attendu (ex. CI, SN, CM).")


def validate_currency_code(value: str) -> None:
    if not _CURRENCY_RE.match(value or ""):
        raise ValidationError("Code devise ISO 4217 attendu (ex. XOF, XAF, EUR).")


def validate_timezone(value: str) -> None:
    if value not in zoneinfo.available_timezones():
        raise ValidationError("Fuseau horaire IANA inconnu (ex. Africa/Abidjan).")
