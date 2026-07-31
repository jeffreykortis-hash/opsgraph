// Unresolved contradictions, oldest first. Feeds weekly-synthesis milestone 2.
MATCH (c1:Claim)-[r:CONTRADICTS]->(c2:Claim)
WHERE r.resolved = false
  AND NOT EXISTS { MATCH (c1)-[:SUPERSEDES]->(c2) }
RETURN r.detected_at AS detected, c1.id AS claim_a, c1.text AS text_a,
       c2.id AS claim_b, c2.text AS text_b
ORDER BY r.detected_at;
