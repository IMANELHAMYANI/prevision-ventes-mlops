"""Graphique SVG genere cote serveur : ventes reelles, prevision du modele, commande conseillee.

Pas de bibliotheque JavaScript ni de CDN : le graphique s'affiche aussi hors ligne et a l'impression.
"""
from datetime import date
from html import escape

MOIS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]


def _format(n: float) -> str:
    return f"{n:,.0f}".replace(",", "\u00a0")


def _pas_rond(etendue: float) -> float:
    """Pas de graduation rond (1, 2, 2,5 ou 5 x 10^n) pour 4 intervalles."""
    import math
    brut = max(etendue, 1e-9) / 4
    puissance = 10 ** math.floor(math.log10(brut))
    return next(m * puissance for m in (1, 2, 2.5, 5, 10) if m * puissance >= brut)


def _arrondi_haut(v: float) -> float:
    """Plus petit nombre rond (1, 2, 2,5 ou 5 x 10^n, multiplie par 4 graduations) superieur a v."""
    import math
    if v <= 0:
        return 0
    pas = v / 4
    puissance = 10 ** math.floor(math.log10(pas))
    for m in (1, 2, 2.5, 5, 10):
        if m * puissance >= pas:
            return 4 * m * puissance
    return v


SERIES_RAYON = [("prevision", "prevision"), ("ventes_reelles", "reel")]
SERIES_MAGASIN = [("commande_conseillee", "commande"), ("prevision", "prevision"),
                  ("ventes_reelles", "reel")]


def courbes(points: list[dict], semaine_choisie: str | None = None, largeur=1000, hauteur=320,
            series=None) -> str:
    if not points:
        return ""
    series = series or SERIES_RAYON
    g, d, h, b = 66, 16, 18, 38          # marges : gauche, droite, haut, bas
    valeurs = [p.get(cle) for p in points for cle, _ in series if p.get(cle) is not None]
    # axe resserre autour des valeurs (les courbes ne sont pas ecrasees), graduations rondes
    bas, haut = min(valeurs), max(valeurs)
    pas = _pas_rond((haut - bas) * 1.15 or haut or 1)
    vmin = max(0.0, (bas // pas) * pas - (pas if bas - (bas // pas) * pas < pas * .2 else 0))
    vmax = vmin + 4 * pas
    while vmax < haut:
        vmax += pas
    n = len(points)
    x = lambda i: g + (largeur - g - d) * (i / max(n - 1, 1))
    y = lambda v: h + (hauteur - h - b) * (1 - (v - vmin) / (vmax - vmin))

    def trace(cle):
        segments, courant = [], []
        for i, p in enumerate(points):
            if p.get(cle) is None:
                if courant:
                    segments.append(courant)
                courant = []
            else:
                courant.append(f"{x(i):.1f},{y(p[cle]):.1f}")
        if courant:
            segments.append(courant)
        return " ".join("M" + " L".join(s) for s in segments)

    lignes = []
    nb = round((vmax - vmin) / pas)
    for k in range(nb + 1):                              # grille horizontale
        v = vmin + pas * k
        lignes.append(f'<line class="grille" x1="{g}" x2="{largeur - d}" y1="{y(v):.1f}" y2="{y(v):.1f}"/>'
                      f'<text class="axe" x="{g - 8}" y="{y(v) + 4:.1f}" text-anchor="end">{_format(v)}</text>')
    mois_vu = None
    for i, p in enumerate(points):                       # un repere par mois
        jour = date.fromisoformat(str(p["semaine"]))
        if jour.month != mois_vu:
            mois_vu = jour.month
            lignes.append(f'<text class="axe" x="{x(i):.1f}" y="{hauteur - 10}" text-anchor="middle">'
                          f'{MOIS[jour.month - 1]}</text>')
    # aire sous la prevision (degrade) : met en valeur la courbe principale
    ident = f"degrade{abs(hash((n, round(vmax), semaine_choisie))) % 100000}"
    idx_prev = [i for i, p in enumerate(points) if p.get("prevision") is not None]
    aire = ""
    if idx_prev:
        haut_aire = " L".join(f"{x(i):.1f},{y(points[i]['prevision']):.1f}" for i in idx_prev)
        aire = (f'<defs><linearGradient id="{ident}" x1="0" x2="0" y1="0" y2="1">'
                f'<stop offset="0" stop-color="#1F8A5B" stop-opacity=".22"/>'
                f'<stop offset="1" stop-color="#1F8A5B" stop-opacity="0"/></linearGradient></defs>'
                f'<path class="aire" fill="url(#{ident})" d="M{x(idx_prev[0]):.1f},{y(vmin):.1f} L{haut_aire} '
                f'L{x(idx_prev[-1]):.1f},{y(vmin):.1f} Z"/>')

    # zones de survol : une colonne par semaine, lue par app.js pour l'infobulle
    colonne = (largeur - g - d) / max(n - 1, 1)
    survols = []
    for i, p in enumerate(points):
        jour = date.fromisoformat(str(p["semaine"]))
        attrs = " ".join(f'data-{cle.replace("_", "-")}="{p[cle]:.0f}"' for cle, _ in series if p.get(cle) is not None)
        survols.append(f'<rect class="survol" x="{x(i) - colonne / 2:.1f}" y="{h}" width="{colonne:.1f}" '
                       f'height="{hauteur - h - b}" data-semaine="{jour.day} {MOIS[jour.month - 1]} {jour.year}" {attrs}/>')

    if semaine_choisie:
        idx = next((i for i, p in enumerate(points) if str(p["semaine"]) == semaine_choisie), None)
        if idx is not None:
            lignes.append(f'<rect class="semaine-choisie" x="{x(idx) - 7:.1f}" y="{h}" width="14" '
                          f'height="{hauteur - h - b}" rx="3"/>')

    resume = (f"Ventes des {n} dernières semaines comparées à la prévision, "
              f"jusqu'à {escape(_format(max(valeurs)))} unités.")
    return (
        f'<svg class="courbes" data-courbes viewBox="0 0 {largeur} {hauteur}" role="img" aria-label="{resume}">'
        + "".join(lignes)
        + aire
        + "".join(f'<path class="trace {classe}" d="{trace(cle)}"/>' for cle, classe in series)
        + '<line class="curseur-vertical" x1="0" x2="0" y1="' + str(h) + '" y2="' + str(hauteur - b) + '" visibility="hidden"/>'
        + "".join(survols)
        + "</svg>"
    )
