#!/usr/bin/env python3
"""
project_graph.py — deterministic projection of the markdown corpus into a graph.

No model in the loop. Same markdown in, same graph out, always. If this needed a
model, the graph would stop being reproducible and would become a second source
of truth, which is the thing this design exists to avoid.

Emits node/edge JSONL into graph/ and, if kuzu is installed, loads a fresh
database. The JSONL is the real artifact; the database is a convenience over it,
which also means an unavailable or version-mismatched kuzu never blocks a run.

Usage:
    python3 scripts/project_graph.py [--root .] [--out graph] [--no-db] [--strict]

Exit codes:
    0  clean
    1  invariant violation (with --strict)
    2  parse error
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:
    sys.exit("pyyaml required: pip install pyyaml")

# ---------------------------------------------------------------- patterns

FRONTMATTER = re.compile(r"\A---\s*\n(.*?)\n---\s*\n", re.DOTALL)
CLAIMS_SECTION = re.compile(r"^##\s+Claims\s*$", re.MULTILINE)
NEXT_H2 = re.compile(r"^##\s+", re.MULTILINE)

# - Claim text here. ^c-8f2a1b
CLAIM_ITEM = re.compile(r"^\s*[-*]\s+(?P<text>.+?)\s*\^(?P<cid>c-[0-9a-z]+)\s*$", re.MULTILINE)

# <!-- src: raw/x.md#L1-L9 conf:high about:product:y -->
PROV = re.compile(
    r"<!--\s*src:\s*(?P<path>[^\s#]+)#(?P<span>L\d+(?:-L\d+)?)"
    r"(?:\s+conf:(?P<conf>\w+))?"
    r"(?:\s+about:(?P<about>[a-z_]+:[a-z0-9._-]+))?"
    r"[^>]*-->"
)

# <!-- contradicts: c-8f2a1b <-> c-b02e14 resolved:false -->
CONTRA = re.compile(
    r"<!--\s*contradicts:\s*(?P<a>c-[0-9a-z]+)\s*<->\s*(?P<b>c-[0-9a-z]+)"
    r"(?:\s+resolved:(?P<res>true|false))?[^>]*-->"
)

WIKILINK = re.compile(r"\[\[([^\]|#]+)(?:[|#][^\]]*)?\]\]")

TYPE_BY_DIR = {
    "accounts": "Account",
    "people": "Person",
    "orgs": "Org",
    "products": "Product",
    "concepts": "Concept",
    "playbooks": "Playbook",
    "synthesis": "Synthesis",
}
PREFIX_BY_TYPE = {
    "Account": "account", "Person": "person", "Org": "org", "Product": "product",
    "Concept": "concept", "Playbook": "playbook", "Synthesis": "synth",
}
TYPE_BY_PREFIX = {v: k for k, v in PREFIX_BY_TYPE.items()}

# ---------------------------------------------------------------- model


@dataclass
class Graph:
    nodes: dict[str, dict[str, dict[str, Any]]] = field(default_factory=dict)
    edges: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    problems: list[str] = field(default_factory=list)

    def node(self, label: str, nid: str, **props) -> None:
        table = self.nodes.setdefault(label, {})
        if nid in table:
            # Later definitions enrich rather than replace, so a stub created by a
            # mention never clobbers a real page projected afterwards.
            table[nid].update({k: v for k, v in props.items() if v is not None})
        else:
            table[nid] = {"id": nid, **props}

    def edge(self, label: str, src: str, dst: str, **props) -> None:
        self.edges.setdefault(label, []).append({"from": src, "to": dst, **props})

    def problem(self, msg: str) -> None:
        self.problems.append(msg)


def parse_frontmatter(text: str, path: Path, g: Graph) -> tuple[dict, int]:
    """Return (frontmatter, body_start_line). Line numbers are 1-based."""
    m = FRONTMATTER.match(text)
    if not m:
        return {}, 1
    try:
        fm = yaml.safe_load(m.group(1)) or {}
    except yaml.YAMLError as e:
        g.problem(f"{path}: unparseable frontmatter: {e}")
        return {}, 1
    if not isinstance(fm, dict):
        g.problem(f"{path}: frontmatter is not a mapping")
        return {}, 1
    return fm, text[: m.end()].count("\n") + 1


def claims_block(text: str) -> str:
    """Text of the '## Claims' section, or empty string."""
    m = CLAIMS_SECTION.search(text)
    if not m:
        return ""
    rest = text[m.end():]
    nxt = NEXT_H2.search(rest)
    return rest[: nxt.start()] if nxt else rest


def slug_to_id(slug: str, fallback_type: str) -> str:
    """Wikilink target -> canonical ID. Bare targets get the page's own type."""
    s = slug.strip().lower().replace(" ", "-")
    if ":" in s:
        return s
    return f"{PREFIX_BY_TYPE.get(fallback_type, 'concept')}:{s}"


# ---------------------------------------------------------------- projection


