// Exécute le module du navigateur (app/static/vote_crypto.js) sous Node.js,
// pour que les tests Python vérifient ses résultats avec la bibliothèque
// `cryptography`. Entrée et sortie en JSON (base64url).
//   node tests/interop_js.mjs chiffrer   {"cle_bulletin", "idscrutin", "idchoix"}
//   node tests/interop_js.mjs empreinte  {"precedente" (hex), "idscrutin", "chiffre"}
//   node tests/interop_js.mjs depouiller {"parts": [...], "cle_bulletin", "idscrutin", "bulletins": [...], "defi"}
import * as vc from "../app/static/vote_crypto.js";

const [, , commande] = process.argv;
let entree = "";
for await (const morceau of process.stdin) entree += morceau;
const donnees = JSON.parse(entree);
const b = vc.depuisBase64url;

let sortie;
if (commande === "chiffrer") {
    const chiffre = await vc.chiffrerBulletin(b(donnees.cle_bulletin), donnees.idscrutin, donnees.idchoix);
    sortie = { chiffre: vc.versBase64url(chiffre) };
} else if (commande === "empreinte") {
    const e = await vc.empreinteEntree(vc.depuisHex(donnees.precedente), donnees.idscrutin, b(donnees.chiffre));
    sortie = { empreinte: vc.versHex(e) };
} else if (commande === "depouiller") {
    const cle = await vc.importerClePrivee(vc.reconstituerCle(donnees.parts.map(b)));
    const choix = [];
    for (const c of donnees.bulletins) {
        try {
            choix.push((await vc.dechiffrerBulletin(cle, donnees.idscrutin, b(c))).choix);
        } catch {
            choix.push("nul");
        }
    }
    sortie = {
        cle_correspond: await vc.cleCorrespond(cle, b(donnees.cle_bulletin)),
        choix,
        reponse_defi: vc.versBase64url(await vc.repondreDefi(cle, donnees.idscrutin, b(donnees.defi))),
    };
} else {
    throw new Error("commande inconnue : " + commande);
}
process.stdout.write(JSON.stringify(sortie));
