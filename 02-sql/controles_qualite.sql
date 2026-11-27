-- =====================================================================================
-- Contrôles qualité de l'entrepôt dw_pfe
--
-- Une seule vue : v_controles_qualite. Une ligne par contrôle ; « anomalies » compte les
-- lignes anormales, donc 0 = tout va bien.
--
--   BLOQUANT : l'intégrité du modèle en étoile. Un seul > 0 et la CI passe au rouge.
--   AUDIT    : les 7 anomalies relevées par ton audit. Signalées sans bloquer tant
--              qu'elles ne sont pas corrigées. Une fois l'une corrigée, change son niveau
--              en 'BLOQUANT' : elle ne pourra plus revenir sans faire échouer la CI.
--
-- Lecture :  SELECT * FROM v_controles_qualite;
-- La même vue peut alimenter une carte « Qualité des données » dans Power BI.
-- =====================================================================================
SET NAMES utf8mb4;

CREATE OR REPLACE VIEW v_controles_qualite AS

-- ---------- BLOQUANT : intégrité du modèle en étoile ----------

SELECT 'I1' AS code, 'BLOQUANT' AS niveau,
       'Tables de l''étoile vides (faits ou dimensions)' AS controle,
       (SELECT COUNT(*) = 0 FROM facttab) + (SELECT COUNT(*) = 0 FROM dimclients)
     + (SELECT COUNT(*) = 0 FROM dimproduits) + (SELECT COUNT(*) = 0 FROM dimmag)
     + (SELECT COUNT(*) = 0 FROM dimtime) AS anomalies

UNION ALL
SELECT 'I2', 'BLOQUANT', 'Faits orphelins (client, produit, magasin ou date introuvable)',
       COUNT(*)
FROM facttab f
LEFT JOIN dimclients  c ON c.idpk    = f.Client_FK
LEFT JOIN dimproduits p ON p.ID_pk   = f.Produit_FK
LEFT JOIN dimmag      m ON m.id      = f.Magasin_FK
LEFT JOIN dimtime     t ON t.id_date = f.Date_FK
WHERE c.idpk IS NULL OR p.ID_pk IS NULL OR m.id IS NULL OR t.id_date IS NULL

UNION ALL
SELECT 'I3', 'BLOQUANT', 'Clés métier en double ou vides (Produit_ID, ID_Client) et dates en double',
       (SELECT COUNT(*) - COUNT(DISTINCT Produit_ID) FROM dimproduits WHERE Produit_ID IS NOT NULL)
     + (SELECT COUNT(*) FROM dimproduits WHERE Produit_ID IS NULL)
     + (SELECT COUNT(*) - COUNT(DISTINCT ID_Client) FROM dimclients WHERE ID_Client IS NOT NULL)
     + (SELECT COUNT(*) FROM dimclients WHERE ID_Client IS NULL)
     + (SELECT COUNT(date) - COUNT(DISTINCT date) FROM dimtime)

UNION ALL
SELECT 'I4', 'BLOQUANT', 'Mesures hors bornes (quantité <= 0, remise hors [0 ; 1[)',
       COUNT(*)
FROM facttab
WHERE Quantite IS NULL OR Quantite <= 0 OR Remise < 0 OR Remise >= 1

UNION ALL
SELECT 'I5', 'BLOQUANT', 'Faits datés hors de la période d''activité (2020-2026)',
       COUNT(*)
FROM facttab f
JOIN dimtime t ON t.id_date = f.Date_FK
WHERE t.date IS NULL OR t.date NOT BETWEEN '2020-01-01' AND '2026-12-31'

-- ---------- AUDIT : les 7 anomalies de ton audit ----------

UNION ALL
SELECT 'A1', 'AUDIT', 'Dates de vente mal converties dans le staging (hors 12/11/2020 - 09/11/2025)',
       COUNT(*)
FROM dimventes
WHERE Date_Propre IS NULL
   OR Date_Propre NOT BETWEEN '2020-11-12' AND '2025-11-09 23:59:59'

UNION ALL
SELECT 'A2', 'AUDIT', 'dimtime n''est pas un calendrier continu (jours manquants, lignes sans date)',
       DATEDIFF(MAX(date), MIN(date)) + 1 - COUNT(DISTINCT date) + SUM(date IS NULL)
FROM dimtime

UNION ALL
SELECT 'A3', 'AUDIT', 'Produits dont le prix n''est pas converti en euros',
       COUNT(*)
FROM dimproduits
WHERE Devise IS NULL OR Devise <> 'EUR'

UNION ALL
SELECT 'A4', 'AUDIT', 'Écart à la répartition de référence du genre (248 H / 250 F)',
       ABS(SUM(genrehf = 'H') - 248) + ABS(SUM(genrehf = 'F') - 250)
FROM dimclients

UNION ALL
SELECT 'A5', 'AUDIT', 'Clients dont la date d''inscription est leur date de naissance',
       COUNT(*)
FROM dimclients
WHERE Date_Inscription = Date_Naissance_Format

UNION ALL
SELECT 'A6', 'AUDIT', 'Ventes du staging absentes de la table de faits',
       (SELECT COUNT(*) FROM dimventes) - (SELECT COUNT(*) FROM facttab)

UNION ALL
SELECT 'A7', 'AUDIT', 'Colonnes dénormalisées dans la table de faits (Ville, Zone)',
       COUNT(*)
FROM information_schema.COLUMNS
WHERE TABLE_SCHEMA = 'dw_pfe' AND TABLE_NAME = 'facttab'
  AND COLUMN_NAME IN ('Ville', 'Zone');