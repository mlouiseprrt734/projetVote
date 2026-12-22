
import base64

from app.crypto import bulletin as bulletin_crypto


def b64e(octets: bytes) -> str:
    return base64.urlsafe_b64encode(octets).rstrip(b"=").decode()


def b64d(texte: str) -> bytes:
    return base64.urlsafe_b64decode(texte + "=" * (-len(texte) % 4))


class Electeur:

    def __init__(self, client, idscrutin: int):
        self.client = client
        self.idscrutin = idscrutin
        cles = client.get(f"/vote/scrutin/{idscrutin}/cles").get_json()
        self.cle_bulletin = bulletin_crypto.charger_cle_publique(b64d(cles["cle_bulletin"]))

    def corps(self, idchoix, idscrutin_chiffrement=None):
        chiffre = bulletin_crypto.chiffrer_bulletin(
            self.cle_bulletin, idscrutin_chiffrement or self.idscrutin, idchoix)
        return {"idscrutin": self.idscrutin, "bulletin_chiffre": b64e(chiffre)}

    def envoyer(self, idchoix, **options):
        return self.client.post("/vote", json=self.corps(idchoix, **options))

    def voter(self, idchoix):
        rep = self.envoyer(idchoix)
        assert rep.status_code == 201, rep.get_json()
        return rep.get_json()["recu"]
