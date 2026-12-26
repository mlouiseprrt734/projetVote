import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from outils.depouillement import ErreurDepouillement, assembler_parts, depouiller
from tests.client_vote import Electeur, b64d, b64e
from tests.conftest import connexion


def fermer(idscrutin):
    with connexion() as c:
        c.execute('UPDATE "Vote".scrutin SET statut = %s WHERE idscrutin = %s', ("Terminé", idscrutin))


def depouiller_scrutin(anonyme, parts, idscrutin):
    registre = anonyme.get(f"/vote/registre/{idscrutin}").get_json()
    cle = assembler_parts(parts[idscrutin], registre)
    return depouiller(registre, cle)


def voix(resultats):
    return {r["libelle"]: r["voix"] for r in resultats["resultats"]}


# ---------- Parcours normal ----------

def test_vote_complet_puis_depouillement(parts, connecter, anonyme):
    votes = {1: 1, 2: 1, 3: 2, 4: None, 5: 3}  # électeur -> choix (None = blanc)
    recus = [Electeur(connecter(e), 1).voter(c) for e, c in votes.items()]

    registre = anonyme.get("/vote/registre/1").get_json()
    assert [b["empreinte"] for b in registre["bulletins"]] == recus  # chaque électeur retrouve son reçu
    assert registre["emargements"] == 5

    fermer(1)
    r = depouiller_scrutin(anonyme, parts, 1)
    assert voix(r) == {"Liste A": 2, "Liste B": 1, "Liste C": 1, "Blanc": 1, "Nul": 0}
    assert r["bulletins"] == 5


def test_aucune_table_ne_relie_electeur_et_bulletin(parts, connecter):
    Electeur(connecter(1), 1).voter(2)
    with connexion() as c:
        colonnes = {table: [r[0] for r in c.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_schema = 'Vote' AND table_name = %s",
            (table,))] for table in ("urne", "participation")}
    assert not any("electeur" in col or "date" in col or "heure" in col or col == "ip" for col in colonnes["urne"])
    assert not any("bulletin" in col or "choix" in col for col in colonnes["participation"])


def test_le_serveur_ne_recoit_pas_le_choix_en_clair(parts, connecter):
    electeur = Electeur(connecter(1), 1)
    corps = electeur.corps(2)
    assert set(corps) == {"idscrutin", "bulletin_chiffre"}
    assert b'"choix"' not in b64d(corps["bulletin_chiffre"])


def test_recomptage_avec_cle_publiee(parts, connecter, anonyme):
    for e in (1, 2, 3):
        Electeur(connecter(e), 1).voter(1)
    fermer(1)
    r = depouiller_scrutin(anonyme, parts, 1)
    registre = anonyme.get("/vote/registre/1").get_json()
    assert depouiller(registre, b64d(r["cle_bulletin_privee"]))["resultats"] == r["resultats"]


# ---------- Droit de vote et présence ----------

def test_sans_authentification(parts, anonyme):
    assert anonyme.post("/vote", json={"idscrutin": 1, "bulletin_chiffre": "AA"}).status_code == 401


def test_sans_preuve_de_presence(parts, connecter):
    rep = Electeur(connecter(1, presence=False), 1).envoyer(1)
    assert rep.status_code == 403 and "Présence" in rep.get_json()["error"]


def test_preuve_de_presence_expiree(parts, app):
    client = app.test_client()
    with client.session_transaction() as s:
        s["idelecteur"] = 1
        s["presence_validee_jusqua"] = int(time.time()) - 1
    assert Electeur(client, 1).envoyer(1).status_code == 403


def test_une_preuve_de_presence_un_seul_vote(parts, connecter):
    client = connecter(1)
    Electeur(client, 1).voter(1)
    # La preuve a été consommée : pas de vote à un autre scrutin sans nouvelle preuve
    assert Electeur(client, 2).envoyer(4).status_code == 403


def test_electeur_non_inscrit(parts, base, connecter):
    assert Electeur(connecter(base["non_inscrit"]), 1).envoyer(1).status_code == 403


def test_scrutin_ferme(parts, connecter):
    assert Electeur(connecter(1), 3).envoyer(None).status_code == 403


