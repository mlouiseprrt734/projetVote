from app import db

class CleScrutin(db.Model):
    __tablename__ = "clescrutin"

    idscrutin = db.Column(db.Integer, db.ForeignKey("scrutin.idscrutin"), primary_key=True)
    clebulletinpublique = db.Column(db.LargeBinary, nullable=False)
    nombreverificateurs = db.Column(db.Integer, nullable=False)
    clebulletinpriveepubliee = db.Column(db.LargeBinary)
    empreinteregistre = db.Column(db.LargeBinary)


class Urne(db.Model):
    __tablename__ = "urne"

    position = db.Column(db.BigInteger, primary_key=True)
    idscrutin = db.Column(db.Integer, db.ForeignKey("scrutin.idscrutin"), nullable=False)
    bulletinchiffre = db.Column(db.LargeBinary, nullable=False)
    empreinteprecedente = db.Column(db.LargeBinary, nullable=False)
    empreinte = db.Column(db.LargeBinary, nullable=False, unique=True)


class Resultat(db.Model):
    __tablename__ = "resultat"

    idscrutin = db.Column(db.Integer, db.ForeignKey("scrutin.idscrutin"), primary_key=True)
    libelle = db.Column(db.String(100), primary_key=True)
    idchoix = db.Column(db.Integer)
    voix = db.Column(db.Integer, nullable=False)
