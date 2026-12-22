import base64
import binascii
import hashlib
import hmac
import time
from datetime import date

from flask import abort, jsonify, redirect, render_template, request, session, url_for
from sqlalchemy import select, text

from app import db
from app.crypto import bulletin as bulletin_crypto
from app.crypto.registre import EMPREINTE_INITIALE, empreinte_entree
from app.models.organisation_model import Scrutin
from app.models.vote_model import CleScrutin, Resultat, Urne
from app.publication import ErreurPublication, publier_resultats

VERROU_URNE = 4242  # espace de noms des verrous consultatifs PostgreSQL de l'urne
DUREE_DEFI = 300  # secondes pour répondre au défi de publication

# utilitaires

def b64e(octets) -> str:
    return base64.urlsafe_b64encode(bytes(octets)).rstrip(b"=").decode()


def b64d(texte) -> bytes:
    if not isinstance(texte, str) or len(texte) > 4096:
        raise ValueError("encodage invalide")
    try:
        return base64.urlsafe_b64decode(texte + "=" * (-len(texte) % 4))
    except (binascii.Error, ValueError) as e:
        raise ValueError("encodage invalide") from e


def erreur(code, message):
    return jsonify({"error": message}), code


def scrutin_ouvert(scrutin) -> bool:
    aujourdhui = date.today()
    return (
        scrutin.statut == "En cours"
        and scrutin.dateouverture is not None
        and scrutin.datecloture is not None
        and scrutin.dateouverture <= aujourdhui <= scrutin.datecloture
    )


def presence_valide() -> bool:
    return session.get("presence_validee_jusqua", 0) >= time.time()


def lire_corps_json():
    if not request.is_json:
        return None
    donnees = request.get_json(silent=True)
    return donnees if isinstance(donnees, dict) else None


# api

def mes_scrutins():
    """Scrutins en cours de l'électeur connecté, pour la page de vote (ballotpage.js)."""
    idelecteur = session.get("idelecteur")
    if idelecteur is None:
        return jsonify({"error": "Non connecté"}), 401

    lignes = db.session.execute(text("""
        SELECT s.idscrutin, s.type, s.dateouverture, s.datecloture, p.avote,
               (c.idscrutin IS NOT NULL) AS pret,
               COALESCE(string_agg(DISTINCT l.nom, ', '), '') AS lieux
        FROM participation p
        JOIN scrutin s ON s.idscrutin = p.idscrutin
        LEFT JOIN clescrutin c ON c.idscrutin = s.idscrutin
        LEFT JOIN autorise a ON a.idscrutin = s.idscrutin
        LEFT JOIN lieu l ON l.idlieu = a.idlieu
        WHERE p.idelecteur = :e
          AND s.statut = 'En cours'
          AND :aujourdhui BETWEEN s.dateouverture AND s.datecloture
        GROUP BY s.idscrutin, s.type, s.dateouverture, s.datecloture, p.avote, c.idscrutin
        ORDER BY s.datecloture
    """), {"e": idelecteur, "aujourdhui": date.today()}).mappings().all()

    ids = [ligne["idscrutin"] for ligne in lignes]
    choix = {i: [] for i in ids}
    if ids:
        for c in db.session.execute(
            text("SELECT idchoix, libelle, idscrutin FROM choix WHERE idscrutin = ANY(:ids) ORDER BY idchoix"),
            {"ids": ids},
        ).mappings():
            choix[c["idscrutin"]].append({"idchoix": c["idchoix"], "libelle": c["libelle"]})

    return jsonify([
        {
            "idscrutin": l["idscrutin"],
            "titre": l["type"] or f"Scrutin n°{l['idscrutin']}",
            "dates": f"Du {l['dateouverture']:%d/%m/%Y} au {l['datecloture']:%d/%m/%Y}",
            "lieux": l["lieux"],
            "a_vote": bool(l["avote"]),
            "pret": bool(l["pret"]),
            "choix": choix[l["idscrutin"]],
        }
        for l in lignes
    ])


def cles_scrutin(idscrutin):
    """Clé publique du scrutin et son empreinte (à comparer à celle publiée à la cérémonie)."""
    cle = db.session.get(CleScrutin, idscrutin)
    if cle is None:
        return erreur(404, "Scrutin inconnu ou clés non générées")
    return jsonify({
        "idscrutin": idscrutin,
        "cle_bulletin": b64e(cle.clebulletinpublique),
        "empreinte_cle_bulletin": bulletin_crypto.empreinte(cle.clebulletinpublique),
    })


