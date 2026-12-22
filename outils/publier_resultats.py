import argparse
import json
from pathlib import Path

def publier(resultats: dict, publier_cle: bool = False):
    """À appeler dans un contexte d'application Flask."""
    from app.publication import ErreurPublication, publier_resultats
    try:
        publier_resultats(resultats, publier_cle)
    except ErreurPublication as e:
        raise SystemExit(str(e))

def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("resultats", type=Path)
    parser.add_argument("--publier-cle", action="store_true", help="publier aussi la clé de dépouillement")
    args = parser.parse_args()
    resultats = json.loads(args.resultats.read_text(encoding="utf-8"))

    from app import create_app
    with create_app().app_context():
        publier(resultats, args.publier_cle)
    print(f"Résultats du scrutin {resultats['idscrutin']} publiés.")


if __name__ == "__main__":
    main()
