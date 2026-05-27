-- Nombre de contrats actifs par client commanditaire.
-- La table contrats lie un CLIENT (organisme) à une session ; on joint
-- via contrats.client_id → clients.id.

SELECT
    cl.raison_sociale,
    COUNT(c.id) AS nb_contrats_actifs,
    SUM(c.montant_ht) AS total_ht
FROM contrats c
JOIN clients cl ON c.client_id = cl.id
WHERE c.statut = 'actif'
GROUP BY cl.raison_sociale
ORDER BY nb_contrats_actifs DESC;
