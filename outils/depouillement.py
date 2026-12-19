import argparse
import base64
import json
import sys
import urllib.request
from pathlib import Path

from app.crypto import bulletin as bulletin_crypto
from app.crypto.registre import EMPREINTE_INITIALE, empreinte_entree


class ErreurDepouillement(Exception):
    """Dépouillement interrompu : le message dit pourquoi."""
def b64e(octets: bytes) -> str:
    return base64.urlsafe_b64encode(octets).rstrip(b"=").decode()


def b64d(texte: str) -> bytes:
    return base64.urlsafe_b64decode(texte + "=" * (-len(texte) % 4))


def charger_registre(source: str) -> dict:
    if source.startswith(("http://", "https://")):
        with urllib.request.urlopen(source, timeout=30) as reponse:
            return json.load(reponse)
    return json.loads(Path(source).read_text(encoding="utf-8"))


def assembler_parts(chemins: list[Path], registre: dict) -> bytes:
    parts = [json.loads(Path(c).read_text(encoding="utf-8")) for c in chemins]
    attendu = registre["nombre_verificateurs"]
    if len(parts) != attendu or sorted(p["numero"] for p in parts) != list(range(1, attendu + 1)):
        raise ErreurDepouillement(f"il faut les {attendu} parts, une par vérificateur")
    for p in parts:
        if p["idscrutin"] != registre["idscrutin"]:
            raise ErreurDepouillement(f"la part n°{p['numero']} concerne un autre scrutin")
        if p["empreinte_cle_bulletin"] != registre["empreinte_cle_bulletin"]:
            raise ErreurDepouillement(f"la part n°{p['numero']} ne correspond pas à la clé de ce scrutin")
    return bulletin_crypto.reconstituer_cle([b64d(p["part"]) for p in parts])


def depouiller(registre: dict, cle_privee_brute: bytes) -> dict:
    idscrutin = registre["idscrutin"]

    cle_privee = bulletin_crypto.charger_cle_privee(cle_privee_brute)
    if bulletin_crypto.exporter_cle_publique(cle_privee.public_key()) != b64d(registre["cle_bulletin"]):
        raise ErreurDepouillement("la clé reconstituée ne correspond pas à la clé publique du scrutin")

    choix = {c["idchoix"]: c["libelle"] for c in registre["choix"]}
    voix = {idchoix: 0 for idchoix in choix}
    blancs = nuls = 0
    precedente = EMPREINTE_INITIALE

    for b in registre["bulletins"]:
        chiffre = b64d(b["bulletin_chiffre"])

        if bytes.fromhex(b["empreinte_precedente"]) != precedente:
            raise ErreurDepouillement(f"chaîne rompue avant le bulletin en position {b['position']}")
        empreinte = empreinte_entree(precedente, idscrutin, chiffre)
        if empreinte.hex() != b["empreinte"]:
            raise ErreurDepouillement(f"bulletin modifié en position {b['position']}")
        precedente = empreinte

        try:
            contenu = bulletin_crypto.dechiffrer_bulletin(cle_privee, idscrutin, chiffre)
        except bulletin_crypto.BulletinIllisible:
            nuls += 1
            continue
        if contenu["choix"] is None:
            blancs += 1
        elif contenu["choix"] in voix:
            voix[contenu["choix"]] += 1
        else:
            nuls += 1

    nombre = len(registre["bulletins"])
    if nombre > registre["emargements"]:
        raise ErreurDepouillement(
            f"{nombre} bulletins pour {registre['emargements']} électeurs émargés : bulletins en trop"
        )
    if nombre < registre["emargements"]:
        raise ErreurDepouillement(
            f"{nombre} bulletins pour {registre['emargements']} électeurs émargés : bulletins manquants"
        )

    return {
        "idscrutin": idscrutin,
        "titre": registre.get("titre"),
        "inscrits": registre["inscrits"],
        "emargements": registre["emargements"],
        "bulletins": nombre,
        "resultats": [{"idchoix": i, "libelle": choix[i], "voix": voix[i]} for i in choix]
        + [{"idchoix": None, "libelle": "Blanc", "voix": blancs}, {"idchoix": None, "libelle": "Nul", "voix": nuls}],
        "empreinte_registre": precedente.hex(),
        "cle_bulletin_privee": b64e(cle_privee_brute),
    }


def afficher(resultats: dict):
    print(f"Scrutin {resultats['idscrutin']} – {resultats['titre'] or ''}")
    print(f"  inscrits : {resultats['inscrits']}, émargés : {resultats['emargements']}, bulletins : {resultats['bulletins']}")
    exprimes = sum(r["voix"] for r in resultats["resultats"] if r["idchoix"] is not None)
    for r in resultats["resultats"]:
        part = f" ({100 * r['voix'] / exprimes:.1f} % des exprimés)" if r["idchoix"] is not None and exprimes else ""
        print(f"  {r['libelle']} : {r['voix']}{part}")
    print(f"  empreinte finale du registre : {resultats['empreinte_registre']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--registre", required=True, help="adresse de /vote/registre/<id> ou fichier JSON")
    parser.add_argument("--part", action="append", type=Path, default=[], help="part d'un vérificateur (répéter)")
    parser.add_argument("--cle-privee", help="clé de dépouillement publiée (recomptage public)")
    parser.add_argument("--sortie", type=Path, help="fichier JSON des résultats")
    parser.add_argument("--inclure-cle", action="store_true",
                        help="écrire aussi la clé de dépouillement dans --sortie (seulement pour la publier)")
    args = parser.parse_args()

    registre = charger_registre(args.registre)
    if registre.get("ouvert"):
        sys.exit("Le scrutin est encore ouvert : dépouillement refusé.")
    try:
        if args.cle_privee:
            cle = b64d(args.cle_privee)
        elif args.part:
            cle = assembler_parts(args.part, registre)
        else:
            sys.exit("Indiquez les parts des vérificateurs (--part) ou la clé publiée (--cle-privee).")
        resultats = depouiller(registre, cle)
    except ErreurDepouillement as e:
        sys.exit(f"DÉPOUILLEMENT ARRÊTÉ : {e}")

    afficher(resultats)
    if args.sortie:
        if not args.inclure_cle:
            resultats.pop("cle_bulletin_privee")
        args.sortie.write_text(json.dumps(resultats, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\nRésultats écrits dans {args.sortie}")


if __name__ == "__main__":
    main()
