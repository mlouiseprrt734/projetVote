import * as vc from "./vote_crypto.js";

// Page de vote d'un scrutin : le choix est chiffré dans le navigateur avec la clé publique
// du scrutin, puis envoyé en une seule requête à POST /vote. Le serveur renvoie le reçu.

const idscrutin = Number(document.getElementById("vote-screen").dataset.idscrutin);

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

// Afficher le récapitulatif du choix
function review_choice() {
    const radio = document.querySelector('input[name="voteChoice"]:checked');
    if (radio == null) return;

    const label = radio.parentElement;
    document.getElementById("ballot-review-name").textContent = label.querySelector("strong").textContent;
    document.getElementById("vote-error").hidden = true;

    show_step(2);
}

// Chiffrer le bulletin, l'envoyer et afficher le reçu
async function voter() {
    const radio = document.querySelector('input[name="voteChoice"]:checked');
    if (radio == null) return;
    const idchoix = radio.value === "blanc" ? null : Number(radio.value);

    const bouton = document.getElementById("confirm-choice");
    const message = document.getElementById("vote-error");
    bouton.disabled = true;
    message.hidden = true;

    try {
        const reponseCles = await fetch(`/vote/scrutin/${idscrutin}/cles`);
        if (!reponseCles.ok) throw new Error("Ce scrutin n'est pas encore ouvert au vote (clés non générées).");
        const { cle_bulletin } = await reponseCles.json();
        const chiffre = await vc.chiffrerBulletin(vc.depuisBase64url(cle_bulletin), idscrutin, idchoix);

        const reponse = await fetch("/vote", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ idscrutin, bulletin_chiffre: vc.versBase64url(chiffre) }),
        });
        const resultat = await reponse.json().catch(() => ({}));
        if (reponse.status === 401) {
            window.location.href = "/loginpage";
            return;
        }
        if (!reponse.ok) {
            const erreur = new Error(resultat.error || "Erreur du serveur");
            erreur.statut = reponse.status;
            throw erreur;
        }

        document.getElementById("vote-receipt-value").textContent = resultat.recu;
        document.getElementById("vote-receipt-link").href = `/verifier-recu#scrutin=${idscrutin}&recu=${resultat.recu}`;
        show_step(3);
    } catch (erreur) {
        message.textContent = erreur.message;
        if (erreur.statut === 403 && /Présence/.test(erreur.message)) {
            // preuve absente, expirée (3 minutes) ou déjà utilisée
            message.textContent = "Votre présence n'est pas vérifiée. ";
            const lien = document.createElement("a");
            lien.href = `/presence-control/${idscrutin}`;
            lien.textContent = "Saisir le code affiché dans la salle";
            message.append(lien);
        } else if (erreur.statut === undefined && erreur instanceof TypeError) {
            message.textContent = "Connexion interrompue. Réessayez : si votre vote avait été enregistré, "
                + "le serveur vous l'indiquera (« déjà voté »).";
        }
        message.hidden = false;
    } finally {
        bouton.disabled = false;
    }
}

show_step(1);

// Activer "Continuer" dès qu'un choix est sélectionné
for (let radio of document.querySelectorAll('input[name="voteChoice"]')) {
    radio.onchange = function() {
        document.getElementById("to-review").disabled = false;
    };
}

document.getElementById("to-review").onclick = review_choice;
document.getElementById("back-to-choice").onclick = function() { show_step(1); };
document.getElementById("confirm-choice").onclick = voter;
