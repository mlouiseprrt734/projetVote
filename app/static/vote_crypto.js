
const subtle = globalThis.crypto.subtle;
const encodeur = new TextEncoder();

// utilitaires

export function versBase64url(octets) {
    let binaire = "";
    for (const o of octets) binaire += String.fromCharCode(o);
    return btoa(binaire).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

export function depuisBase64url(texte) {
    const b64 = texte.replace(/-/g, "+").replace(/_/g, "/");
    const binaire = atob(b64 + "=".repeat((4 - (b64.length % 4)) % 4));
    return Uint8Array.from(binaire, (c) => c.charCodeAt(0));
}

export function versHex(octets) {
    return Array.from(octets, (o) => o.toString(16).padStart(2, "0")).join("");
}

export function depuisHex(texte) {
    return Uint8Array.from(texte.match(/../g) || [], (h) => parseInt(h, 16));
}

function concat(...tableaux) {
    const resultat = new Uint8Array(tableaux.reduce((n, t) => n + t.length, 0));
    let position = 0;
    for (const t of tableaux) {
        resultat.set(t, position);
        position += t.length;
    }
    return resultat;
}

function longueur4(n) {
    return new Uint8Array([n >>> 24, (n >>> 16) & 0xff, (n >>> 8) & 0xff, n & 0xff]);
}

// bulletin

export const TAILLE_CLAIR = 128;

export function labelScrutin(idscrutin) {
    return encodeur.encode(`vote-u/bulletin/v2/scrutin/${Number(idscrutin)}`);
}

export function encoderBulletin(idscrutin, idchoix) {
    const contenu = encodeur.encode(JSON.stringify({ scrutin: Number(idscrutin), choix: idchoix }));
    if (contenu.length > TAILLE_CLAIR) throw new Error("bulletin trop long");
    return concat(contenu, new Uint8Array(TAILLE_CLAIR - contenu.length));
}

export async function chiffrerBulletin(clePubliqueSpki, idscrutin, idchoix) {
    const cle = await subtle.importKey("spki", clePubliqueSpki, { name: "RSA-OAEP", hash: "SHA-256" }, false, ["encrypt"]);
    const chiffre = await subtle.encrypt(
        { name: "RSA-OAEP", label: labelScrutin(idscrutin) }, cle, encoderBulletin(idscrutin, idchoix));
    return new Uint8Array(chiffre);
}

// dépouillement

export function labelPublication(idscrutin) {
    return encodeur.encode(`vote-u/publication/v1/scrutin/${Number(idscrutin)}`);
}

// recombine les parts des vérificateurs
export function reconstituerCle(parts) {
    if (parts.length < 2 || new Set(parts.map((p) => p.length)).size !== 1) throw new Error("parts incohérentes");
    const cle = new Uint8Array(parts[0].length);
    for (const part of parts) part.forEach((o, i) => { cle[i] ^= o; });
    return cle;
}

// clé privée importée 
export async function importerClePrivee(pkcs8) {
    return subtle.importKey("pkcs8", pkcs8, { name: "RSA-OAEP", hash: "SHA-256" }, false, ["decrypt"]);
}

// vérifie que la clé reconstituée correspond à la clé publique du scrutin
export async function cleCorrespond(clePrivee, clePubliqueSpki) {
    const publique = await subtle.importKey("spki", clePubliqueSpki, { name: "RSA-OAEP", hash: "SHA-256" }, false, ["encrypt"]);
    const essai = globalThis.crypto.getRandomValues(new Uint8Array(32));
    const label = encodeur.encode("vote-u/verification-cle");
    try {
        const chiffre = await subtle.encrypt({ name: "RSA-OAEP", label }, publique, essai);
        const clair = new Uint8Array(await subtle.decrypt({ name: "RSA-OAEP", label }, clePrivee, chiffre));
        return clair.length === essai.length && clair.every((o, i) => o === essai[i]);
    } catch {
        return false;
    }
}


export async function dechiffrerBulletin(clePrivee, idscrutin, chiffre) {
    const clair = new Uint8Array(await subtle.decrypt({ name: "RSA-OAEP", label: labelScrutin(idscrutin) }, clePrivee, chiffre));
    let fin = clair.length;
    while (fin > 0 && clair[fin - 1] === 0) fin--;
    const contenu = JSON.parse(new TextDecoder().decode(clair.slice(0, fin)));
    if (contenu === null || typeof contenu !== "object" || contenu.scrutin !== Number(idscrutin)) {
        throw new Error("bulletin d'un autre scrutin");
    }
    if (contenu.choix !== null && !Number.isInteger(contenu.choix)) throw new Error("choix mal formé");
    return contenu;
}

export async function repondreDefi(clePrivee, idscrutin, defiChiffre) {
    return new Uint8Array(await subtle.decrypt({ name: "RSA-OAEP", label: labelPublication(idscrutin) }, clePrivee, defiChiffre));
}


// Empreinte d'une entrée de l'urne
export async function empreinteEntree(precedente, idscrutin, chiffre) {
    const morceaux = [];
    for (const p of [precedente, encodeur.encode(String(Number(idscrutin))), chiffre]) {
        morceaux.push(longueur4(p.length), p);
    }
    return new Uint8Array(await subtle.digest("SHA-256", concat(...morceaux)));
}
