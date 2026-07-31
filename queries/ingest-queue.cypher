// What to ingest next: entities referenced often that have no real page.
// Replaces noticing gaps by accident during ingest.
MATCH (n) WHERE n.stub = true
OPTIONAL MATCH (s:Source)-[:MENTIONS]->(n)
OPTIONAL MATCH (c:Claim)-[:ABOUT]->(n)
RETURN n.id AS entity, count(DISTINCT s) AS mentions, count(DISTINCT c) AS claims
ORDER BY mentions DESC, claims DESC LIMIT 20;
