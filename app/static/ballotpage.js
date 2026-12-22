// Liste « Mes scrutins » : seulement les scrutins en cours de l'électeur connecté,
// lus sur /vote/scrutins. Un clic mène au contrôle de présence du scrutin, puis à sa page de vote.

function detail(icone, texte) {
    const span = document.createElement("span");
    span.className = "scrutin-detail";
    const i = document.createElement("i");
    i.className = "bi " + icone;
    span.append(i, " " + texte);
    return span;
}

// Une carte par scrutin (même rendu que la liste de l'équipe)
function creer_carte(s) {
    const votable = s.pret && !s.a_vote;
    const carte = document.createElement(votable ? "a" : "div");
    carte.className = "scrutin-card";
    if (votable) carte.href = `/presence-control/${s.idscrutin}`;
    else carte.setAttribute("aria-disabled", "true");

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
    return carte;
}

async function charger_scrutins() {
    const message = document.getElementById("scrutins-message");
    let scrutins;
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
}

charger_scrutins();