def project_raw(root: Path, g: Graph) -> None:
    raw = root / "raw"
    if not raw.is_dir():
        return
    for path in sorted(raw.rglob("*.md")):
        text = path.read_text(encoding="utf-8", errors="replace")
        fm, _ = parse_frontmatter(text, path, g)
        sid = fm.get("id") or f"source:{path.stem}"
        sens = fm.get("sensitivity")
        if sens not in {"public", "internal", "customer", "restricted", None}:
            g.problem(f"{path}: invalid sensitivity {sens!r}")
        if sens == "restricted":
            g.problem(f"{path}: restricted content present in raw/ (SPEC 4.1 forbids this)")
        g.node(
            "Source", sid,
            source_type=fm.get("source_type"),
            captured_at=str(fm.get("captured_at") or ""),
            origin_url=fm.get("origin_url"),
            sensitivity=sens,
            sha256=fm.get("sha256"),
            path=str(path.relative_to(root)),
        )


def project_wiki(root: Path, g: Graph) -> None:
    wiki = root / "wiki"
    if not wiki.is_dir():
        return

    for path in sorted(wiki.rglob("*.md")):
        rel = path.relative_to(wiki)
        if rel.name in {"index.md", "log.md", "hot.md"}:
            continue

        top = rel.parts[0] if len(rel.parts) > 1 else ""
        label = TYPE_BY_DIR.get(top)
        if label is None:
            continue  # sources/ pages are projected from raw/, not here

        text = path.read_text(encoding="utf-8", errors="replace")
        fm, _ = parse_frontmatter(text, path, g)
        nid = fm.get("id") or f"{PREFIX_BY_TYPE[label]}:{path.stem}"

        if label == "Synthesis":
            g.node("Synthesis", nid, title=fm.get("title") or path.stem,
                   created=str(fm.get("created") or ""), path=str(path.relative_to(root)))
        else:
            g.node(
                label, nid,
                name=fm.get("name") or path.stem.replace("-", " ").title(),
                confidence=fm.get("confidence") or "low",
                visibility=fm.get("visibility") or "team",
                stub=bool(fm.get("stub", False)),
                created=str(fm.get("created") or ""),
                updated=str(fm.get("updated") or ""),
                path=str(path.relative_to(root)),
            )

        # aliases feed the resolver; not graph nodes, but validated here
        aliases = fm.get("aliases") or []
        if isinstance(aliases, list) and len(aliases) > 6:
            g.problem(f"{path}: {len(aliases)} aliases — possible over-merged entity")

        _project_claims(path, root, text, nid, label, g)
        _project_contradictions(text, g)
        _project_wikilinks(text, nid, label, g)


def _project_claims(path: Path, root: Path, text: str, page_id: str,
                    label: str, g: Graph) -> None:
    block = claims_block(text)
    if not block:
        return

    # Split the block into per-claim chunks so each claim only sees its own
    # provenance comment. Scanning the whole block would let one claim inherit
    # the neighbouring claim's source, which is exactly the silent-provenance
    # failure the schema exists to prevent.
    hits = list(CLAIM_ITEM.finditer(block))
    for i, m in enumerate(hits):
        cid = m.group("cid")
        claim_id = f"claim:{cid}"
        chunk = block[m.end(): hits[i + 1].start() if i + 1 < len(hits) else len(block)]

        provs = list(PROV.finditer(chunk))
        if not provs:
            g.problem(f"{path}: claim {cid} has no provenance comment (invariant 1)")

        conf = provs[0].group("conf") if provs else None
        g.node("Claim", claim_id, text=m.group("text").strip(),
               confidence=conf or "low", page=page_id,
               subject_id=None, predicate=None, object_id=None, asserted_at="")

        for p in provs:
            src_path = p.group("path")
            sid = f"source:{Path(src_path).stem}"
            if sid not in g.nodes.get("Source", {}):
                g.problem(f"{path}: claim {cid} cites unknown source {src_path}")
                g.node("Source", sid, path=src_path)
            g.edge("ASSERTS", sid, claim_id, span=p.group("span"),
                   confidence=p.group("conf") or "low")

            about = p.group("about")
            target, tlabel = (about, TYPE_BY_PREFIX.get(about.split(":")[0])) if about else (page_id, label)
            if tlabel and tlabel != "Synthesis":
                if target not in g.nodes.get(tlabel, {}):
                    g.node(tlabel, target, name=target.split(":", 1)[-1].replace("-", " ").title(),
                           stub=True, confidence="low", visibility="team")
                g.edge("ABOUT", claim_id, target)

        if label == "Synthesis":
            g.edge("DERIVED_FROM", page_id, claim_id)


def _project_contradictions(text: str, g: Graph) -> None:
    for m in CONTRA.finditer(text):
        g.edge("CONTRADICTS", f"claim:{m.group('a')}", f"claim:{m.group('b')}",
               detected_at="", resolved=(m.group("res") == "true"), note="")