def voter():
    idelecteur = session.get("idelecteur")
    if idelecteur is None:
        return erreur(401, "Authentification requise")

    donnees = lire_corps_json()
    if donnees is None:
        return erreur(400, "Requête JSON attendue")
    try:
        idscrutin = int(donnees["idscrutin"])
        chiffre = b64d(donnees["bulletin_chiffre"])
    except (KeyError, TypeError, ValueError):
        return erreur(400, "Paramètres invalides")
    if len(chiffre) != bulletin_crypto.TAILLE_CHIFFRE:
        return erreur(400, "Bulletin mal formé")

    scrutin = db.session.get(Scrutin, idscrutin)
    cle = db.session.get(CleScrutin, idscrutin)
    if scrutin is None or cle is None:
        return erreur(404, "Scrutin inconnu ou clés non générées")
    if not scrutin_ouvert(scrutin):
        return erreur(403, "Le scrutin n'est pas ouvert")

    # Verrou sur la ligne d'émargement pour éviter que deux votes simultanés ne passent
    participation = db.session.execute(text("""
        SELECT avote FROM participation
        WHERE idelecteur = :e AND idscrutin = :s FOR UPDATE
    """), {"e": idelecteur, "s": idscrutin}).first()
    if participation is None:
        db.session.rollback()
        return erreur(403, "Vous n'êtes pas inscrit à ce scrutin")
    if participation.avote:
        db.session.rollback()
        return erreur(409, "Vous avez déjà voté pour ce scrutin")
    if not presence_valide():
        db.session.rollback()
        return erreur(403, "Présence non vérifiée : saisissez d'abord le code affiché dans la salle")

    emarge = db.session.execute(text("""
        UPDATE participation SET avote = TRUE
        WHERE idelecteur = :e AND idscrutin = :s AND avote IS NOT TRUE
    """), {"e": idelecteur, "s": idscrutin})
    if emarge.rowcount != 1:
        db.session.rollback()
        return erreur(409, "Vous avez déjà voté pour ce scrutin")

    db.session.execute(text("SELECT pg_advisory_xact_lock(:espace, :s)"), {"espace": VERROU_URNE, "s": idscrutin})
    precedente = db.session.execute(
        select(Urne.empreinte).where(Urne.idscrutin == idscrutin).order_by(Urne.position.desc()).limit(1)
    ).scalar()
    precedente = bytes(precedente) if precedente is not None else EMPREINTE_INITIALE
    empreinte = empreinte_entree(precedente, idscrutin, chiffre)
    db.session.add(Urne(
        idscrutin=idscrutin, bulletinchiffre=chiffre, empreinteprecedente=precedente, empreinte=empreinte,
    ))
    db.session.commit()

    session.pop("presence_validee_jusqua", None)  # une preuve de présence, un seul vote
    return jsonify({"recu": empreinte.hex()}), 201


def registre(idscrutin):
    """Registre public : de quoi vérifier son reçu et recompter."""
    scrutin = db.session.get(Scrutin, idscrutin)
    cle = db.session.get(CleScrutin, idscrutin)
    if scrutin is None or cle is None:
        return erreur(404, "Scrutin inconnu")

    comptes = db.session.execute(text("""
        SELECT count(*) AS inscrits, count(*) FILTER (WHERE avote) AS emargements
        FROM participation WHERE idscrutin = :s
    """), {"s": idscrutin}).mappings().one()
    choix = db.session.execute(
        text("SELECT idchoix, libelle FROM choix WHERE idscrutin = :s ORDER BY idchoix"), {"s": idscrutin}
    ).mappings().all()
    bulletins = db.session.execute(
        select(Urne).where(Urne.idscrutin == idscrutin).order_by(Urne.position)
    ).scalars().all()

    return jsonify({
        "idscrutin": idscrutin,
        "titre": scrutin.type,
        "statut": scrutin.statut,
        "ouvert": scrutin_ouvert(scrutin),
        "cle_bulletin": b64e(cle.clebulletinpublique),
        "empreinte_cle_bulletin": bulletin_crypto.empreinte(cle.clebulletinpublique),
        "nombre_verificateurs": cle.nombreverificateurs,
        "cle_bulletin_privee_publiee": b64e(cle.clebulletinpriveepubliee) if cle.clebulletinpriveepubliee else None,
        "empreinte_registre_publiee": bytes(cle.empreinteregistre).hex() if cle.empreinteregistre else None,
        "inscrits": comptes["inscrits"],
        "emargements": comptes["emargements"],
        "choix": [dict(c) for c in choix],
        "bulletins": [
            {
                "position": b.position,
                "bulletin_chiffre": b64e(b.bulletinchiffre),
                "empreinte_precedente": bytes(b.empreinteprecedente).hex(),
                "empreinte": bytes(b.empreinte).hex(),
            }
            for b in bulletins
        ],
    })

