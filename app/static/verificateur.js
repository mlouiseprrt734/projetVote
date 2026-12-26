import * as vc from "./vote_crypto.js";

const $ = (id) => document.getElementById(id);
let clePrivee = null;
let resultats = null;

function element(balise, texte, classe) {
    const e = document.createElement(balise);
    e.textContent = texte;
    if (classe) e.className = classe;
    return e;
}

function message(classe, texte) {
    const zone = $("message");
    zone.className = "recu-resultat " + classe;
    zone.textContent = texte;
    zone.hidden = false;
}

async function lireParts() {
    const lues = [];
    const liste = $("liste-parts");
    liste.replaceChildren();
    for (const fichier of $("parts").files) {
        try {
            const part = JSON.parse(await fichier.text());
            if (!part.part || !part.numero) throw new Error();
            lues.push(part);
            liste.append(element("li", `Part n°${part.numero} sur ${part.total} reçue`, "verif-ok"));
        } catch {
            lues.push(null);
            liste.append(element("li", `${fichier.name} : ce n'est pas un fichier de part`, "verif-ko"));
        }
    }
    return lues;
}

$("parts")?.addEventListener("change", lireParts);


class Arret extends Error {}

function controle(reussi, texteReussi, texteEchec) {
    $("liste-controles").append(element("li", reussi ? texteReussi : texteEchec, reussi ? "verif-ok" : "verif-ko"));
    if (!reussi) throw new Arret(texteEchec);
}

async function depouiller(evenement) {
    evenement.preventDefault();
    const idscrutin = Number($("scrutin").value);
    const parts = await lireParts();
    clePrivee = null;
    resultats = null;
    $("liste-controles").replaceChildren();
    $("zone-controles").hidden = false;
    $("zone-resultats").hidden = true;
    $("message").hidden = true;

    try {
        const reponse = await fetch(`/vote/registre/${idscrutin}`, { credentials: "omit", cache: "no-store" });
        if (!reponse.ok) throw new Arret("Registre du scrutin indisponible");
        const registre = await reponse.json();

        controle(!registre.ouvert, "Le scrutin est clos", "Le scrutin est encore ouvert : dépouillement impossible");

        const n = registre.nombre_verificateurs;
        const numeros = parts.filter(Boolean).map((p) => p.numero).sort((a, b) => a - b);
        controle(
            parts.length === n && !parts.includes(null) && numeros.every((x, i) => x === i + 1),
            `Les ${n} parts sont présentes`,
            `Il faut les ${n} parts, une par vérificateur (${parts.filter(Boolean).length} reçue(s))`);
        controle(
            parts.every((p) => p.idscrutin === idscrutin && p.empreinte_cle_bulletin === registre.empreinte_cle_bulletin),
            "Les parts appartiennent à ce scrutin",
            "Au moins une part appartient à un autre scrutin");

        try {
            clePrivee = await vc.importerClePrivee(vc.reconstituerCle(parts.map((p) => vc.depuisBase64url(p.part))));
        } catch {
            clePrivee = null;
        }
        controle(
            clePrivee !== null && await vc.cleCorrespond(clePrivee, vc.depuisBase64url(registre.cle_bulletin)),
            "La clé reconstituée correspond au scrutin",
            "La clé reconstituée ne correspond pas : une part est abîmée ou falsifiée");

        let precedente = new Uint8Array(32);
        let rompue = null;
        for (const [indice, b] of registre.bulletins.entries()) {
            const calculee = await vc.empreinteEntree(precedente, idscrutin, vc.depuisBase64url(b.bulletin_chiffre));
            if (vc.versHex(precedente) !== b.empreinte_precedente || vc.versHex(calculee) !== b.empreinte) {
                rompue = indice + 1;
                break;
            }
            precedente = calculee;
        }
        controle(rompue === null, "Aucun bulletin modifié, supprimé ou déplacé",
            `Chaîne d'empreintes rompue au bulletin n°${rompue} : l'urne a été modifiée`);

        const nombre = registre.bulletins.length;
        controle(nombre === registre.emargements,
            `${nombre} bulletins pour ${registre.emargements} électeurs émargés`,
            `${nombre} bulletins pour ${registre.emargements} électeurs émargés : bulletins ${nombre > registre.emargements ? "en trop" : "manquants"}`);

        const voix = new Map(registre.choix.map((c) => [c.idchoix, 0]));
        let blancs = 0;
        let nuls = 0;
        for (const b of registre.bulletins) {
            try {
                const { choix } = await vc.dechiffrerBulletin(clePrivee, idscrutin, vc.depuisBase64url(b.bulletin_chiffre));
                if (choix === null) blancs++;
                else if (voix.has(choix)) voix.set(choix, voix.get(choix) + 1);
                else nuls++;
            } catch {
                nuls++;
            }
        }
        controle(true, `${nombre} bulletins déchiffrés et comptés`);

        resultats = {
            idscrutin,
            empreinte_registre: vc.versHex(precedente),
            resultats: [
                ...registre.choix.map((c) => ({ idchoix: c.idchoix, libelle: c.libelle, voix: voix.get(c.idchoix) })),
                { idchoix: null, libelle: "Blanc", voix: blancs },
                { idchoix: null, libelle: "Nul", voix: nuls },
            ],
        };
        afficherResultats(registre, blancs, nuls);
    } catch (erreur) {
        message("recu-erreur", "Dépouillement arrêté : " + erreur.message);
    }
}

