import * as vc from "./vote_crypto.js";

let scrutins = [];
let scrutinCourant = null;

// Afficher une étape du vote
function show_step(number) {
    for (let panel of document.querySelectorAll("[data-vote-stage]")) {
        panel.hidden = panel.dataset.voteStage != number;
    }

    for (let step of document.querySelectorAll("[data-progress-step]")) {
        step.classList.remove("is-current", "is-complete");

        if (step.dataset.progressStep == number) {
            step.classList.add("is-current");
        } else if (step.dataset.progressStep < number) {
            step.classList.add("is-complete");
        }
    }
}

function creer_choix(valeur, nom, description) {
    const label = document.createElement("label");
    label.className = "ballot-choice";
    const radio = document.createElement("input");
    radio.type = "radio";
    radio.name = "voteChoice";
    radio.value = valeur;
    radio.onchange = () => { document.getElementById("to-review").disabled = false; };
    const corps = document.createElement("span");
    corps.className = "ballot-choice-body";
    const titre = document.createElement("strong");
    titre.textContent = nom;
    const detail = document.createElement("small");
    detail.textContent = description;
    corps.append(titre, detail);
    label.append(radio, corps);
    return label;
}

// Ouvrir le scrutin choisi et afficher ses choix
function choose_scrutin(card) {
    scrutinCourant = scrutins.find((s) => s.idscrutin == card.dataset.idscrutin);

    const liste = document.getElementById("ballot-choices");
    liste.replaceChildren(
        ...scrutinCourant.choix.map((c) => creer_choix(c.idchoix, c.libelle, "")),
        creer_choix("blanc", "Vote blanc", "Aucune liste")
    );

    document.getElementById("ballot-scrutin-title").textContent = scrutinCourant.titre;
    document.getElementById("selected-scrutin-date").textContent = scrutinCourant.dates;
    document.getElementById("selected-scrutin-location").textContent = scrutinCourant.lieux;
    document.getElementById("to-review").disabled = true;
    document.getElementById("vote-error").hidden = true;

    document.getElementById("scrutin-selection").hidden = true;
    document.getElementById("vote-screen").hidden = false;

    show_step(1);
}

// Vérifier le choix avant de confirmer
function review_choice() {
    const radio = document.querySelector('input[name="voteChoice"]:checked');
    if (radio == null) return;

    const label = radio.parentElement;
    document.getElementById("ballot-review-name").textContent = label.querySelector("strong").textContent;
    const description = document.getElementById("ballot-review-description");
    description.textContent = label.querySelector("small").textContent;
    description.hidden = description.textContent === "";
    document.getElementById("vote-error").hidden = true;

    show_step(2);
}


function show_scrutins() {
    document.getElementById("vote-screen").hidden = true;
    document.getElementById("scrutin-selection").hidden = false;
}

function afficher(statut, detail) {
    document.getElementById("vote-status").textContent = statut;
    document.getElementById("vote-detail").textContent = detail;
}

async function voter() {
    const radio = document.querySelector('input[name="voteChoice"]:checked');
    if (radio == null) return;
    const idscrutin = scrutinCourant.idscrutin;
    const idchoix = radio.value === "blanc" ? null : Number(radio.value);

    const bouton = document.getElementById("confirm-choice");
    const message = document.getElementById("vote-error");
    bouton.disabled = true;
    message.hidden = true;

    try {
        const reponseCles = await fetch(`/vote/scrutin/${idscrutin}/cles`);
        if (!reponseCles.ok) throw new Error("Clé du scrutin indisponible");
        const { cle_bulletin } = await reponseCles.json();
        const chiffre = await vc.chiffrerBulletin(vc.depuisBase64url(cle_bulletin), idscrutin, idchoix);

        const reponse = await fetch("/vote", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ idscrutin, bulletin_chiffre: vc.versBase64url(chiffre) }),
        });
        const resultat = await reponse.json().catch(() => ({}));
        if (!reponse.ok) {
            const erreur = new Error(resultat.error || "Erreur du serveur");
            erreur.statut = reponse.status;
            throw erreur;
        }

        show_step(3);
        afficher("Vote enregistré", "Votre bulletin chiffré a été déposé dans l'urne.");
        document.getElementById("vote-receipt-value").textContent = resultat.recu;
        document.getElementById("vote-receipt-link").href = `/verifier-recu#scrutin=${idscrutin}&recu=${resultat.recu}`;
        scrutinCourant.a_vote = true;
        document.querySelector(`.scrutin-card[data-idscrutin="${idscrutin}"]`).disabled = true;
    } catch (erreur) {
        message.textContent = erreur.message;
        if (erreur.statut === 403 && /Présence/.test(erreur.message)) {
            message.textContent = "Votre présence n'est pas vérifiée. ";
            const lien = document.createElement("a");
            lien.href = "/presence-control";
            lien.textContent = "Saisir le code affiché dans la salle";
            message.append(lien);
        } else if (erreur.statut === undefined) {
            message.textContent = "Connexion interrompue. Réessayez : si votre vote avait été enregistré, "
                + "le serveur vous l'indiquera (« déjà voté »).";
        }
        message.hidden = false;
    } finally {
        bouton.disabled = false;
    }
}

// Une carte par scrutin 
function creer_carte(s) {
    const carte = document.createElement("button");
    carte.className = "scrutin-card";
    carte.dataset.idscrutin = s.idscrutin;
    carte.disabled = s.a_vote || !s.pret;

    const detail = (icone, texte) => {
        const span = document.createElement("span");
        span.className = "scrutin-detail";
        const i = document.createElement("i");
        i.className = "bi " + icone;
        span.append(i, " " + texte);
        return span;
    };
    const nom = document.createElement("span");
    nom.className = "scrutin-name";
    nom.textContent = s.titre;
    carte.append(nom, detail("bi-calendar3", s.dates));
    if (s.lieux) carte.append(detail("bi-geo-alt-fill", s.lieux));

    if (s.a_vote) {
        carte.append(detail("bi-check-circle-fill", "Vous avez voté"));
    } else if (!s.pret) {
        carte.append(detail("bi-hourglass-split", "Ouverture en préparation"));
    } else {
        const fleche = document.createElement("span");
        fleche.className = "scrutin-arrow";
        fleche.textContent = "›";
        carte.append(fleche);
    }
    carte.onclick = () => choose_scrutin(carte);
    return carte;
}

// au chargement : demander au serveur les scrutins de l'électeur connecté
async function charger_scrutins() {
    const message = document.getElementById("scrutins-message");
    try {
        const reponse = await fetch("/vote/scrutins", { cache: "no-store" });
        if (reponse.status === 401) {
            window.location.href = "/loginpage";
            return;
        }
        if (!reponse.ok) throw new Error();
        scrutins = await reponse.json();
    } catch {
        message.textContent = "Impossible de charger les scrutins. Rechargez la page.";
        return;
    }
    document.getElementById("scrutin-list").replaceChildren(...scrutins.map(creer_carte));
    message.textContent = scrutins.length
        ? "Choisissez un scrutin pour accéder au vote."
        : "Aucun scrutin ouvert ne vous concerne pour le moment.";
    message.className = scrutins.length ? "" : "ballot-info";
}

charger_scrutins();

document.getElementById("to-review").onclick = review_choice;
document.getElementById("back-to-choice").onclick = () => show_step(1);
document.getElementById("confirm-choice").onclick = voter;
document.getElementById("back-to-scrutins").onclick = show_scrutins;
document.getElementById("back-to-lists").onclick = show_scrutins;
document.getElementById("restart-vote").onclick = show_scrutins;
