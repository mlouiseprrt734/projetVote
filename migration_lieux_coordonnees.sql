SET search_path TO "Vote";

BEGIN;

ALTER TABLE Lieu ADD COLUMN IF NOT EXISTS longitude NUMERIC(9,6);
ALTER TABLE Lieu ADD COLUMN IF NOT EXISTS latitude NUMERIC(9,6);

UPDATE Lieu SET latitude = 44.8075, longitude = -0.6026
WHERE latitude IS NULL OR longitude IS NULL;

COMMIT;

SELECT idLieu, nom, codePostal, latitude, longitude FROM Lieu ORDER BY idLieu;
