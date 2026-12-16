
SET search_path TO "Vote";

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

