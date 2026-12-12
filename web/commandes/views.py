"""Pages : tableau de bord, nouvelle prevision, bon de commande, historique, modele ; reponses de l'assistant."""
import csv
import json
from datetime import date

from django.conf import settings
from django.core.paginator import Paginator
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_POST

from . import assistant as assistant_module
from .client_api import ClientPrevision, journaliser
from .graphique import SERIES_MAGASIN, courbes
from .libelles import RAYONS, TYPES_MAGASIN, nom_rayon
from .models import Consultation

MAGASIN_DEFAUT = 44
MOIS_COURTS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
        "novembre", "décembre"]


# ------------------------------------------------------------------ outils communs
def _choix(params, ref: dict):
    """Magasin et semaine demandes, ramenes a des valeurs connues du service."""
    magasins = [m["store_nbr"] for m in ref["magasins"]]
    try:
        magasin = int(params.get("magasin", MAGASIN_DEFAUT))
    except (TypeError, ValueError):
        magasin = MAGASIN_DEFAUT
    if magasin not in magasins:
        magasin = MAGASIN_DEFAUT if MAGASIN_DEFAUT in magasins else magasins[0]
    semaine = params.get("semaine")
    if semaine not in ref["semaines"]:
        semaine = ref["semaines"][-1]
    return magasin, semaine


def _magasins(ref: dict) -> list[dict]:
    return [{**m, "libelle": f"Magasin {m['store_nbr']}, {m['city']}", "format": TYPES_MAGASIN.get(m["type"], "")}
            for m in ref["magasins"]]


def _semaines(ref: dict) -> list[dict]:
    jours = [date.fromisoformat(s) for s in ref["semaines"]]
    return [{"valeur": j.isoformat(), "date": j, "libelle": f"Semaine du {j.day} {MOIS[j.month - 1]} {j.year}",
             "court": f"{j.day} {MOIS_COURTS[j.month - 1]}"} for j in reversed(jours)]


def _rayons(ref: dict) -> dict:
    frais = set(ref["perissables"])
    tous = sorted(ref["rayons"], key=nom_rayon)
    return {"frais": [(c, nom_rayon(c)) for c in tous if c in frais],
            "epicerie": [(c, nom_rayon(c)) for c in tous if c not in frais]}


def _contexte_commun(ref: dict, magasin: int, semaine: str) -> dict:
    mags = _magasins(ref)
    return {"magasins": mags, "semaines": _semaines(ref), "magasin": magasin, "semaine": semaine,
            "semaine_date": date.fromisoformat(semaine),
            "magasin_info": next(m for m in mags if m["store_nbr"] == magasin)}


def _sans_service(request, resultat, titre):
    return render(request, "commandes/indisponible.html", {"titre": titre, "erreur": resultat.erreur}, status=503)


def _lien_prevision(magasin, rayon, semaine):
    return reverse("prevision") + f"?magasin={magasin}&rayon={rayon}&semaine={semaine}&lancer=1"


def _preparer_lignes(lignes, magasin, semaine):
    haut = max([l["commande_conseillee"] for l in lignes] or [1]) or 1
    for l in lignes:
        l["nom"] = nom_rayon(l["family"])
        l["part_commande"] = round(100 * l["commande_conseillee"] / haut, 1)
        l["marge"] = l["commande_conseillee"] - l["prevision"]
        l["lien"] = _lien_prevision(magasin, l["family"], semaine)
    return lignes


# ------------------------------------------------------------------ tableau de bord
def tableau_de_bord(request):
    client = ClientPrevision()
    ref = client.referentiel()
    if not ref.ok:
        return _sans_service(request, ref, "Tableau de bord")
    magasin, semaine = _choix(request.GET, ref.donnees)
    res = client.magasin(magasin, semaine)
    if not res.ok:
        return _sans_service(request, res, "Tableau de bord")
    d = res.donnees
    lignes = _preparer_lignes(d["lignes"], magasin, semaine)
    frais = sum(l["commande_conseillee"] for l in lignes if l["perissable"])
    hist = client.historique_magasin(magasin)
    total_prevision = sum(l["prevision"] for l in lignes)

    return render(request, "commandes/tableau_de_bord.html", {
        "titre": "Tableau de bord", "page": "tableau",
        "sous_titre": "Vue d'ensemble de la commande de la semaine",
        **_contexte_commun(ref.donnees, magasin, semaine),
        "d": d, "frais": frais, "epicerie": d["total_commande"] - frais,
        "part_frais": round(100 * frais / d["total_commande"]) if d["total_commande"] else 0,
        "part_epicerie": 100 - (round(100 * frais / d["total_commande"]) if d["total_commande"] else 0),
        "total_prevision": total_prevision, "marge": d["total_commande"] - total_prevision,
        "marge_pct": round(100 * (d["total_commande"] - total_prevision) / total_prevision, 1) if total_prevision else 0,
        "premiers": lignes[:6], "promos": [l for l in lignes if l["promo_prevue"] > 0][:6],
        "nb_promos": sum(1 for l in lignes if l["promo_prevue"] > 0),
        "graphique": courbes(hist.donnees or [], semaine, series=SERIES_MAGASIN) if hist.ok else "",
        "recentes": Consultation.objects.filter(type__in=["prevision", "scenario"], reussie=True)[:5],
        "hors_ligne": res.hors_ligne, "date_copie": res.date_copie,
    })


