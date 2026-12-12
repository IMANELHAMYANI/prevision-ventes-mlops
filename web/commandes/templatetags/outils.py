from django import template

register = template.Library()


@register.filter
def absolu(valeur):
    """Valeur absolue (pour ecrire « 1 200 MAD de plus » plutot que « -1 200 »)."""
    try:
        return abs(float(valeur))
    except (TypeError, ValueError):
        return valeur


@register.filter
def rayon_fr(code):
    """Nom francais d'un rayon a partir de son code Favorita."""
    from commandes.libelles import nom_rayon
    return nom_rayon(code) if code else ""


@register.filter
def pourcent(valeur):
    """0.0773 -> 7.73 (a formater ensuite avec floatformat)."""
    try:
        return float(valeur) * 100
    except (TypeError, ValueError):
        return None


@register.filter
def millions(valeur):
    try:
        return float(valeur) / 1_000_000
    except (TypeError, ValueError):
        return None
