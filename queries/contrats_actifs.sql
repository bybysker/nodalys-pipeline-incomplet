-- Nombre de contrats actifs par stagiaire — appelée par l'assistant
-- pour répondre à « avec qui avons-nous des contrats actifs ? ».

SELECT
    st.prenom,
    st.nom,
    COUNT(DISTINCT c.id) AS nb_contrats_actifs
FROM stagiaires st
JOIN sessions s ON st.session_id = s.id
LEFT JOIN contrats c ON s.id = c.session_id AND c.statut = 'actif'
GROUP BY st.prenom, st.nom, st.id
HAVING COUNT(c.id) > 0
ORDER BY nb_contrats_actifs DESC;
