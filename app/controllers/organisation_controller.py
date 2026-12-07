from flask import render_template, request, redirect, url_for, abort
from app import db
from app.models.autorise import Autorise
from app.models.lieu_model import Lieu
from app.models.scrutin_model import Scrutin
from app.models.organisation_model import Scrutin
from app.models.electeurs_model import Electeur
from app.models.scrutin_model import Participation, Choix, Bulletin
from datetime import date

def organisationpage():
    scrutins = Scrutin.query.order_by(Scrutin.dateouverture.desc()).all()
    return render_template("pages/organisationpage.html", scrutins=scrutins)

# def detailscrutin(idscrutin):
#     scrutin = db.session.get(Scrutin, idscrutin)
#     if scrutin is None:
#         abort(404)
#     return render_template("pages/detailscrutin.html", scrutin=scrutin)

def detailscrutin(idscrutin):
    scrutin = db.session.get(Scrutin, idscrutin)
    if scrutin is None:
        abort(404)

    #recup électeurs
    participations = (
        Participation.query
        .join(Electeur)
        .filter(Participation.idscrutin == idscrutin)
        .order_by(Electeur.nom)
        .all()
    )

    #recup les bulletins dde la bdd
    bulletins = (
        db.session.query(Bulletin, Choix.libelle)
        .join(Choix, db.and_(
                Bulletin.idchoix == Choix.idchoix,
                Bulletin.idscrutin == Choix.idscrutin
            )
        )
        .filter(Bulletin.idscrutin == idscrutin)
        .all()
    )

    return render_template(
        "pages/detailscrutin.html", scrutin=scrutin, participations=participations, bulletins=bulletins)

    lieux = (
      db.session.query(Lieu)
      .join(Autorise, Lieu.idlieu == Autorise.idlieu)
      .filter(Autorise.idscrutin == idscrutin)
      .all()
    )
    return render_template("pages/detailscrutin.html", scrutin=scrutin, lieux=lieux)

def creationscrutin():
    lieux = Lieu.query.order_by(Lieu.nom).all()
    erreur = None

    if request.method == "POST":
        titre = request.form.get("titre", "").strip()
        try:
            dateouverture = date.fromisoformat(request.form.get("date_debut", ""))
            datecloture = date.fromisoformat(request.form.get("date_fin", ""))
        except ValueError:
            erreur = "Veuillez saisir des dates valides."
        else:
            if not titre:
                erreur = "Le titre du scrutin est obligatoire."
            elif len(titre) > 50:
                erreur = "Le titre ne peut pas dépasser 50 caractères."
            elif dateouverture > datecloture:
                erreur = "La date de début doit être antérieure ou égale à la date de fin."

        try:
            ids_lieux = {int(value) for value in request.form.getlist("lieux")}
        except ValueError:
            ids_lieux = set()
            erreur = "La sélection des lieux est invalide."

        if erreur is None and not ids_lieux:
            erreur = "Veuillez sélectionner au moins un lieu."

        if erreur is None:
            lieux_selectionnes = Lieu.query.filter(Lieu.idlieu.in_(ids_lieux)).all()
            if len(lieux_selectionnes) != len(ids_lieux):
                erreur = "Un ou plusieurs lieux sélectionnés n'existent pas."
            else:
                scrutin = Scrutin(
                    type=titre,
                    dateouverture=dateouverture,
                    datecloture=datecloture,
                    statut="En cours",
                )
                db.session.add(scrutin)
                db.session.flush()
                db.session.add_all(
                    Autorise(idscrutin=scrutin.idscrutin, idlieu=lieu.idlieu)
                    for lieu in lieux_selectionnes
                )
                db.session.commit()
                return redirect(url_for("main.organisationpage"))

    return render_template(
        "pages/creationscrutin.html",
        lieux=lieux,
        erreur=erreur,
        lieux_selectionnes=request.form.getlist("lieux"),
    )

def updatescrutin(idscrutin):
    scrutin = db.session.get(Scrutin, idscrutin)
    if scrutin is None:
        abort(404)

    lieux = Lieu.query.order_by(Lieu.nom).all()
    lieux_selectionnes = {lieu.idlieu for lieu in scrutin.lieux}

    if request.method == "POST":
        try:
            ids_lieux = {int(value) for value in request.form.getlist("lieux")}
        except ValueError:
            return render_template(
                "pages/parametrescrutin.html",
                scrutin=scrutin,
                lieux=lieux,
                lieux_selectionnes=lieux_selectionnes,
                erreur="La sélection des lieux est invalide.",
            )

        if not ids_lieux:
            return render_template(
                "pages/parametrescrutin.html",
                scrutin=scrutin,
                lieux=lieux,
                lieux_selectionnes=set(),
                erreur="Veuillez sélectionner au moins un lieu.",
            )

        lieux_selectionnes = ids_lieux
        lieux_mis_a_jour = Lieu.query.filter(Lieu.idlieu.in_(ids_lieux)).all()
        if len(lieux_mis_a_jour) != len(ids_lieux):
            return render_template(
                "pages/parametrescrutin.html",
                scrutin=scrutin,
                lieux=lieux,
                lieux_selectionnes=lieux_selectionnes,
                erreur="Un ou plusieurs lieux sélectionnés n'existent pas.",
            )

        dateouverture = date.fromisoformat(request.form["dateouverture"])
        datecloture = date.fromisoformat(request.form["datecloture"])

        if dateouverture > datecloture :
            return render_template(
                "pages/parametrescrutin.html",
                scrutin=scrutin,
                lieux=lieux,
                lieux_selectionnes=lieux_selectionnes,
                erreur="La date d'ouverture doit précéder la date de clôture.",
            )
        elif datecloture < dateouverture :
            return render_template(
                "pages/parametrescrutin.html",
                scrutin=scrutin,
                lieux=lieux,
                lieux_selectionnes=lieux_selectionnes,
                erreur="La date de clôture doit être postérieure à la date d'ouverture.",
            )

        scrutin.type = request.form["type"]
        scrutin.dateouverture = dateouverture
        scrutin.datecloture = datecloture
        scrutin.statut = request.form["statut"]
        scrutin.lieux = lieux_mis_a_jour
        db.session.commit()
        return redirect(url_for("main.updatescrutin", idscrutin=scrutin.idscrutin))

    return render_template(
        "pages/parametrescrutin.html",
        scrutin=scrutin,
        lieux=lieux,
        lieux_selectionnes=lieux_selectionnes,
    )