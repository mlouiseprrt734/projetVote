import argparse
import base64
import json
import os
from pathlib import Path

from app.crypto import bulletin as bulletin_crypto


def b64e(octets: bytes) -> str:
    return base64.urlsafe_b64encode(octets).rstrip(b"=").decode()


def ceremonie(idscrutin: int, nombre_verificateurs: int, dossier: Path) -> dict:
    """À appeler dans un contexte d'application Flask."""
    from app import db
    from app.models.organisation_model import Scrutin
    from app.models.vote_model import CleScrutin

    if db.session.get(Scrutin, idscrutin) is None:
        raise SystemExit(f"Scrutin {idscrutin} introuvable")
    if db.session.get(CleScrutin, idscrutin) is not None:
        raise SystemExit(f"Les clés du scrutin {idscrutin} existent déjà : cérémonie refusée")
    if nombre_verificateurs < 2:
        raise SystemExit("Il faut au moins deux vérificateurs")

    cle_bulletin = bulletin_crypto.generer_cle_bulletin()
    bulletin_publique = bulletin_crypto.exporter_cle_publique(cle_bulletin.public_key())
    parts = bulletin_crypto.decouper_cle(bulletin_crypto.exporter_cle_privee(cle_bulletin), nombre_verificateurs)
    del cle_bulletin

    empreintes = {"cle_bulletin": bulletin_crypto.empreinte(bulletin_publique)}

    dossier.mkdir(parents=True, exist_ok=True)
    fichiers = []
    for numero, part in enumerate(parts, start=1):
        chemin = dossier / f"part-scrutin{idscrutin}-verificateur{numero}.json"
        contenu = {
            "idscrutin": idscrutin,
            "numero": numero,
            "total": nombre_verificateurs,
            "empreinte_cle_bulletin": empreintes["cle_bulletin"],
            "part": b64e(part),
        }
        descripteur = os.open(chemin, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descripteur, "w") as f:
            json.dump(contenu, f, indent=2)
        fichiers.append(chemin)

    db.session.add(CleScrutin(
        idscrutin=idscrutin,
        clebulletinpublique=bulletin_publique,
        nombreverificateurs=nombre_verificateurs,
    ))
    db.session.commit()
    return {"empreintes": empreintes, "fichiers": fichiers}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--idscrutin", type=int, required=True)
    parser.add_argument("--verificateurs", type=int, required=True, help="nombre de vérificateurs (au moins 2)")
    parser.add_argument("--dossier", type=Path, required=True, help="dossier où écrire les parts")
    args = parser.parse_args()

    from app import create_app
    with create_app().app_context():
        resultat = ceremonie(args.idscrutin, args.verificateurs, args.dossier)

    print(f"Clés du scrutin {args.idscrutin} créées.\n")
    print(f"Empreinte de la clé publique à publier : {resultat['empreintes']['cle_bulletin']}\n")
    print("Parts à remettre, une par vérificateur, puis à effacer de cet ordinateur :")
    for chemin in resultat["fichiers"]:
        print(f"  {chemin}")


if __name__ == "__main__":
    main()
