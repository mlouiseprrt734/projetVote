from app import db

class Scrutin(db.Model):
    __tablename__ = "scrutin"

    idscrutin = db.Column(db.Integer, primary_key=True)
    type = db.Column(db.String(50))
    dateouverture = db.Column(db.Date)
    datecloture = db.Column(db.Date)
    statut = db.Column(db.String(50))


class Choix(db.Model):
    __tablename__ = "choix"

    idchoix = db.Column(db.Integer, primary_key=True)
    libelle = db.Column(db.String(50))
    idscrutin = db.Column(db.Integer, db.ForeignKey("scrutin.idscrutin"), nullable=False)