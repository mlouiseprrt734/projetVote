import json
import secrets
import shutil
import subprocess
from pathlib import Path

import pytest

from app.crypto import bulletin as bc
from app.crypto.registre import empreinte_entree
from tests.client_vote import b64d, b64e

RACINE = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def cle():
    return bc.generer_cle_bulletin()


# ---------- Bulletin ----------

def test_bulletin_chiffre_puis_dechiffre(cle):
    chiffre = bc.chiffrer_bulletin(cle.public_key(), 1, 2)
    assert bc.dechiffrer_bulletin(cle, 1, chiffre) == {"scrutin": 1, "choix": 2}


def test_bulletin_chiffre_de_taille_fixe(cle):
    tailles = {len(bc.chiffrer_bulletin(cle.public_key(), 1, choix)) for choix in (None, 1, 12345)}
    assert tailles == {bc.TAILLE_CHIFFRE}


def test_deux_chiffrements_du_meme_choix_different(cle):
    """RSA-OAEP est probabiliste : on ne peut pas deviner un choix en le chiffrant soi-même."""
    assert bc.chiffrer_bulletin(cle.public_key(), 1, 2) != bc.chiffrer_bulletin(cle.public_key(), 1, 2)


def test_bulletin_lie_au_scrutin(cle):
    chiffre = bc.chiffrer_bulletin(cle.public_key(), 1, 2)
    with pytest.raises(bc.BulletinIllisible):
        bc.dechiffrer_bulletin(cle, 2, chiffre)


def test_bulletin_modifie_illisible(cle):
    chiffre = bytearray(bc.chiffrer_bulletin(cle.public_key(), 1, 2))
    chiffre[100] ^= 1
    with pytest.raises(bc.BulletinIllisible):
        bc.dechiffrer_bulletin(cle, 1, bytes(chiffre))


def test_parts_de_cle(cle):
    brute = bc.exporter_cle_privee(cle)
    parts = bc.decouper_cle(brute, 3)
    assert bc.reconstituer_cle(parts) == brute
    assert bc.reconstituer_cle(parts[:2]) != brute  # il manque une part : clé fausse
    assert all(p != brute for p in parts)


# ---------- Module du navigateur (exécuté sous Node.js) ----------

def node(commande, donnees):
    resultat = subprocess.run(
        ["node", str(RACINE / "tests" / "interop_js.mjs"), commande],
        input=json.dumps(donnees), capture_output=True, text=True, check=True, cwd=RACINE,
    )
    return json.loads(resultat.stdout)


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js absent")
def test_navigateur_chiffre_dechiffre_par_cryptography(cle):
    publique = b64e(bc.exporter_cle_publique(cle.public_key()))
    for choix in (3, None):
        c = node("chiffrer", {"cle_bulletin": publique, "idscrutin": 7, "idchoix": choix})
        assert bc.dechiffrer_bulletin(cle, 7, b64d(c["chiffre"])) == {"scrutin": 7, "choix": choix}


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js absent")
def test_navigateur_meme_empreinte_que_le_serveur():
    precedente, chiffre = secrets.token_bytes(32), secrets.token_bytes(384)
    attendu = empreinte_entree(precedente, 12, chiffre).hex()
    obtenu = node("empreinte", {"precedente": precedente.hex(), "idscrutin": 12, "chiffre": b64e(chiffre)})["empreinte"]
    assert obtenu == attendu


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js absent")
def test_navigateur_depouille_comme_le_serveur(cle):
    """Espace vérificateur : parts recombinées, bulletins déchiffrés et défi lu dans le navigateur."""
    parts = bc.decouper_cle(bc.exporter_cle_privee(cle), 3)
    publique = cle.public_key()
    bulletins = [bc.chiffrer_bulletin(publique, 4, 1), bc.chiffrer_bulletin(publique, 4, None),
                 bc.chiffrer_bulletin(publique, 5, 1), secrets.token_bytes(384)]
    defi, defi_chiffre = bc.creer_defi(publique, 4)
    r = node("depouiller", {"parts": [b64e(p) for p in parts], "cle_bulletin": b64e(bc.exporter_cle_publique(publique)),
                            "idscrutin": 4, "bulletins": [b64e(c) for c in bulletins], "defi": b64e(defi_chiffre)})
    assert r["cle_correspond"] is True
    assert r["choix"] == [1, None, "nul", "nul"]  # autre scrutin et bulletin aléatoire : nuls
    assert b64d(r["reponse_defi"]) == defi


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js absent")
def test_navigateur_detecte_une_mauvaise_cle(cle):
    autre = bc.generer_cle_bulletin()
    parts = bc.decouper_cle(bc.exporter_cle_privee(autre), 2)
    _, defi_chiffre = bc.creer_defi(autre.public_key(), 1)
    r = node("depouiller", {"parts": [b64e(p) for p in parts], "cle_bulletin": b64e(bc.exporter_cle_publique(cle.public_key())),
                            "idscrutin": 1, "bulletins": [], "defi": b64e(defi_chiffre)})
    assert r["cle_correspond"] is False


def test_defi_illisible_sans_la_cle_et_distinct_d_un_bulletin(cle):
    defi, chiffre = bc.creer_defi(cle.public_key(), 1)
    with pytest.raises(bc.BulletinIllisible):
        bc.dechiffrer_bulletin(cle, 1, chiffre)  # un défi ne passe pas pour un bulletin
    assert cle.decrypt(chiffre, bc.oaep(1, bc.label_publication(1))) == defi