def test_rien_n_est_enregistre_en_cas_de_refus(parts, connecter):
    Electeur(connecter(1, presence=False), 1).envoyer(1)
    with connexion() as c:
        assert c.execute('SELECT count(*) FROM "Vote".urne').fetchone()[0] == 0
        assert c.execute('SELECT count(*) FROM "Vote".participation WHERE avote').fetchone()[0] == 0


# ---------- Unicité du vote ----------

def test_double_vote_refuse(parts, connecter):
    client = connecter(1)
    Electeur(client, 1).voter(1)
    with client.session_transaction() as s:
        s["presence_validee_jusqua"] = int(time.time()) + 180
    assert Electeur(client, 1).envoyer(2).status_code == 409


@pytest.mark.parametrize("idelecteur", [1, 2, 3, 4, 5])
def test_plusieurs_telephones_en_meme_temps(parts, connecter, idelecteur):
    """Section 12 du sujet : votes simultanés du même électeur, lancés ensemble."""
    electeurs = [Electeur(connecter(idelecteur), 1) for _ in range(8)]
    corps = [e.corps(1) for e in electeurs]
    depart = threading.Barrier(len(electeurs))

    def envoyer(i):
        depart.wait()
        return electeurs[i].client.post("/vote", json=corps[i]).status_code

    with ThreadPoolExecutor(max_workers=len(electeurs)) as pool:
        statuts = list(pool.map(envoyer, range(len(electeurs))))
    assert statuts.count(201) == 1 and statuts.count(409) == 7
    with connexion() as c:
        assert c.execute('SELECT count(*) FROM "Vote".urne').fetchone()[0] == 1


def test_votes_simultanes_chaine_intacte(parts, connecter, anonyme):
    electeurs = [Electeur(connecter(e), 1) for e in range(1, 11)]
    corps = [e.corps(1) for e in electeurs]
    depart = threading.Barrier(len(electeurs))

    def envoyer(i):
        depart.wait()
        return electeurs[i].client.post("/vote", json=corps[i]).status_code

    with ThreadPoolExecutor(max_workers=10) as pool:
        assert list(pool.map(envoyer, range(10))) == [201] * 10
    fermer(1)
    assert voix(depouiller_scrutin(anonyme, parts, 1))["Liste A"] == 10


# ---------- Bulletins falsifiés ----------

def test_bulletin_mal_forme(parts, connecter):
    client = connecter(1)
    assert client.post("/vote", json={"idscrutin": 1, "bulletin_chiffre": b64e(b"choix=1")}).status_code == 400
    assert client.post("/vote", data="pas du json").status_code == 400
    with connexion() as c:
        assert c.execute('SELECT count(*) FROM "Vote".participation WHERE avote').fetchone()[0] == 0


def test_bulletin_pour_un_choix_inexistant_compte_nul(parts, connecter, anonyme):
    Electeur(connecter(1), 1).voter(999)
    Electeur(connecter(2), 1).voter(4)  # choix du scrutin 2
    fermer(1)
    assert voix(depouiller_scrutin(anonyme, parts, 1))["Nul"] == 2


def test_bulletin_chiffre_pour_un_autre_scrutin_compte_nul(parts, connecter, anonyme):
    rep = Electeur(connecter(1), 1).envoyer(1, idscrutin_chiffrement=2)
    assert rep.status_code == 201
    fermer(1)
    assert voix(depouiller_scrutin(anonyme, parts, 1))["Nul"] == 1


def test_bulletin_aleatoire_compte_nul(parts, connecter, anonyme):
    import secrets
    rep = connecter(1).post("/vote", json={"idscrutin": 1, "bulletin_chiffre": b64e(secrets.token_bytes(384))})
    assert rep.status_code == 201  # le serveur ne peut pas lire le bulletin, il l'accepte
    fermer(1)
    assert voix(depouiller_scrutin(anonyme, parts, 1))["Nul"] == 1


# ---------- Intégrité de l'urne ----------

def test_urne_en_ajout_seul(parts, connecter):
    import psycopg
    Electeur(connecter(1), 1).voter(1)
    with connexion() as c:
        with pytest.raises(psycopg.errors.RaiseException):
            c.execute('UPDATE "Vote".urne SET bulletinchiffre = bulletinchiffre')
        with pytest.raises(psycopg.errors.RaiseException):
            c.execute('DELETE FROM "Vote".urne')


