
import os
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import psycopg
import pytest

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))

CONFIG = {
    "DB_HOST": os.environ.get("TEST_DB_HOST", "localhost"),
    "DB_PORT": os.environ.get("TEST_DB_PORT", "5432"),
    "DB_USER": os.environ.get("TEST_DB_USER", "postgres"),
    "DB_PASSWORD": os.environ.get("TEST_DB_PASSWORD", "postgres"),
    "DB_NAME": os.environ.get("TEST_DB_NAME", "vote_test"),
}
if not CONFIG["DB_NAME"].endswith("_test"):
    raise RuntimeError("Le nom de la base de test doit finir par _test : elle est effacée à chaque test")
os.environ.update(CONFIG)
os.environ["FLASK_SECRET_KEY"] = "cle-de-test-uniquement"


def connexion(base=None):
    return psycopg.connect(
        host=CONFIG["DB_HOST"], port=CONFIG["DB_PORT"], user=CONFIG["DB_USER"],
        password=CONFIG["DB_PASSWORD"], dbname=base or CONFIG["DB_NAME"], autocommit=True,
    )


@pytest.fixture(scope="session")
def app():
    try:
        with connexion("postgres") as c:
            if not c.execute("SELECT 1 FROM pg_database WHERE datname = %s", (CONFIG["DB_NAME"],)).fetchone():
                c.execute(f'CREATE DATABASE "{CONFIG["DB_NAME"]}"')
    except psycopg.OperationalError as e:
        pytest.skip(f"PostgreSQL de test inaccessible : {e}")

    from app import create_app
    application = create_app()
    application.config["TESTING"] = True
    return application


AUJOURDHUI = date.today()


@pytest.fixture
def base(app):
    """Schéma neuf + jeu de données. Renvoie les identifiants utiles."""
    return reinitialiser_base(app)


def reinitialiser_base(app):
    from app import db
    with app.app_context():
        db.session.remove()
        db.engine.dispose()

    with connexion() as c:
        c.execute('DROP SCHEMA IF EXISTS "Vote" CASCADE')
        c.execute((RACINE / "creation_tables.sql").read_text(encoding="utf-8"))
        c.execute('SET search_path TO "Vote"')
        c.execute("INSERT INTO Ville VALUES ('33400', 'Talence')")
        c.execute("INSERT INTO Lieu (nom, codePostal) VALUES ('Campus Talence', '33400')")
        for type_, debut, fin, statut in [
            ("Conseil étudiant", AUJOURDHUI - timedelta(days=1), AUJOURDHUI + timedelta(days=1), "En cours"),
            ("Budget participatif", AUJOURDHUI - timedelta(days=1), AUJOURDHUI + timedelta(days=1), "En cours"),
            ("Ancien scrutin", AUJOURDHUI - timedelta(days=30), AUJOURDHUI - timedelta(days=20), "Terminé"),
        ]:
            c.execute("INSERT INTO Scrutin (type, dateOuverture, dateCloture, statut) VALUES (%s, %s, %s, %s)",
                      (type_, debut, fin, statut))
        for libelle, s in [("Liste A", 1), ("Liste B", 1), ("Liste C", 1), ("Projet A", 2), ("Projet B", 2)]:
            c.execute("INSERT INTO Choix (libelle, idScrutin) VALUES (%s, %s)", (libelle, s))
        for nom in ["Alice", "Bruno", "Chloé", "David", "Emma", "Farid", "Gaëlle", "Hugo", "Inès", "Jules", "Karim", "Léa"]:
            c.execute("INSERT INTO Electeur (nom, prenom, email) VALUES (%s, 'Test', %s)", (nom, f"{nom.lower()}@exemple.fr"))
        for e in range(1, 12):  # électeurs 1 à 11 inscrits au scrutin 1, le 12 n'est inscrit nulle part
            c.execute("INSERT INTO Participation (idElecteur, idScrutin, aVote) VALUES (%s, 1, FALSE)", (e,))
        c.execute("INSERT INTO Participation (idElecteur, idScrutin, aVote) VALUES (1, 2, FALSE)")
        c.execute("INSERT INTO Participation (idElecteur, idScrutin, aVote) VALUES (1, 3, FALSE)")
        for s in (1, 2, 3):
            c.execute("INSERT INTO Autorise VALUES (%s, 1)", (s,))
    return {"scrutin": 1, "autre_scrutin": 2, "scrutin_ferme": 3, "choix": [1, 2, 3], "non_inscrit": 12}


@pytest.fixture
def parts(app, base, tmp_path):
    """Cérémonie des clés pour les scrutins 1, 2 et 3 (3 vérificateurs)."""
    from outils.ceremonie_cles import ceremonie
    with app.app_context():
        return {s: ceremonie(s, 3, tmp_path / f"parts{s}")["fichiers"] for s in (1, 2, 3)}


@pytest.fixture
def connecter(app):
    """Renvoie un client de test dont la session est celle d'un électeur authentifié."""
    def _connecter(idelecteur, presence=True):
        client = app.test_client()
        with client.session_transaction() as s:
            s["idelecteur"] = idelecteur
            if presence:
                s["presence_validee_jusqua"] = int(time.time()) + 180
        return client
    return _connecter


@pytest.fixture
def anonyme(app):
    return app.test_client()
