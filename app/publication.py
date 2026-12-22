import base64

from sqlalchemy import func, select, text

from app import db
from app.crypto import bulletin as bulletin_crypto
from app.models.organisation_model import Scrutin
from app.models.vote_model import CleScrutin, Resultat, Urne


class ErreurPublication(Exception):
    """Publication refusée : le message dit pourquoi."""


def _b64d(texte: str) -> bytes:
    return base64.urlsafe_b64decode(texte + "=" * (-len(texte) % 4))


def publier_resultats(resultats: dict, publier_cle: bool = False):
    from app.controllers.vote_controller import scrutin_ouvert

    try:
        idscrutin = int(resultats["idscrutin"])
        lignes = list(resultats["resultats"])
        empreinte_registre = bytes.fromhex(resultats["empreinte_registre"])
    except (KeyError, TypeError, ValueError):
        raise ErreurPublication("Résultats mal formés")

    scrutin = db.session.get(Scrutin, idscrutin)
    cle = db.session.get(CleScrutin, idscrutin)
    if scrutin is None or cle is None:
        raise ErreurPublication(f"Scrutin {idscrutin} inconnu")
    if scrutin_ouvert(scrutin):
        raise ErreurPublication("Le scrutin est encore ouvert")

    derniere = db.session.execute(
        select(Urne.empreinte).where(Urne.idscrutin == idscrutin).order_by(Urne.position.desc()).limit(1)
    ).scalar()
    actuelle = bytes(derniere) if derniere is not None else bytes(32)
    if actuelle != empreinte_registre:
        raise ErreurPublication("L'urne a changé depuis le dépouillement : publication refusée")
    nombre = db.session.execute(select(func.count()).select_from(Urne).where(Urne.idscrutin == idscrutin)).scalar()

    choix = dict(db.session.execute(
        text("SELECT idchoix, libelle FROM choix WHERE idscrutin = :s"), {"s": idscrutin}
    ).all())
    attendus = {(i, l) for i, l in choix.items()} | {(None, "Blanc"), (None, "Nul")}
    try:
        recus = {(r["idchoix"], r["libelle"]): int(r["voix"]) for r in lignes}
    except (KeyError, TypeError, ValueError):
        raise ErreurPublication("Résultats mal formés")
    if set(recus) != attendus or len(recus) != len(lignes):
        raise ErreurPublication("Les résultats ne correspondent pas aux choix du scrutin")
    if any(v < 0 for v in recus.values()) or sum(recus.values()) != nombre:
        raise ErreurPublication(f"Le total des voix ne correspond pas aux {nombre} bulletins de l'urne")

    cle_privee = None
    if publier_cle:
        if "cle_bulletin_privee" not in resultats:
            raise ErreurPublication("Clé absente : relancer le dépouillement avec --inclure-cle")
        cle_privee = _b64d(resultats["cle_bulletin_privee"])
        publique = bulletin_crypto.exporter_cle_publique(bulletin_crypto.charger_cle_privee(cle_privee).public_key())
        if publique != bytes(cle.clebulletinpublique):
            raise ErreurPublication("La clé des résultats ne correspond pas au scrutin")

    Resultat.query.filter_by(idscrutin=idscrutin).delete()
    for (idchoix, libelle), voix in recus.items():
        db.session.add(Resultat(idscrutin=idscrutin, libelle=libelle, idchoix=idchoix, voix=voix))
    if cle_privee is not None:
        cle.clebulletinpriveepubliee = cle_privee
    cle.empreinteregistre = empreinte_registre
    db.session.commit()