def contourner_declencheur(requete):
    with connexion() as c:
        c.execute('ALTER TABLE "Vote".urne DISABLE TRIGGER trg_urne_ajout_seul')
        c.execute(requete)
        c.execute('ALTER TABLE "Vote".urne ENABLE TRIGGER trg_urne_ajout_seul')


def test_bulletin_modifie_detecte(parts, connecter, anonyme):
    for e, choix in ((1, 1), (2, 2)):
        Electeur(connecter(e), 1).voter(choix)
    # Un administrateur remplace le premier bulletin par une copie du second
    contourner_declencheur('UPDATE "Vote".urne SET bulletinchiffre = '
                           '(SELECT bulletinchiffre FROM "Vote".urne WHERE position = 2) WHERE position = 1')
    fermer(1)
    with pytest.raises(ErreurDepouillement, match="modifié"):
        depouiller_scrutin(anonyme, parts, 1)


def test_bulletin_supprime_detecte(parts, connecter, anonyme):
    for e in (1, 2, 3):
        Electeur(connecter(e), 1).voter(1)
    contourner_declencheur('DELETE FROM "Vote".urne WHERE position = 2')
    fermer(1)
    with pytest.raises(ErreurDepouillement, match="chaîne rompue"):
        depouiller_scrutin(anonyme, parts, 1)


def test_dernier_bulletin_supprime_detecte(parts, connecter, anonyme):
    """Supprimer le dernier bulletin laisse la chaîne intacte : c'est le décompte qui le révèle."""
    for e in (1, 2, 3):
        Electeur(connecter(e), 1).voter(1)
    contourner_declencheur('DELETE FROM "Vote".urne WHERE position = 3')
    fermer(1)
    with pytest.raises(ErreurDepouillement, match="manquants"):
        depouiller_scrutin(anonyme, parts, 1)


def test_bourrage_par_un_administrateur_detecte(parts, connecter, anonyme):
    """Un administrateur ajoute des bulletins en recalculant correctement la chaîne."""
    from app.crypto.registre import empreinte_entree
    electeur = Electeur(connecter(1), 1)
    electeur.voter(1)
    for _ in range(2):
        with connexion() as c:
            precedente = bytes(c.execute(
                'SELECT empreinte FROM "Vote".urne ORDER BY position DESC LIMIT 1').fetchone()[0])
            chiffre = b64d(electeur.corps(2)["bulletin_chiffre"])
            c.execute('INSERT INTO "Vote".urne (idscrutin, bulletinchiffre, empreinteprecedente, empreinte) '
                      'VALUES (1, %s, %s, %s)', (chiffre, precedente, empreinte_entree(precedente, 1, chiffre)))
    fermer(1)
    with pytest.raises(ErreurDepouillement, match="en trop"):
        depouiller_scrutin(anonyme, parts, 1)


# ---------- Clé de dépouillement ----------

def test_parts_manquantes_ou_melangees(parts, anonyme):
    fermer(1)
    registre = anonyme.get("/vote/registre/1").get_json()
    with pytest.raises(ErreurDepouillement, match="parts"):
        assembler_parts(parts[1][:2], registre)
    with pytest.raises(ErreurDepouillement, match="autre scrutin"):
        assembler_parts(parts[1][:2] + parts[2][2:], registre)


def test_cle_fausse_refusee(parts, anonyme):
    from app.crypto import bulletin as bc
    fermer(1)
    registre = anonyme.get("/vote/registre/1").get_json()
    with pytest.raises(ErreurDepouillement, match="ne correspond pas"):
        depouiller(registre, bc.exporter_cle_privee(bc.generer_cle_bulletin()))


def test_cle_privee_jamais_en_base(parts):
    with connexion() as c:
        publiee = c.execute('SELECT clebulletinpriveepubliee FROM "Vote".clescrutin WHERE idscrutin = 1').fetchone()[0]
    assert publiee is None