function afficherResultats(registre, blancs, nuls) {
    const listes = resultats.resultats.filter((r) => r.idchoix !== null).sort((a, b) => b.voix - a.voix);
    const exprimes = listes.reduce((s, r) => s + r.voix, 0);
    $("titre-resultats").textContent = `${registre.titre} : ${exprimes} suffrages exprimés`;
    $("liste-resultats").replaceChildren(...listes.map((r) => {
        const pourcentage = exprimes ? Math.round((1000 * r.voix) / exprimes) / 10 : 0;
        const li = document.createElement("li");
        const ligne = element("div", "", "resultats-ligne");
        ligne.append(element("span", r.libelle), element("span", `${pourcentage} % · ${r.voix} voix`));
        const barre = element("div", "", "resultats-barre");
        const remplissage = document.createElement("span");
        remplissage.style.width = `${pourcentage}%`;
        barre.append(remplissage);
        li.append(ligne, barre);
        return li;
    }));
    $("nb-bulletins").textContent = registre.bulletins.length;
    $("nb-blancs").textContent = blancs;
    $("nb-nuls").textContent = nuls;
    $("publier").disabled = false;
    $("zone-resultats").hidden = false;
}

//publication

async function publier() {
    if (!resultats || !clePrivee) return;
    $("publier").disabled = true;
    try {
        const reponseDefi = await fetch(`/verificateur/${resultats.idscrutin}/defi`);
        const { defi, error } = await reponseDefi.json();
        if (!reponseDefi.ok) throw new Error(error);
        const reponse = await vc.repondreDefi(clePrivee, resultats.idscrutin, vc.depuisBase64url(defi));

        const envoi = await fetch(`/verificateur/${resultats.idscrutin}/publier`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ ...resultats, reponse: vc.versBase64url(reponse) }),
        });
        const retour = await envoi.json();
        if (!envoi.ok) throw new Error(retour.error);

        message("recu-ok", "Résultats publiés. ");
        const lien = element("a", "Voir la page des résultats");
        lien.href = `/detailscrutin/${resultats.idscrutin}/resultats`;
        $("message").append(lien);
    } catch (erreur) {
        message("recu-erreur", "Publication refusée : " + erreur.message);
        $("publier").disabled = false;
    }
}

$("form-depouillement")?.addEventListener("submit", depouiller);
$("publier")?.addEventListener("click", publier);
