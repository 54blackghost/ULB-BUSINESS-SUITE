"""Utilitaires d'export tableur partagés par les logiciels (CSV ouverts dans Excel / LibreOffice)."""

FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def safe_cell(value) -> str:
    """
    Neutralise l'injection de formules (« CSV injection ») : une cellule commençant par
    = + - @ ou une tabulation serait interprétée comme une formule par le tableur.
    On la préfixe d'une apostrophe, qui force l'affichage en texte.
    """
    text = str(value if value is not None else "")
    return f"'{text}" if text[:1] in FORMULA_PREFIXES else text