def _project_wikilinks(text: str, page_id: str, label: str, g: Graph) -> None:
    if label != "Concept":
        return
    for m in WIKILINK.finditer(text):
        target = slug_to_id(m.group(1), label)
        if not target.startswith("concept:") or target == page_id:
            continue
        # A wikilink to a page that does not exist yet is normal and meaningful:
        # it is how the wiki marks a gap. Project it as a stub so it shows up in
        # the "what to ingest next" query rather than as a broken edge.
        if target not in g.nodes.get("Concept", {}):
            g.node("Concept", target, name=target.split(":", 1)[-1].replace("-", " ").title(),
                   stub=True, confidence="low", visibility="team")
        g.edge("RELATES_TO", page_id, target)


def check_invariants(g: Graph) -> None:
    claims = g.nodes.get("Claim", {})
    asserted = {e["to"] for e in g.edges.get("ASSERTS", [])}
    for cid in claims:
        if cid not in asserted:
            g.problem(f"invariant 1: orphan claim {cid} (no ASSERTS)")

    derived = {e["from"] for e in g.edges.get("DERIVED_FROM", [])}
    for sid in g.nodes.get("Synthesis", {}):
        if sid not in derived:
            g.problem(f"invariant 2: orphan synthesis {sid} (no DERIVED_FROM)")

    for label in ("CONTRADICTS", "SUPPORTS", "SUPERSEDES"):
        for e in g.edges.get(label, []):
            if e["from"] == e["to"]:
                g.problem(f"invariant 5: self-referential {label} on {e['from']}")

    # Dangling edges point at nodes no page defines. Fail loudly rather than
    # letting the DB load reject them with a less legible error.
    known = {nid for t in g.nodes.values() for nid in t}
    for label, edges in g.edges.items():
        for e in edges:
            for end in ("from", "to"):
                if e[end] not in known:
                    g.problem(f"dangling {label}.{end} -> {e[end]}")


# ---------------------------------------------------------------- output


def write_jsonl(g: Graph, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    with (out / "nodes.jsonl").open("w", encoding="utf-8") as f:
        for label, table in sorted(g.nodes.items()):
            for nid, props in sorted(table.items()):
                f.write(json.dumps({"label": label, **props}, sort_keys=True) + "\n")
    with (out / "edges.jsonl").open("w", encoding="utf-8") as f:
        for label, edges in sorted(g.edges.items()):
            for e in edges:
                f.write(json.dumps({"label": label, **e}, sort_keys=True) + "\n")


def load_kuzu(g: Graph, root: Path, out: Path) -> bool:
    try:
        import kuzu
    except ImportError:
        print("kuzu not installed; JSONL written, database skipped", file=sys.stderr)
        return False

    db_path = out / "opsgraph.kz"
    if db_path.exists():
        import shutil
        shutil.rmtree(db_path, ignore_errors=True)
        db_path.unlink(missing_ok=True)

    conn = kuzu.Connection(kuzu.Database(str(db_path)))
    ddl = (root / "schema" / "graph.cypher").read_text(encoding="utf-8")
    for stmt in (s.strip() for s in ddl.split(";")):
        body = "\n".join(l for l in stmt.splitlines() if not l.strip().startswith("//")).strip()
        if body:
            conn.execute(body)

    for label, table in g.nodes.items():
        for props in table.values():
            cols = {k: v for k, v in props.items() if v is not None}
            keys = ", ".join(f"{k}: ${k}" for k in cols)
            conn.execute(f"CREATE (n:{label} {{{keys}}})", parameters=cols)

    for label, edges in g.edges.items():
        for e in edges:
            props = {k: v for k, v in e.items() if k not in ("from", "to") and v is not None}
            setter = (" {" + ", ".join(f"{k}: ${k}" for k in props) + "}") if props else ""
            conn.execute(
                f"MATCH (a), (b) WHERE a.id = $_f AND b.id = $_t "
                f"CREATE (a)-[:{label}{setter}]->(b)",
                parameters={"_f": e["from"], "_t": e["to"], **props},
            )
    return True


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".", type=Path)
    ap.add_argument("--out", default=None, type=Path)
    ap.add_argument("--no-db", action="store_true")
    ap.add_argument("--strict", action="store_true",
                    help="exit 1 on any invariant violation")
    args = ap.parse_args()

    root = args.root.resolve()
    out = args.out or root / "graph"

    g = Graph()
    project_raw(root, g)
    project_wiki(root, g)
    check_invariants(g)
    write_jsonl(g, out)

    if not args.no_db:
        load_kuzu(g, root, out)

    n_nodes = sum(len(t) for t in g.nodes.values())
    n_edges = sum(len(e) for e in g.edges.values())
    print(f"projected {n_nodes} nodes, {n_edges} edges -> {out}")
    for label, table in sorted(g.nodes.items()):
        print(f"  {label:12} {len(table):>5}")
    for label, edges in sorted(g.edges.items()):
        print(f"  :{label:11} {len(edges):>5}")

    if g.problems:
        print(f"\n{len(g.problems)} problem(s):", file=sys.stderr)
        for p in g.problems:
            print(f"  {p}", file=sys.stderr)
        if args.strict:
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