# ------------------------------------------------------------------ nouvelle prevision (formulaire)
def _entier(valeur, mini, maxi):
    try:
        v = int(float(valeur))
    except (TypeError, ValueError):
        return None
    return v if mini <= v <= maxi else None


def prevision(request):
    client = ClientPrevision()
    ref = client.referentiel()
    if not ref.ok:
        return _sans_service(request, ref, "Nouvelle prévision")
    magasin, semaine = _choix(request.GET, ref.donnees)
    rayon = request.GET.get("rayon") if request.GET.get("rayon") in ref.donnees["rayons"] else "PRODUCE"
    contexte = {"titre": "Nouvelle prévision", "page": "prevision",
                "sous_titre": "Choisissez un rayon et une semaine, ajustez les hypothèses, puis lancez la prévision",
                **_contexte_commun(ref.donnees, magasin, semaine), "rayons": _rayons(ref.donnees), "rayon": rayon,
                "lance": False, "hypotheses": {}, "prevues": {}}
    if not request.GET.get("lancer"):
        return render(request, "commandes/prevision.html", contexte)

    base = client.rayon(magasin, rayon, semaine)
    if not base.ok:
        contexte["erreur"] = base.erreur
        return render(request, "commandes/prevision.html", contexte)

    b = base.donnees
    saisies = {"promo_moy": _entier(request.GET.get("promo"), 0, 1000),
               "n_jours_ouverts": _entier(request.GET.get("jours"), 0, 7),
               "nb_feries": _entier(request.GET.get("feries"), 0, 7)}
    prevues = {"promo_moy": round(b["promo_prevue"]), "n_jours_ouverts": b["jours_ouverts"], "nb_feries": b["feries"]}
    hypotheses = {k: v for k, v in saisies.items() if v is not None and v != prevues[k]}

    res = client.rayon(magasin, rayon, semaine, hypotheses) if hypotheses else base
    journaliser("scenario" if hypotheses else "prevision", res, magasin=magasin, rayon=rayon, semaine=semaine,
                hypotheses=hypotheses)
    if not res.ok:
        contexte["erreur"] = res.erreur
        return render(request, "commandes/prevision.html", contexte)

    hist = client.historique(magasin, rayon)
    r = res.donnees
    contexte.update({
        "lance": True, "r": r, "base": b, "hypotheses": hypotheses, "prevues": prevues, "nom": nom_rayon(rayon),
        "valeurs": {k: (saisies[k] if saisies[k] is not None else prevues[k]) for k in saisies},
        "ecart_base": r["commande_conseillee"] - b["commande_conseillee"],
        "marge_r": r["commande_conseillee"] - r["prevision"],
        "graphique": courbes(hist.donnees or [], semaine) if hist.ok else "",
        "hors_ligne": res.hors_ligne, "date_copie": res.date_copie,
        "lien_commande": reverse("bon_commande") + f"?magasin={magasin}&semaine={semaine}",
    })
    return render(request, "commandes/prevision.html", contexte)


# ------------------------------------------------------------------ bon de commande
def bon_commande(request):
    client = ClientPrevision()
    ref = client.referentiel()
    if not ref.ok:
        return _sans_service(request, ref, "Bon de commande")
    magasin, semaine = _choix(request.GET, ref.donnees)
    res = client.magasin(magasin, semaine)
    journaliser("magasin", res, magasin=magasin, semaine=semaine)
    if not res.ok:
        return _sans_service(request, res, "Bon de commande")
    d = res.donnees
    lignes = _preparer_lignes(d["lignes"], magasin, semaine)
    frais = [l for l in lignes if l["perissable"]]
    epicerie = [l for l in lignes if not l["perissable"]]
    return render(request, "commandes/bon_commande.html", {
        "titre": "Bon de commande", "page": "commande",
        "sous_titre": "Quantités conseillées pour chaque rayon du magasin",
        **_contexte_commun(ref.donnees, magasin, semaine),
        "d": d, "frais": frais, "epicerie": epicerie,
        "total_frais": sum(l["commande_conseillee"] for l in frais),
        "total_epicerie": sum(l["commande_conseillee"] for l in epicerie),
        "nb_promos": sum(1 for l in lignes if l["promo_prevue"] > 0),
        "semaine_connue": d["ecart_cout_total_mad"] is not None,
        "hors_ligne": res.hors_ligne, "date_copie": res.date_copie,
    })


