
from flask import render_template, abort, session, redirect, url_for

from app import db
from app.models.organisation_model import Scrutin
from app.models.scrutin_model import Participation
from app.models.vote_model import Resultat
from app.controllers.vote_controller import scrutin_ouvert


def afficher_mes_scrutins():
    idelecteur = session.get("idelecteur")

    if idelecteur is None:
        return redirect(url_for("main.loginpage"))

    scrutins = (
        db.session.query(Scrutin)
        .join(Participation, Participation.idscrutin == Scrutin.idscrutin)
        .filter(
            Participation.idelecteur == idelecteur,
            Participation.avote.is_(True)
        )
        .order_by(Scrutin.dateouverture.desc())
        .all()
    )

    return render_template(
        "pages/scrutins_perso.html",
        scrutins=scrutins
    )


def resultats_publies(idscrutin):
    """Résultats publiés par les vérificateurs (table Resultat), triés par voix.

    Les bulletins sont chiffrés : on ne peut plus les compter pendant le vote.
    Les résultats n'existent qu'après la clôture et le dépouillement.
    """
    lignes = Resultat.query.filter_by(idscrutin=idscrutin).all()
    listes = sorted((r for r in lignes if r.idchoix is not None), key=lambda r: (-r.voix, r.idchoix))
    blancs = sum(r.voix for r in lignes if r.idchoix is None and r.libelle == "Blanc")
    nuls = sum(r.voix for r in lignes if r.idchoix is None and r.libelle == "Nul")
    exprimes = sum(r.voix for r in listes)
    resultats = [
        {
            "libelle": r.libelle,
            "voix": r.voix,
            "pourcentage": round(r.voix / exprimes * 100, 1) if exprimes else 0,
        }
        for r in listes
    ]
    return {
        "publie": bool(lignes),
        "resultats": resultats,
        "total_bulletins": exprimes + blancs + nuls,
        "blancs": blancs,
        "nuls": nuls,
    }


def afficher_resultats_scrutin(idscrutin):
    idelecteur = session.get("idelecteur")

    if idelecteur is None:
        return redirect(url_for("main.loginpage"))

    scrutin = db.session.get(Scrutin, idscrutin)

    if scrutin is None:
        abort(404)

    participation = db.session.get(
        Participation,
        (idelecteur, idscrutin)
    )

    if participation is None or not participation.avote:
        abort(403)

    total_inscrits = Participation.query.filter_by(
        idscrutin=idscrutin
    ).count()

    nb_votants = Participation.query.filter_by(
        idscrutin=idscrutin,
        avote=True
    ).count()

    taux_participation = (
        round(nb_votants / total_inscrits * 100, 1)
        if total_inscrits else 0
    )

    # Pas de résultats en temps réel : rien avant la clôture et la publication.
    resultats = {"publie": False, "resultats": [], "total_bulletins": 0, "blancs": 0, "nuls": 0}
    if not scrutin_ouvert(scrutin):
        resultats = resultats_publies(idscrutin)

    return render_template(
        "pages/resultats_scrutin.html",
        scrutin=scrutin,
        en_cours=scrutin_ouvert(scrutin),
        total_inscrits=total_inscrits,
        nb_votants=nb_votants,
        taux_participation=taux_participation,
        url_retour=url_for("main.resultspage"),
        **resultats
    )
