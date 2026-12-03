#!/usr/bin/env python3
"""Build the GitHub Pages documentation site for every ePO module with pyLODE.

Usage:
    python scripts/build_docs.py [_site]

The script reads the Turtle files in implementation/, merges each module's
restrictions into its ontology, and renders one HTML page per ontology and one
per SHACL shapes graph. It never modifies the source TTL files.
"""

import html
import re
import shutil
import sys
from pathlib import Path

from pylode import OntPub, ValPub
from rdflib import OWL, RDF, Graph, Namespace

ROOT = Path(__file__).resolve().parents[1]
IMPLEMENTATION = ROOT / "implementation"
SH = Namespace("http://www.w3.org/ns/shacl#")

NAV = (
    '<div style="font:14px/1.4 system-ui,sans-serif;padding:.6rem 1rem;'
    'background:#f3f4f6;border-bottom:1px solid #d1d5db">'
    '<a href="{prefix}modules.html">ePO documentation</a>'
    ' &middot; <a href="{prefix}modules.html">All modules</a>'
    ' &middot; <a href="{prefix}ontology/ePO_core.html">Core</a>'
    "</div>\n"
)


def module_files():
    """Yield (name, ontology, restrictions, shapes) for every ePO module."""
    for module_dir in sorted(p for p in IMPLEMENTATION.iterdir() if p.is_dir()):
        name = module_dir.name
        ontology = module_dir / "owl_ontology" / f"{name}.ttl"
        restrictions = module_dir / "owl_ontology" / f"{name}_restrictions.ttl"
        shapes = module_dir / "shacl_shapes" / f"{name}_shapes.ttl"
        missing = [p for p in (ontology, restrictions, shapes) if not p.is_file()]
        if missing:
            missing_list = ", ".join(str(p.relative_to(ROOT)) for p in missing)
            raise SystemExit(f"{name}: missing required file(s): {missing_list}")
        yield name, ontology, restrictions, shapes


def ontology_graph(ontology, restrictions):
    """Load an ontology and merge its restrictions, dropping the extra header."""
    graph = Graph().parse(ontology)
    extra = Graph().parse(restrictions)
    for header in list(extra.subjects(RDF.type, OWL.Ontology)):
        for predicate, obj in list(extra.predicate_objects(header)):
            extra.remove((header, predicate, obj))
    graph += extra
    return graph


def shapes_graph(shapes):
    """Load a SHACL shapes graph and declare it as such for pyLODE's ValPub."""
    graph = Graph().parse(shapes)
    ontologies = list(graph.subjects(RDF.type, OWL.Ontology))
    if len(ontologies) != 1:
        raise SystemExit(
            f"{shapes}: expected exactly one owl:Ontology, found {len(ontologies)}"
        )
    graph.add((ontologies[0], RDF.type, SH.ShapesGraph))
    return graph


def render(profile, graph, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    profile(graph, sort_subjects=True).make_html(destination=destination)
    if not destination.is_file() or destination.stat().st_size == 0:
        raise SystemExit(f"pyLODE produced no output for {destination}")


def add_navigation(output):
    """Insert a small navigation bar at the top of every generated page."""
    pages = list((output / "ontology").glob("*.html"))
    pages += list((output / "shacl").glob("*.html"))
    for page in pages:
        text = page.read_text(encoding="utf-8")
        text, replacements = re.subn(
            r"<body([^>]*)>",
            lambda match: f"<body{match.group(1)}>\n{NAV.format(prefix='../')}",
            text,
            count=1,
        )
        if replacements != 1:
            raise SystemExit(f"{page}: could not find a <body> tag")
        page.write_text(text, encoding="utf-8")


def modules_page(names):
    """Return the module index, with ePO Core listed first."""
    items = "\n".join(
        "      <li><strong>{name}</strong> &middot; "
        '<a href="ontology/{name}.html">ontology</a> &middot; '
        '<a href="shacl/{name}.html">SHACL shapes</a></li>'.format(
            name=html.escape(name)
        )
        for name in names
    )
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>eProcurement Ontology modules</title>
  <style>
    body {{ font: 16px/1.5 system-ui, sans-serif; max-width: 60rem; margin: 2rem auto; padding: 0 1rem; }}
    code {{ background: #f3f4f6; padding: .1rem .3rem; }}
  </style>
</head>
<body>
  <h1>eProcurement Ontology modules</h1>
  <p>Documentation generated with pyLODE from the Turtle files in
     <code>implementation/</code>. The ontology restrictions are merged into
     each module page; SHACL shapes are published separately.</p>
  <ul>
{items}
  </ul>
</body>
</html>
"""


def landing_page():
    """Redirect the site root to the core module, keeping the index reachable."""
    return """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>eProcurement Ontology documentation</title>
  <meta http-equiv="refresh" content="0; url=ontology/ePO_core.html">
  <link rel="canonical" href="ontology/ePO_core.html">
</head>
<body>
  <p>Redirecting to the <a href="ontology/ePO_core.html">ePO Core documentation</a>.
     See also <a href="modules.html">all modules</a>.</p>
</body>
</html>
"""


def main():
    output = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "_site"
    output = output.resolve()
    if output in (ROOT, ROOT.parent):
        raise SystemExit(f"refusing to delete {output}")

    if output.exists():
        shutil.rmtree(output)
    (output / "ontology").mkdir(parents=True)
    (output / "shacl").mkdir()

    names = []
    for name, ontology, restrictions, shapes in module_files():
        print(f"{name}: ontology", flush=True)
        render(
            OntPub,
            ontology_graph(ontology, restrictions),
            output / "ontology" / f"{name}.html",
        )
        print(f"{name}: SHACL shapes", flush=True)
        render(ValPub, shapes_graph(shapes), output / "shacl" / f"{name}.html")
        names.append(name)

    if not names:
        raise SystemExit("no ePO modules found")
    names.sort(key=lambda name: (name != "ePO_core", name.lower()))

    add_navigation(output)
    (output / "modules.html").write_text(modules_page(names), encoding="utf-8")
    (output / "index.html").write_text(landing_page(), encoding="utf-8")
    print(f"{len(names)} modules documented in {output}")


if __name__ == "__main__":
    main()
