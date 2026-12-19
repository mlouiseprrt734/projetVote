import * as vc from "./vote_crypto.js";

// Le reçu arrive dans le fragment de l'adresse (#scrutin=1&recu=…)
const parametres = new URLSearchParams(location.hash.slice(1));
const champScrutin = document.getElementById("scrutin");
const champRecu = document.getElementById("recu");
const zone = document.getElementById("resultat-recu");

if (champScrutin && parametres.get("scrutin")) champScrutin.value = parametres.get("scrutin");
if (champRecu && parametres.get("recu")) champRecu.value = parametres.get("recu");
history.replaceState(null, "", location.pathname);  // retire le reçu de la barre d'adresse

function afficher(classe, titre, ...lignes) {
    zone.className = "recu-resultat " + classe;
    const t = document.createElement("strong");
    t.textContent = titre;
    zone.replaceChildren(t, ...lignes.map((l) => {
        const p = document.createElement("p");
        p.textContent = l;
        return p;
    }));
    zone.hidden = false;
}

async function verifier(evenement) {
    evenement.preventDefault();
    const idscrutin = Number(champScrutin.value);
    const recu = champRecu.value.toLowerCase().replace(/[^0-9a-f]/g, "");
    if (recu.length !== 64) {
        afficher("recu-erreur", "Reçu incomplet", "Un reçu fait 64 caractères. Vérifiez que vous l'avez copié en entier.");
        return;
    }
    afficher("", "Vérification en cours…");

    let registre;
    try {
        const reponse = await fetch(`/vote/registre/${idscrutin}`, { credentials: "omit", cache: "no-store" });
        if (!reponse.ok) throw new Error();
        registre = await reponse.json();
    } catch {
        afficher("recu-erreur", "Registre indisponible", "Réessayez dans un instant.");
        return;
    }

    // recalcul de la chaîne d'empreintes pour vérifier que le reçu est bien dans l'urne et que l'urne n'a pas été modifiée depuis le dépôt du bulletin
    let precedente = new Uint8Array(32);
    // Rang dans l'urne (1, 2, 3…) : la colonne « position » de la base est un compteur
    // qui peut avoir des trous, on ne l'affiche pas à l'électeur.
    let position = null;
    for (const [indice, b] of registre.bulletins.entries()) {
        const rang = indice + 1;
        const calculee = await vc.empreinteEntree(precedente, idscrutin, vc.depuisBase64url(b.bulletin_chiffre));
        if (vc.versHex(precedente) !== b.empreinte_precedente || vc.versHex(calculee) !== b.empreinte) {
            afficher("recu-erreur", "Anomalie dans l'urne",
                `La chaîne d'empreintes est rompue au bulletin n°${rang} : un bulletin a été modifié, supprimé ou déplacé.`,
                "Signalez-le à la commission électorale.");
            return;
        }
        if (b.empreinte === recu) position = rang;
        precedente = calculee;
    }

    if (position === null) {
        afficher("recu-erreur", "Reçu introuvable",
            "Aucun bulletin de cette urne ne correspond à ce reçu.",
            "Vérifiez le scrutin choisi et le reçu. S'ils sont corrects, signalez-le à la commission électorale en gardant votre reçu.");
        return;
    }

    const lignes = [
        `Votre bulletin est dans l'urne (bulletin n°${position} sur ${registre.bulletins.length}) et n'a pas été modifié depuis son dépôt.`,
    ];
    const publiee = registre.empreinte_registre_publiee;
    if (publiee && publiee === vc.versHex(precedente)) {
        lignes.push("Le résultat publié a été calculé sur cette urne : votre bulletin a été compté.");
    } else if (publiee) {
        afficher("recu-erreur", "Urne différente de celle dépouillée",
            ...lignes, "Mais l'urne actuelle ne correspond pas à celle qui a servi au résultat publié. Signalez-le à la commission électorale.");
        return;
    } else {
        lignes.push("Le résultat n'est pas encore publié : revenez après le dépouillement pour vérifier qu'il a été compté.");
    }
    afficher("recu-ok", "Bulletin trouvé", ...lignes);
}

document.getElementById("form-recu")?.addEventListener("submit", verifier);
