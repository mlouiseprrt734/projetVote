// Récupère le code TOTP calculé par le serveur
async function update_code() {
    let response;
    try {
        response = await fetch("/totp", {cache: "no-store"});
    } catch (error) {
        document.getElementById("code").textContent = "Indisponible";
        document.getElementById("timer").textContent = "Erreur de connexion au serveur";
        return;
    }

    let data;
    try {
        data = await response.json();
    } catch (error) {
        document.getElementById("code").textContent = "Indisponible";
        document.getElementById("timer").textContent =
            `Réponse serveur invalide (HTTP ${response.status})`;
        return;
    }

    if (!response.ok) {
        document.getElementById("code").textContent = "Indisponible";
        document.getElementById("timer").textContent =
            data.error || `Erreur serveur (HTTP ${response.status})`;
        return;
    }

    const code = data.code;
    document.getElementById("code").textContent = code.slice(0, 3) + " " + code.slice(3);
    document.getElementById("timer").textContent =
        "Expire dans 00:" + String(data.remaining).padStart(2, "0");
}

// Mise à jour toutes les secondes, sans générer de code dans le navigateur
window.onload = function() {
    update_code();
    setInterval(update_code, 1000);
};
