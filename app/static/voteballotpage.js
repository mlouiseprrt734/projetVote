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
    document.getElementById("ballot-review-description").textContent = label.querySelector("small").textContent;

    show_step(2);
}

window.onload = function() {
    show_step(1);

    // Activer "Continuer" dès qu'un choix est sélectionné
    for (let radio of document.querySelectorAll('input[name="voteChoice"]')) {
        radio.onchange = function() {
            document.getElementById("to-review").disabled = false;
        };
    }

    document.getElementById("to-review").onclick = review_choice;
    document.getElementById("back-to-choice").onclick = function() { show_step(1); };
    document.getElementById("confirm-choice").onclick = function() { show_step(3); };
};