from flask import jsonify, render_template, abort, redirect, session, url_for
from app.models.scrutin_model import Choix, Scrutin
from app.models.electeurs_model import Electeur
from app import db

def loginpage():
    return render_template("pages/loginpage.html")

def registerpage():
    return render_template("pages/registerpage.html")

def homepage():
    return render_template("pages/homepage.html")

def navigation():
    idelecteur = session.get("idelecteur")
    if idelecteur is None:
        return redirect(url_for("main.loginpage"))

    electeur = db.session.get(Electeur, idelecteur)
    if electeur is None:
        session.pop("idelecteur", None)
        return redirect(url_for("main.loginpage"))

    return render_template("pages/navigation.html", prenom=electeur.prenom)

def ballotpage():
    scrutins = Scrutin.query.order_by(Scrutin.dateouverture).all()
    return render_template("pages/ballotpage.html", scrutins=scrutins)

def resultspage():
    return render_template("pages/resultspage.html")

def organisationpage():
    return render_template("pages/organisationpage.html")

def creationscrutin():
    return render_template("pages/creationscrutin.html")

def detailscrutin():
    return render_template("pages/detailscrutin.html")

def parametrescrutin():
    return render_template("pages/parametrescrutin.html")

def RGPDpage():
    return render_template("pages/RGPDpage.html")

def presence_control(idscrutin):
    scrutin = db.session.get(Scrutin, idscrutin)
    if scrutin is None:
        abort(404)
    return render_template("pages/presence_control.html", scrutin=scrutin)

def displayTOTP():
    return render_template("pages/displayTOTP.html")

def voteballotpage(idscrutin):
    scrutin = db.session.get(Scrutin, idscrutin)
    if scrutin is None:
        abort(404)
    choix = Choix.query.filter_by(idscrutin=idscrutin).order_by(Choix.idchoix).all()
    return render_template("pages/voteballotpage.html", scrutin=scrutin, choix=choix)