"""Declare dans pubspec.yaml la base de connaissances de l'assistant et la police du site.

A lancer une fois depuis le dossier mobile :  python configurer_pubspec.py
Sans effet si c'est deja fait.
"""
from pathlib import Path

BLOC = """  assets:
    - assets/base_connaissances.json
  fonts:
    - family: PlusJakartaSans
      fonts:
""" + "".join(f"        - asset: assets/polices/PlusJakartaSans-{p}.ttf\n          weight: {p}\n"
              for p in (400, 500, 600, 700, 800))

fichier = Path(__file__).with_name("pubspec.yaml")
lignes = fichier.read_text(encoding="utf-8").splitlines(keepends=True)
if any("PlusJakartaSans" in l for l in lignes):
    print("pubspec.yaml est deja configure.")
else:
    debut = next(i for i, l in enumerate(lignes) if l.rstrip() == "flutter:")
    position = debut + 1
    for i in range(debut + 1, len(lignes)):
        if lignes[i].strip().startswith("uses-material-design"):
            position = i + 1
            break
        if lignes[i].strip() and not lignes[i].startswith((" ", "#")):
            break                                  # section suivante : on insere juste apres "flutter:"
    if not lignes[position - 1].endswith("\n"):
        lignes[position - 1] += "\n"
    lignes.insert(position, "\n" + BLOC)
    fichier.write_text("".join(lignes), encoding="utf-8")
    print("pubspec.yaml mis a jour : base de connaissances et police Plus Jakarta Sans.")
