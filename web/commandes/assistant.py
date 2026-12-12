"""Assistant sans modele de langage : il ne repond qu'a partir de la base de connaissances et du service.

1. Questions sur les donnees (« prevision magasin 44 fruits et legumes », « bon de commande magasin 12 ») :
   reperees par des regles simples, la reponse vient du service de prevision.
2. Autres questions : comparees aux questions connues par similarite TF-IDF, moyenne de deux vues :
   les mots (sans mots vides, racines courtes) et les n-grammes de caracteres (robustes aux fautes de frappe).
   Il faut au moins un mot en commun ; sous le seuil, l'assistant dit qu'il ne sait pas plutot qu'inventer.
"""
import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

from django.urls import reverse
from django.utils.formats import number_format
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from .client_api import ClientPrevision
from .libelles import RAYONS, nom_rayon

SEUIL = 0.40
MOTS_VIDES = set("""a au aux avec ce ces c cest d de des du elle en est et il je l la le les leur mais me mon ne
nous on ou par pas pour qu que quel quelle quels qui sa se ses son sur ta te tes ton tu un une vos votre vous y
ca cela fait faire etre avoir dans plus moins tres quoi comment pourquoi combien quand ou est-ce donne moi""".split())
FICHIER = Path(__file__).parent / "donnees" / "base_connaissances.json"


def normaliser(texte: str) -> str:
    t = unicodedata.normalize("NFD", texte.lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9 ]+", " ", t).strip()


def racines(texte_norm: str) -> list[str]:
    """Mots significatifs, reduits a leurs 6 premieres lettres (promotion/promotions/promo -> promo...)."""
    return [m[:6] for m in texte_norm.split() if m not in MOTS_VIDES and len(m) > 1]


@lru_cache(maxsize=1)
def index():
    base = json.loads(FICHIER.read_text(encoding="utf-8"))
    questions, ids = [], []
    for entree in base:
        for q in entree["questions"]:
            questions.append(normaliser(q))
            ids.append(entree["id"])
    car = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), sublinear_tf=True).fit(questions)
    mots = TfidfVectorizer(analyzer=racines).fit(questions)
    return {e["id"]: e for e in base}, ids, (car, car.transform(questions)), (mots, mots.transform(questions))


def trouver_rayon(texte_norm: str):
    """Rayon cite dans la question (nom francais ou code), le plus long d'abord pour eviter les confusions."""
    candidats = sorted(((normaliser(nom), code) for code, nom in RAYONS.items()), key=lambda c: -len(c[0]))
    candidats += sorted(((normaliser(code), code) for code in RAYONS), key=lambda c: -len(c[0]))
    for nom, code in candidats:
        if re.search(rf"\b{re.escape(nom)}\b", texte_norm):
            return code
    return None


def _n(v) -> str:
    return number_format(round(v), force_grouping=True)


def repondre(question: str, semaine: str, magasin_defaut: int | None = None) -> dict:
    q = normaliser(question)
    if not q:
        return {"texte": "Posez votre question sur une commande, un rayon ou le modèle.", "source": "vide"}

    m = re.search(r"\b(?:magasin|mag|store)\s*(?:n\s*)?(\d{1,2})\b", q)
    magasin = int(m.group(1)) if m else None
    rayon = trouver_rayon(q)
    veut_donnees = re.search(r"\b(prevision|prevoir|combien|commande|commander|quantite|bon)\b", q)

    if veut_donnees and (magasin or rayon):
        magasin = magasin or magasin_defaut
        if magasin is None:
            return {"texte": "Précisez le magasin, par exemple « prévision magasin 44 fruits et légumes ».", "source": "regle"}
        client = ClientPrevision()
        if rayon:
            r = client.rayon(magasin, rayon, semaine)
            if not r.ok:
                return {"texte": r.erreur, "source": "service"}
            d = r.donnees
            texte = (f"Magasin {magasin}, {nom_rayon(rayon).lower()} : commandez {_n(d['commande_conseillee'])} unités, "
                     f"pour des ventes prévues de {_n(d['prevision'])}.")
            if d.get("promo_prevue"):
                texte += f" Une promotion est prévue cette semaine ({number_format(d['promo_prevue'], 1)} articles en moyenne)."
            if r.hors_ligne:
                texte += " (Réponse enregistrée : le service ne répond pas.)"
            lien = reverse("prevision") + f"?magasin={magasin}&rayon={rayon}&semaine={semaine}&lancer=1"
            return {"texte": texte, "lien": lien, "lien_texte": "Ouvrir la prévision détaillée", "source": "service"}
        r = client.magasin(magasin, semaine)
        if not r.ok:
            return {"texte": r.erreur, "source": "service"}
        d = r.donnees
        premiers = ", ".join(f"{nom_rayon(l['family']).lower()} ({_n(l['commande_conseillee'])})" for l in d["lignes"][:3])
        texte = (f"Magasin {magasin} : commandez {_n(d['total_commande'])} unités au total cette semaine. "
                 f"Les plus gros postes : {premiers}.")
        lien = reverse("bon_commande") + f"?magasin={magasin}&semaine={semaine}"
        return {"texte": texte, "lien": lien, "lien_texte": "Ouvrir le bon de commande", "source": "service"}

    base, ids, (car, m_car), (mots, m_mots) = index()
    s_mots = cosine_similarity(mots.transform([q]), m_mots)[0]
    scores = 0.5 * cosine_similarity(car.transform([q]), m_car)[0] + 0.5 * s_mots
    meilleur = int(scores.argmax())
    if scores[meilleur] < SEUIL or s_mots[meilleur] == 0:
        return {"texte": "Je n'ai pas de réponse sûre à cette question. Essayez « pourquoi commander plus que prévu ? », "
                         "« comment tester une promotion ? » ou « prévision magasin 44 boissons ».",
                "source": "inconnu", "score": round(float(scores[meilleur]), 2)}
    entree = base[ids[meilleur]]
    return {"texte": entree["reponse"], "source": "base", "sujet": entree["id"], "score": round(float(scores[meilleur]), 2)}
