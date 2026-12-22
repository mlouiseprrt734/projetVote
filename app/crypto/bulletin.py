
import hashlib
import json
import secrets

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

TAILLE_CLE_BITS = 3072
TAILLE_CLAIR = 128  # tous les bulletins ont la même taille, quel que soit le choix
TAILLE_CHIFFRE = TAILLE_CLE_BITS // 8  # 384 octets


class BulletinIllisible(ValueError):
    """Bulletin impossible à déchiffrer ou mal formé : compté comme nul."""


def label_scrutin(idscrutin: int) -> bytes:
    return f"vote-u/bulletin/v2/scrutin/{int(idscrutin)}".encode()


def label_publication(idscrutin: int) -> bytes:
    """Label distinct de celui des bulletins : un défi ne peut pas passer pour un bulletin."""
    return f"vote-u/publication/v1/scrutin/{int(idscrutin)}".encode()


def oaep(idscrutin: int, label: bytes | None = None):
    return padding.OAEP(
        mgf=padding.MGF1(algorithm=hashes.SHA256()),
        algorithm=hashes.SHA256(),
        label=label if label is not None else label_scrutin(idscrutin),
    )


def creer_defi(cle_publique, idscrutin: int) -> tuple[bytes, bytes]:
    """Défi de publication : seul qui a reconstitué la clé privée (toutes les parts) peut le lire.
    Renvoie (défi en clair, défi chiffré)."""
    defi = secrets.token_bytes(32)
    return defi, cle_publique.encrypt(defi, oaep(idscrutin, label_publication(idscrutin)))


# clés

def generer_cle_bulletin():
    return rsa.generate_private_key(public_exponent=65537, key_size=TAILLE_CLE_BITS)


def exporter_cle_publique(cle_publique) -> bytes:
    """Format SPKI (DER), importable par WebCrypto."""
    return cle_publique.public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )


def charger_cle_publique(der: bytes):
    return serialization.load_der_public_key(der)


def exporter_cle_privee(cle_privee) -> bytes:
    return cle_privee.private_bytes(
        serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )


def charger_cle_privee(der: bytes):
    return serialization.load_der_private_key(der, password=None)


def empreinte(donnees: bytes) -> str:
    return hashlib.sha256(donnees).hexdigest()


#partage clé

def decouper_cle(cle_privee_brute: bytes, nombre: int) -> list[bytes]:
    if nombre < 2:
        raise ValueError("il faut au moins deux vérificateurs")
    parts = [secrets.token_bytes(len(cle_privee_brute)) for _ in range(nombre - 1)]
    derniere = bytearray(cle_privee_brute)
    for part in parts:
        for i, octet in enumerate(part):
            derniere[i] ^= octet
    parts.append(bytes(derniere))
    return parts


def reconstituer_cle(parts: list[bytes]) -> bytes:
    if len(parts) < 2 or len({len(p) for p in parts}) != 1:
        raise ValueError("parts incomplètes ou incohérentes")
    cle = bytearray(len(parts[0]))
    for part in parts:
        for i, octet in enumerate(part):
            cle[i] ^= octet
    return bytes(cle)


# bulletin

def encoder_bulletin(idscrutin: int, idchoix: int | None) -> bytes:
    """idchoix = None pour un vote blanc. Complété par des zéros à taille fixe."""
    contenu = json.dumps({"scrutin": int(idscrutin), "choix": idchoix}, separators=(",", ":")).encode()
    if len(contenu) > TAILLE_CLAIR:
        raise ValueError("bulletin trop long")
    return contenu + bytes(TAILLE_CLAIR - len(contenu))


def chiffrer_bulletin(cle_publique, idscrutin: int, idchoix: int | None) -> bytes:
    """Utilisé par les tests ; dans l'application, le chiffrement se fait dans le navigateur."""
    return cle_publique.encrypt(encoder_bulletin(idscrutin, idchoix), oaep(idscrutin))


def dechiffrer_bulletin(cle_privee, idscrutin: int, chiffre: bytes) -> dict:
    if len(chiffre) != TAILLE_CHIFFRE:
        raise BulletinIllisible("taille incorrecte")
    try:
        clair = cle_privee.decrypt(chiffre, oaep(idscrutin))
        contenu = json.loads(clair.rstrip(b"\x00"))
    except Exception as erreur:
        raise BulletinIllisible("déchiffrement impossible") from erreur
    if not isinstance(contenu, dict) or contenu.get("scrutin") != int(idscrutin):
        raise BulletinIllisible("bulletin d'un autre scrutin")
    choix = contenu.get("choix")
    if choix is not None and (not isinstance(choix, int) or isinstance(choix, bool)):
        raise BulletinIllisible("choix mal formé")
    return contenu
