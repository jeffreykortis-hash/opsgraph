// opsgraph schema — Kuzu DDL
// Canonical definition. scripts/project_graph.py executes this on a fresh database.
// Kuzu requires explicit typed node/rel tables, which is a feature here: an
// extractor cannot invent a node type without the projection failing loudly.

// ---------- Node tables ----------

CREATE NODE TABLE IF NOT EXISTS Source(
  id STRING PRIMARY KEY,
  source_type STRING,        // gong | granola | email | github | web | release_note | deck | slack
  captured_at TIMESTAMP,
  origin_url STRING,
  sensitivity STRING,        // public | internal | customer | restricted
  sha256 STRING,
  path STRING
);

CREATE NODE TABLE IF NOT EXISTS Claim(
  id STRING PRIMARY KEY,
  text STRING,
  subject_id STRING,
  predicate STRING,
  object_id STRING,
  confidence STRING,         // low | medium | high
  asserted_at DATE,
  page STRING                // wiki page the claim is written on
);

CREATE NODE TABLE IF NOT EXISTS Account(
  id STRING PRIMARY KEY, name STRING, confidence STRING,
  visibility STRING, stub BOOLEAN, created DATE, updated DATE, path STRING
);

CREATE NODE TABLE IF NOT EXISTS Person(
  id STRING PRIMARY KEY, name STRING, confidence STRING,
  visibility STRING, stub BOOLEAN, created DATE, updated DATE, path STRING
);

CREATE NODE TABLE IF NOT EXISTS Org(
  id STRING PRIMARY KEY, name STRING, confidence STRING,
  visibility STRING, stub BOOLEAN, created DATE, updated DATE, path STRING
);

CREATE NODE TABLE IF NOT EXISTS Product(
  id STRING PRIMARY KEY, name STRING, vendor STRING, confidence STRING,
  visibility STRING, stub BOOLEAN, created DATE, updated DATE, path STRING
);

CREATE NODE TABLE IF NOT EXISTS Concept(
  id STRING PRIMARY KEY, name STRING, confidence STRING,
  visibility STRING, stub BOOLEAN, created DATE, updated DATE, path STRING
);

CREATE NODE TABLE IF NOT EXISTS Playbook(
  id STRING PRIMARY KEY, name STRING, kind STRING,   // discovery | objection | demo
  confidence STRING, visibility STRING, stub BOOLEAN,
  created DATE, updated DATE, path STRING
);

CREATE NODE TABLE IF NOT EXISTS Opportunity(
  id STRING PRIMARY KEY, name STRING, acv DOUBLE, stage STRING,
  close_date DATE, refreshed_at TIMESTAMP
);

CREATE NODE TABLE IF NOT EXISTS Synthesis(
  id STRING PRIMARY KEY, title STRING, created DATE, path STRING
);

// ---------- Relationship tables ----------
// Kuzu allows multiple FROM/TO pairs per rel table, which keeps polymorphic
// edges (ABOUT, MENTIONS) in one table rather than fragmenting the query surface.

CREATE REL TABLE IF NOT EXISTS ASSERTS(
  FROM Source TO Claim,
  span STRING,
  confidence STRING
);

CREATE REL TABLE IF NOT EXISTS ABOUT(
  FROM Claim TO Account, FROM Claim TO Person, FROM Claim TO Org,
  FROM Claim TO Product, FROM Claim TO Concept, FROM Claim TO Playbook
);

CREATE REL TABLE IF NOT EXISTS MENTIONS(
  FROM Source TO Account, FROM Source TO Person, FROM Source TO Org,
  FROM Source TO Product, FROM Source TO Concept, FROM Source TO Playbook,
  span STRING
);

CREATE REL TABLE IF NOT EXISTS CONTRADICTS(
  FROM Claim TO Claim,
  detected_at DATE,
  resolved BOOLEAN,
  note STRING
);

CREATE REL TABLE IF NOT EXISTS SUPERSEDES(FROM Claim TO Claim, reason STRING);

CREATE REL TABLE IF NOT EXISTS SUPPORTS(FROM Claim TO Claim);

CREATE REL TABLE IF NOT EXISTS WORKS_AT(
  FROM Person TO Account, FROM Person TO Org,
  title STRING, as_of DATE
);

CREATE REL TABLE IF NOT EXISTS HAS_OPPORTUNITY(FROM Account TO Opportunity);

CREATE REL TABLE IF NOT EXISTS COVERED_BY(
  FROM Opportunity TO Person,
  role STRING                // AE | SA | Field CTO
);

CREATE REL TABLE IF NOT EXISTS COMPETES_WITH(FROM Product TO Product, dimension STRING);

CREATE REL TABLE IF NOT EXISTS COUNTERS(FROM Playbook TO Claim);

CREATE REL TABLE IF NOT EXISTS RELATES_TO(FROM Concept TO Concept);

CREATE REL TABLE IF NOT EXISTS DERIVED_FROM(FROM Synthesis TO Claim);