# recu

def verifier_recu():
    scrutins = db.session.execute(text("""
        SELECT s.idscrutin, s.type FROM scrutin s
        JOIN clescrutin c ON c.idscrutin = s.idscrutin
        ORDER BY s.datecloture DESC
    """)).mappings().all()
    return render_template("pages/verifier_recu.html", scrutins=scrutins)


# resultats

def resultats_organisateur(idscrutin):
    scrutin = db.session.get(Scrutin, idscrutin)
    if scrutin is None:
        abort(404)
    cle = db.session.get(CleScrutin, idscrutin)

    contexte = {"scrutin": scrutin, "etat": "en_cours"}
    if not scrutin_ouvert(scrutin):
        lignes = Resultat.query.filter_by(idscrutin=idscrutin).all()
        contexte["etat"] = "publie" if lignes else "en_attente"
        comptes = db.session.execute(text("""
            SELECT count(*) AS inscrits, count(*) FILTER (WHERE avote) AS emargements
            FROM participation WHERE idscrutin = :s
        """), {"s": idscrutin}).mappings().one()
        contexte.update(inscrits=comptes["inscrits"], emargements=comptes["emargements"])

        if lignes:
            listes = sorted((r for r in lignes if r.idchoix is not None), key=lambda r: (-r.voix, r.idchoix))
            blancs = next((r.voix for r in lignes if r.idchoix is None and r.libelle == "Blanc"), 0)
            nuls = next((r.voix for r in lignes if r.idchoix is None and r.libelle == "Nul"), 0)
            exprimes = sum(r.voix for r in listes)
            contexte.update(
                resultats=[{"libelle": r.libelle, "voix": r.voix,
                            "pourcentage": round(100 * r.voix / exprimes, 1) if exprimes else 0.0} for r in listes],
                blancs=blancs, nuls=nuls, exprimes=exprimes, bulletins=exprimes + blancs + nuls,
                empreinte_registre=bytes(cle.empreinteregistre).hex() if cle and cle.empreinteregistre else None,
                cle_publiee=bool(cle and cle.clebulletinpriveepubliee),
            )
    return render_template("pages/resultats_organisateur.html", **contexte)


# espaceverif

def verificateur():
    scrutins = db.session.execute(
        select(Scrutin).join(CleScrutin, CleScrutin.idscrutin == Scrutin.idscrutin).order_by(Scrutin.datecloture.desc())
    ).scalars().all()
    return render_template("pages/verificateur.html", scrutins=[
        {"idscrutin": s.idscrutin, "titre": s.type or f"Scrutin n°{s.idscrutin}", "ouvert": scrutin_ouvert(s)}
        for s in scrutins
    ])


def defi_publication(idscrutin):
    scrutin = db.session.get(Scrutin, idscrutin)
    cle = db.session.get(CleScrutin, idscrutin)
    if scrutin is None or cle is None:
        return erreur(404, "Scrutin inconnu")
    if scrutin_ouvert(scrutin):
        return erreur(403, "Le scrutin est encore ouvert")
    defi, chiffre = bulletin_crypto.creer_defi(bulletin_crypto.charger_cle_publique(cle.clebulletinpublique), idscrutin)
    session["defi_publication"] = {
        "idscrutin": idscrutin,
        "empreinte": hashlib.sha256(defi).hexdigest(),  # la session est lisible par le navigateur : jamais le défi lui-même
        "expire": int(time.time()) + DUREE_DEFI,
    }
    return jsonify({"defi": b64e(chiffre)})


def publier(idscrutin):
    donnees = lire_corps_json()
    if donnees is None:
        return erreur(400, "Requête JSON attendue")
    attendu = session.pop("defi_publication", None)  # usage unique
    if not attendu or attendu.get("idscrutin") != idscrutin or attendu.get("expire", 0) < time.time():
        return erreur(403, "Défi absent ou expiré : relancez la publication")
    try:
        reponse = b64d(donnees["reponse"])
    except (KeyError, ValueError):
        return erreur(400, "Paramètres invalides")
    if not hmac.compare_digest(hashlib.sha256(reponse).hexdigest(), attendu["empreinte"]):
        return erreur(403, "Toutes les parts de la clé sont nécessaires pour publier")
    try:
        publier_resultats({
            "idscrutin": idscrutin,
            "resultats": donnees.get("resultats"),
            "empreinte_registre": donnees.get("empreinte_registre"),
        })
    except ErreurPublication as e:
        db.session.rollback()
        return erreur(409, str(e))
    return jsonify({"message": "Résultats publiés"}), 201
