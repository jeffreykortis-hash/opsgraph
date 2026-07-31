// Pages asserting high confidence on a single source. Where the corpus is
// overconfident, which is more dangerous than where it is empty.
MATCH (s:Source)-[:ASSERTS]->(c:Claim)-[:ABOUT]->(e)
WHERE e.confidence = 'high'
WITH e, count(DISTINCT s) AS sources, count(DISTINCT c) AS claims
WHERE sources = 1
RETURN e.id AS entity, claims, sources ORDER BY claims DESC;
