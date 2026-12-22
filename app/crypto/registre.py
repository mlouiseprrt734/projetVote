import hashlib

EMPREINTE_INITIALE = bytes(32)

def empreinte_entree(precedente: bytes, idscrutin: int, chiffre: bytes) -> bytes:
    h = hashlib.sha256()
    for partie in (precedente, str(int(idscrutin)).encode(), chiffre):
        h.update(len(partie).to_bytes(4, "big"))  # préfixe de longueur : pas d'ambiguïté
        h.update(partie)
    return h.digest()