def test_publication_des_resultats(app, parts, connecter, anonyme):
    from outils.publier_resultats import publier
    Electeur(connecter(1), 1).voter(2)
    fermer(1)
    r = depouiller_scrutin(anonyme, parts, 1)
    with app.app_context():
        publier(r)
    with connexion() as c:
        lignes = dict(c.execute('SELECT libelle, voix FROM "Vote".resultat WHERE idscrutin = 1').fetchall())
    assert lignes["Liste B"] == 1
    registre = anonyme.get("/vote/registre/1").get_json()
    assert registre["empreinte_registre_publiee"] == r["empreinte_registre"]
    assert registre["cle_bulletin_privee_publiee"] is None  # pas publiée par défaut
    with app.app_context():
        publier(r, publier_cle=True)
    assert anonyme.get("/vote/registre/1").get_json()["cle_bulletin_privee_publiee"] == r["cle_bulletin_privee"]


def test_resultats_jamais_pendant_le_vote(app, parts, connecter, anonyme):
    from outils.publier_resultats import publier
    for e, choix in ((1, 1), (2, 1), (3, 2), (4, None)):
        Electeur(connecter(e), 1).voter(choix)
    page = anonyme.get("/detailscrutin/1/resultats").get_data(as_text=True)
    assert "Scrutin en cours" in page and "Liste A" not in page and "Inscrits" not in page

    fermer(1)
    page = anonyme.get("/detailscrutin/1/resultats").get_data(as_text=True)
    assert "En attente du dépouillement" in page and "Liste A" not in page

    r = depouiller_scrutin(anonyme, parts, 1)
    with app.app_context():
        publier(r)
    page = anonyme.get("/detailscrutin/1/resultats").get_data(as_text=True)
    assert "Liste A" in page and "66.7 %" in page and r["empreinte_registre"] in page
    assert anonyme.get("/detailscrutin/99/resultats").status_code == 404


# ---------- Pages ----------

def test_page_de_vote(parts, connecter, anonyme):
    assert "ballotpage.js" in anonyme.get("/ballotpage").get_data(as_text=True)  # simple page
    assert anonyme.get("/vote/scrutins").status_code == 401  # non connecté
    scrutins = {s["titre"]: s for s in connecter(1).get("/vote/scrutins").get_json()}
    assert set(scrutins) == {"Conseil étudiant", "Budget participatif"}  # pas l'ancien scrutin
    conseil = scrutins["Conseil étudiant"]
    assert conseil["pret"] and not conseil["a_vote"]
    assert [c["libelle"] for c in conseil["choix"]] == ["Liste A", "Liste B", "Liste C"]


def test_page_verifier_recu(parts, anonyme):
    page = anonyme.get("/verifier-recu").get_data(as_text=True)
    assert "Conseil étudiant" in page and "verifier_recu.js" in page


def test_parcours_presence_puis_vote(parts, app):
    """La route de présence de l'équipe ouvre le droit de voter."""
    client = app.test_client()
    with client.session_transaction() as s:
        s["idelecteur"] = 1
    rep = client.post("/verify-presence", json={"code": "1234", "latitude": 44.8075, "longitude": -0.6026},
                      environ_base={"REMOTE_ADDR": "127.0.0.1"})
    assert rep.status_code == 200
    assert Electeur(client, 1).envoyer(1).status_code == 201


# ---------- Espace vérificateur ----------

def repondre_defi(client, parts, idscrutin, anonyme):
    """Ce que fait la page : reconstituer la clé avec toutes les parts et lire le défi."""
    import json
    from pathlib import Path
    from app.crypto import bulletin as bc
    registre = anonyme.get(f"/vote/registre/{idscrutin}").get_json()
    cle = bc.charger_cle_privee(assembler_parts(parts[idscrutin], registre))
    rep = client.get(f"/verificateur/{idscrutin}/defi")
    assert rep.status_code == 200, rep.get_json()
    defi = cle.decrypt(b64d(rep.get_json()["defi"]), bc.oaep(idscrutin, bc.label_publication(idscrutin)))
    return b64e(defi)


def corps_publication(resultats, reponse):
    return {"reponse": reponse, "resultats": resultats["resultats"], "empreinte_registre": resultats["empreinte_registre"]}


