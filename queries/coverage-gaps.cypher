// Open deals >= $100k missing both an SA and a Field CTO.
// Replaces the manual two-source join in opportunity-coverage-audit.
MATCH (a:Account)-[:HAS_OPPORTUNITY]->(o:Opportunity)
WHERE o.acv >= 100000 AND o.stage <> 'Closed'
  AND NOT EXISTS { MATCH (o)-[r:COVERED_BY]->() WHERE r.role = 'SA' }
  AND NOT EXISTS { MATCH (o)-[r:COVERED_BY]->() WHERE r.role = 'Field CTO' }
RETURN a.name AS account, o.name AS opportunity, o.acv AS acv
ORDER BY o.acv DESC;
