CREATE SCHEMA IF NOT EXISTS "Vote";
SET search_path TO "Vote";

CREATE TABLE Electeur (
    idElecteur INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nom VARCHAR(50),
    prenom VARCHAR(50),
    email VARCHAR(100) UNIQUE
);

CREATE TABLE Scrutin (
    idScrutin INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    type VARCHAR(50),
    dateOuverture DATE,
    dateCloture DATE,
    statut VARCHAR(50)
);

CREATE TABLE Choix (
    idChoix INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    libelle VARCHAR(50),
    idScrutin INTEGER NOT NULL,
    CONSTRAINT fk_choix_scrutin
        FOREIGN KEY (idScrutin) REFERENCES Scrutin(idScrutin),
    -- Permet à Bulletin de vérifier que le choix appartient au scrutin indiqué.
    CONSTRAINT uq_choix_id_scrutin UNIQUE (idChoix, idScrutin)
);

CREATE TABLE Ville (
    codePostal VARCHAR(50) PRIMARY KEY,
    nomVille VARCHAR(50)
);

CREATE TABLE Participation (
    idElecteur INTEGER NOT NULL,
    idScrutin INTEGER NOT NULL,
    aVote BOOLEAN,
    PRIMARY KEY (idElecteur, idScrutin),
    CONSTRAINT fk_participation_electeur
        FOREIGN KEY (idElecteur) REFERENCES Electeur(idElecteur),
    CONSTRAINT fk_participation_scrutin
        FOREIGN KEY (idScrutin) REFERENCES Scrutin(idScrutin)
);

CREATE TABLE Lieu (
    idLieu INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nom VARCHAR(50),
    codePostal VARCHAR(50) NOT NULL,
    longitude NUMERIC(9,6),
    latitude NUMERIC(9,6),
    CONSTRAINT fk_lieu_ville
        FOREIGN KEY (codePostal) REFERENCES Ville(codePostal)
);

CREATE TABLE Autorise (
    idScrutin INTEGER NOT NULL,
    idLieu INTEGER NOT NULL,
    PRIMARY KEY (idScrutin, idLieu),
    CONSTRAINT fk_autorise_scrutin
        FOREIGN KEY (idScrutin) REFERENCES Scrutin(idScrutin),
    CONSTRAINT fk_autorise_lieu
        FOREIGN KEY (idLieu) REFERENCES Lieu(idLieu)
);

CREATE TABLE webauthn_credentials (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    idelecteur INTEGER NOT NULL,
    credential_id BYTEA NOT NULL UNIQUE,
    public_key BYTEA NOT NULL,
    sign_count INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    last_used_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_webauthn_electeur
        FOREIGN KEY (idelecteur) REFERENCES Electeur(idElecteur) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS CleScrutin (
    idScrutin INTEGER PRIMARY KEY,
    cleBulletinPublique BYTEA NOT NULL,
    nombreVerificateurs INTEGER NOT NULL,
    cleBulletinPriveePubliee BYTEA,
    empreinteRegistre BYTEA,
    CONSTRAINT fk_clescrutin_scrutin
        FOREIGN KEY (idScrutin) REFERENCES Scrutin(idScrutin)
);

CREATE TABLE IF NOT EXISTS Urne (
    position BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    idScrutin INTEGER NOT NULL,
    bulletinChiffre BYTEA NOT NULL,
    empreintePrecedente BYTEA NOT NULL,
    empreinte BYTEA NOT NULL UNIQUE,
    CONSTRAINT fk_urne_scrutin
        FOREIGN KEY (idScrutin) REFERENCES Scrutin(idScrutin)
);

CREATE OR REPLACE FUNCTION urne_ajout_seul() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'L''urne est en ajout seul : modification ou suppression interdite';
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_urne_ajout_seul ON Urne;
CREATE TRIGGER trg_urne_ajout_seul
    BEFORE UPDATE OR DELETE ON Urne
    FOR EACH ROW EXECUTE FUNCTION urne_ajout_seul();

CREATE TABLE IF NOT EXISTS Resultat (
    idScrutin INTEGER NOT NULL,
    libelle VARCHAR(100) NOT NULL,
    idChoix INTEGER,
    voix INTEGER NOT NULL,
    PRIMARY KEY (idScrutin, libelle),
    CONSTRAINT fk_resultat_scrutin
        FOREIGN KEY (idScrutin) REFERENCES Scrutin(idScrutin)
);