def test_espace_verificateur_publie(app, parts, connecter, anonyme):
    for e, choix in ((1, 1), (2, 2), (3, None)):
        Electeur(connecter(e), 1).voter(choix)
    fermer(1)
    r = depouiller_scrutin(anonyme, parts, 1)
    verificateurs = app.test_client()
    reponse = repondre_defi(verificateurs, parts, 1, anonyme)
    rep = verificateurs.post("/verificateur/1/publier", json=corps_publication(r, reponse))
    assert rep.status_code == 201, rep.get_json()
    with connexion() as c:
        assert dict(c.execute('SELECT libelle, voix FROM "Vote".resultat WHERE idscrutin = 1').fetchall()) == \
            {"Liste A": 1, "Liste B": 1, "Liste C": 0, "Blanc": 1, "Nul": 0}
        assert c.execute('SELECT clebulletinpriveepubliee FROM "Vote".clescrutin WHERE idscrutin = 1').fetchone()[0] is None


def test_publication_sans_toutes_les_parts_refusee(app, parts, connecter, anonyme):
    Electeur(connecter(1), 1).voter(1)
    fermer(1)
    r = depouiller_scrutin(anonyme, parts, 1)
    client = app.test_client()
    assert client.post("/verificateur/1/publier", json=corps_publication(r, "AAAA")).status_code == 403  # sans défi
    client.get("/verificateur/1/defi")
    rep = client.post("/verificateur/1/publier", json=corps_publication(r, b64e(b"x" * 32)))  # mauvaise réponse
    assert rep.status_code == 403 and "parts" in rep.get_json()["error"]
    # Le défi a été consommé : même la bonne réponse à l'ancien défi est refusée
    reponse = repondre_defi(client, parts, 1, anonyme)
    client.get("/verificateur/1/defi")  # nouveau défi : l'ancienne réponse ne vaut plus
    assert client.post("/verificateur/1/publier", json=corps_publication(r, reponse)).status_code == 403


def test_publication_pendant_le_vote_refusee(app, parts):
    assert app.test_client().get("/verificateur/1/defi").status_code == 403


def test_resultats_incoherents_refuses(app, parts, connecter, anonyme):
    for e in (1, 2):
        Electeur(connecter(e), 1).voter(1)
    fermer(1)
    r = depouiller_scrutin(anonyme, parts, 1)
    client = app.test_client()

    gonfle = [dict(x, voix=x["voix"] + 5) if x["libelle"] == "Liste B" else x for x in r["resultats"]]
    rep = client.post("/verificateur/1/publier", json={**corps_publication(r, repondre_defi(client, parts, 1, anonyme)), "resultats": gonfle})
    assert rep.status_code == 409 and "total" in rep.get_json()["error"]

    invente = [x for x in r["resultats"] if x["libelle"] != "Liste C"] + [{"idchoix": 99, "libelle": "Liste Z", "voix": 0}]
    rep = client.post("/verificateur/1/publier", json={**corps_publication(r, repondre_defi(client, parts, 1, anonyme)), "resultats": invente})
    assert rep.status_code == 409 and "choix" in rep.get_json()["error"]


def test_urne_modifiee_apres_depouillement_refusee(app, parts, connecter, anonyme):
    from app.crypto.registre import empreinte_entree
    Electeur(connecter(1), 1).voter(1)
    fermer(1)
    r = depouiller_scrutin(anonyme, parts, 1)
    with connexion() as c:  # un administrateur ajoute un bulletin après le dépouillement
        precedente = bytes.fromhex(r["empreinte_registre"])
        chiffre = bytes(384)
        c.execute('INSERT INTO "Vote".urne (idscrutin, bulletinchiffre, empreinteprecedente, empreinte) VALUES (1, %s, %s, %s)',
                  (chiffre, precedente, empreinte_entree(precedente, 1, chiffre)))
    client = app.test_client()
    rep = client.post("/verificateur/1/publier", json=corps_publication(r, repondre_defi(client, parts, 1, anonyme)))
    assert rep.status_code == 409 and "changé" in rep.get_json()["error"]


def test_page_espace_verificateur(parts, anonyme):
    page = anonyme.get("/verificateur").get_data(as_text=True)
    assert "Conseil étudiant (en cours)" in page and "verificateur.js" in page