def export_csv(request):
    client = ClientPrevision()
    ref = client.referentiel()
    if not ref.ok:
        return _sans_service(request, ref, "Bon de commande")
    magasin, semaine = _choix(request.GET, ref.donnees)
    res = client.magasin(magasin, semaine)
    if not res.ok:
        return _sans_service(request, res, "Bon de commande")
    reponse = HttpResponse(content_type="text/csv; charset=utf-8")
    reponse["Content-Disposition"] = f'attachment; filename="commande_magasin{magasin}_{semaine}.csv"'
    reponse.write("﻿")                                     # accents corrects a l'ouverture dans Excel
    w = csv.writer(reponse, delimiter=";")
    w.writerow(["Rayon", "Frais", "Commande conseillée", "Ventes prévues", "Promotion prévue",
                "Version du modèle"])
    for l in res.donnees["lignes"]:
        w.writerow([nom_rayon(l["family"]), "oui" if l["perissable"] else "non",
                    f"{l['commande_conseillee']:.0f}", f"{l['prevision']:.0f}",
                    "oui" if l["promo_prevue"] > 0 else "non", res.donnees["version_modele"]])
    return reponse


# ------------------------------------------------------------------ historique
def historique(request):
    filtre = request.GET.get("type", "")
    requete = Consultation.objects.exclude(type="assistant")
    if filtre in {"prevision", "scenario", "magasin"}:
        requete = requete.filter(type=filtre)
    page = Paginator(requete, 25).get_page(request.GET.get("page"))
    for c in page:
        c.nom_rayon = nom_rayon(c.rayon) if c.rayon else ""
        c.lien = _lien_prevision(c.magasin, c.rayon, c.semaine) if c.rayon and c.semaine else (
            reverse("bon_commande") + f"?magasin={c.magasin}&semaine={c.semaine}" if c.semaine else "")
    return render(request, "commandes/historique.html", {
        "titre": "Historique", "page": "historique", "sous_titre": "Toutes les prévisions lancées depuis cette application",
        "consultations": page, "filtre": filtre,
        "totaux": {"tout": Consultation.objects.exclude(type="assistant").count(),
                   "hors_ligne": Consultation.objects.filter(hors_ligne=True).count(),
                   "echecs": Consultation.objects.filter(reussie=False).count()},
    })


# ------------------------------------------------------------------ assistant (fenetre de discussion)
@require_POST
def assistant_repondre(request):
    try:
        c = json.loads(request.body)
        question = str(c.get("question", ""))[:300]
        magasin = int(c["magasin"]) if c.get("magasin") else None
    except (ValueError, TypeError):
        return JsonResponse({"texte": "Je n'ai pas compris la demande."}, status=400)
    semaine = str(c.get("semaine") or "")
    if not semaine:
        ref = ClientPrevision().referentiel()
        semaine = ref.donnees["semaines"][-1] if ref.ok else ""
    return JsonResponse(assistant_module.repondre(question, semaine, magasin))


# ------------------------------------------------------------------ modele
def modele(request):
    res = ClientPrevision().info()
    return render(request, "commandes/modele.html", {
        "titre": "Comment ça marche", "page": "modele", "sous_titre": "Comment les quantités sont calculées, et avec quels résultats",
        "info": res.donnees, "erreur": None if res.ok else res.erreur, "hors_ligne": res.hors_ligne,
    })


# ------------------------------------------------------------------ hors ligne
def service_worker(request):
    """Le service worker doit etre servi a la racine pour couvrir toutes les pages."""
    chemin = settings.BASE_DIR / "commandes" / "static" / "commandes" / "sw.js"
    reponse = HttpResponse(chemin.read_text(encoding="utf-8"), content_type="application/javascript")
    reponse["Service-Worker-Allowed"] = "/"
    reponse["Cache-Control"] = "no-cache"
    return reponse


def hors_ligne(request):
    return render(request, "commandes/hors_ligne.html", {"titre": "Hors ligne"})
