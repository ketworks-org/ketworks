"""Build Ketworks (Ketbook and Ketboard) from reviewed content, with static LaTeX rendering."""
import html
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from urllib.parse import quote

from .energies import Tables, instance_files
from .hamiltonians import definitions, write_definitions
from .schema import CATEGORIES, ROOT, per_site, validate_tree, variance_per_site


# The parts of a Ketboard model (its lattices, dimensions, molecules or materials): lattices and dimensions in a
# fixed order, other parts in the order of the registry, as site/app.js orders them.
PART_ORDER = ["Chain", "Square", "Triangular", "Honeycomb", "Kagome", "Pyrochlore", "3D", "2D", "1D"]


def parts_of(benchmarks):
    seen = list(dict.fromkeys(b["part"] for b in benchmarks))
    return sorted(seen, key=lambda p: PART_ORDER.index(p) if p in PART_ORDER else len(PART_ORDER) + seen.index(p))


# Pages outside Ketbook: file in pages/, title, description and the area of the site that colors them.
PAGES = {
    "python": ("Python package", "Load Ketboard Hamiltonians in Python, match your own NetKet operator, and compare energies.", "python"),
    "about": ("About", "Ketworks: what it is, how to contribute, and who supports it.", "home"),
}


def outline(headings):
    """Menu of a page from its headings: a section with subsections is a group, the others form the guide."""
    groups = {"Guide": []}
    for i, h in enumerate(headings):
        nested = h["level"] == 2 and i + 1 < len(headings) and headings[i + 1]["level"] > 2
        if h["level"] == 2:
            group = h["text"] if nested else "Guide"
        if not nested:
            groups.setdefault(group, []).append((h["id"], h["text"]))
    return groups


def nav_html(index, registry, prefix="", current=None, package=None):
    """Site-wide left navigation: collapsed sections of wiki pages, Ketboard instances and the package documentation (its outline), open only where the reader is."""
    def group(title, href, key, sections, area):
        parts = [f'<div class="nav-group" data-area="{area}"><p class="nav-title"><a href="{href}" data-nav="{key}">{html.escape(title)}</a></p>']
        for name, links, is_open in sections:
            parts.append(f'<details class="nav-sub"{" open" if is_open else ""}><summary>{html.escape(name)}</summary>{"".join(links)}</details>')
        return "".join(parts) + "</div>"
    current_section = next((page["section"] for page in index if page["slug"] == current), None)
    wiki_sections = []
    for section in dict.fromkeys(page["section"] for page in index):
        pages = [page for page in index if page["section"] == section]
        links = []
        for subsection in dict.fromkeys(page.get("subsection") for page in pages):
            grouped = [page for page in pages if page.get("subsection") == subsection]
            page_links = [f'<a href="{prefix}wiki/{page["slug"]}/"' + (' aria-current="page"' if page["slug"] == current else "") + f'>{html.escape(page["title"])}</a>' for page in grouped]
            if subsection:
                is_open = any(page["slug"] == current for page in grouped)
                links.append(f'<details class="nav-topic"{" open" if is_open else ""}><summary>{html.escape(subsection)}</summary>{"".join(page_links)}</details>')
            else:
                links.extend(page_links)
        wiki_sections.append((section, links, section == current_section))
    board_sections = []
    for key, title in CATEGORIES.items():
        families = list(dict.fromkeys(b["family"] for b in registry.values() if b["category"] == key))
        links = []
        for family in families:
            links.append(f'<a href="{prefix}#benchmarks?family={quote(family)}" data-family="{html.escape(family)}">{html.escape(family)}</a>')
            # A model with several parts lists them under its link; the list opens while the model is viewed.
            parts = parts_of([b for b in registry.values() if b["family"] == family])
            if len(parts) > 1:
                links.append(f'<span class="nav-parts" data-parts-of="{html.escape(family)}">' + "".join(
                    f'<a href="{prefix}#benchmarks?family={quote(family)}&amp;part={quote(part)}" data-part="{html.escape(part)}">{html.escape(part)}</a>' for part in parts) + "</span>")
        if links:
            board_sections.append((title, links, False))
    package_sections = [(name, [f'<a href="{prefix}python/#{key}">{html.escape(title)}</a>' for key, title in links], current == "python") for name, links in (package or {}).items()]
    python = group("Python package", prefix + "python/", "python", package_sections, "python")
    if current == "python":
        python = python.replace('data-nav="python"', 'data-nav="python" aria-current="page"')
    contribute = (f'<div class="nav-group" data-area="contribute"><p class="nav-title"><a href="{prefix}#contribute" data-nav="contribute">Contribute</a></p>'
                  f'<a href="{prefix}#submit" data-nav="submit">Submit a result</a>'
                  '<a href="https://github.com/ketworks-org/ketworks/blob/main/CONTRIBUTING.md" target="_blank" rel="noopener noreferrer">Contribution guide ↗</a>'
                  '<a href="https://github.com/ketworks-org/ketworks" target="_blank" rel="noopener noreferrer">GitHub ↗</a></div>')
    about = f'<div class="nav-group" data-area="home"><p class="nav-title"><a href="{prefix}about/" data-nav="about"' + (' aria-current="page"' if current == "about" else "") + f'>About</a></p><p class="nav-title"><a href="{prefix}#settings" data-nav="settings">Settings</a></p></div>'
    return group("Ketbook", prefix + "#wiki", "wiki", wiki_sections, "wiki") + group("Ketboard", prefix + "#benchmarks", "benchmarks", board_sections, "board") + python + contribute + about


SUPPORTERS = (("https://www.epfl.ch/labs/cqsl/", "logo-cqsl.svg", "CQSL", "Computational Quantum Science Laboratory"),
              ("https://www.epfl.ch/", "logo-epfl.svg", "EPFL", None))


def supporters_html(prefix=""):
    """The "Supported by" strip shown above the footer of every page."""
    logos = "".join(f'<a class="supporter supporter-{alt.lower()}" href="{url}" target="_blank" rel="noopener noreferrer"><img src="{prefix}{src}" alt="{alt}">'
                    + (f'<span>{html.escape(name)}</span>' if name else "") + "</a>" for url, src, alt, name in SUPPORTERS)
    return f'<section class="supporters" aria-label="Support"><p>Supported by</p><div class="supporter-logos">{logos}</div></section>'


def render_content(root, destination, registry):
    if not (root / "wiki/index.json").exists():
        return [], {}, None
    index = json.loads((root / "wiki/index.json").read_text())
    seen = set()
    for page in index:
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", page["slug"]) or page["slug"] in seen:
            raise ValueError("Wiki slugs must be unique, lowercase, and path-safe")
        seen.add(page["slug"])
    # Energy tables are generated from the current Ketboard entries and reference energies (nqsbot/energies.py).
    tables = Tables(root, registry)
    articles = [{**page, "markdown": tables.expand((root / "wiki" / (page["slug"] + ".md")).read_text())} for page in index]
    if seen & PAGES.keys():
        raise ValueError(f"Slugs reserved for other pages: {sorted(seen & PAGES.keys())}")
    for slug, (title, summary, _) in PAGES.items():
        source = root / f"pages/{slug}.md"
        if source.exists():
            articles.append({"slug": slug, "title": title, "section": "", "summary": summary, "markdown": source.read_text()})
    equations = {"hero": r"E_\theta = \frac{\langle\Psi_\theta|H|\Psi_\theta\rangle}{\langle\Psi_\theta|\Psi_\theta\rangle} \geq E_0"}
    equations.update({key: value["hamiltonian_latex"] for key, value in registry.items() if "hamiltonian_latex" in value})
    equations.update({key + ":parameters": value["parameters_latex"] for key, value in registry.items() if "parameters_latex" in value})
    result = subprocess.run(["node", str(root / "scripts/render-content.mjs")], input=json.dumps({"articles": articles, "equations": equations}), text=True, capture_output=True, check=True, cwd=root)
    rendered = json.loads(result.stdout)
    source_ref = quote(os.getenv("KETWORKS_SOURCE_REF", "main"), safe="/")
    template = (root / "site/wiki.template.html").read_text()
    sections = list(dict.fromkeys(page["section"] for page in index))
    menu = next((outline(a["headings"]) for a in rendered["articles"] if a["slug"] == "python"), None)
    for article in rendered["articles"]:
        slug = article["slug"]
        if slug in PAGES:
            values = {"TITLE": html.escape(article["title"]), "DESCRIPTION": html.escape(article["summary"], quote=True), "SLUG": slug, "AREA": PAGES[slug][2], "NAV": nav_html(index, registry, "../", slug, menu), "CONTENT": article["html"]}
            page_html = re.sub(r"\{\{([A-Z_]+)\}\}", lambda match: values[match[1]], (root / "site/page.template.html").read_text())
            # About shows the supporters large, inside the article. Other pages have the strip above the footer.
            large = supporters_html("../").replace('class="supporters"', 'class="supporters supporters-large"') if slug == "about" else ""
            small = "" if slug == "about" else supporters_html("../")
            (destination / slug).mkdir(parents=True, exist_ok=True)
            (destination / slug / "index.html").write_text(page_html.replace("<!--SUPPORTERS_LARGE-->", large).replace("<!--SUPPORT-->", small))
            continue
        toc = "".join(f'<a href="#{h["id"]}" class="toc-{h["level"]}">{html.escape(h["text"])}</a>' for h in article["headings"] if h["level"] == 2)
        status = article.get("status", "draft")
        if status not in ("draft", "reviewed"):
            raise ValueError(f"{slug}: status must be draft or reviewed")
        status_html = '<span class="status status-reviewed">Reviewed</span>' if status == "reviewed" else '<span class="status status-draft">Draft · not yet reviewed by a curator</span>'
        section_label = " · ".join(filter(None, (article["section"], article.get("subsection"))))
        values = {"TITLE": html.escape(article["title"]), "DESCRIPTION": html.escape(article["summary"], quote=True), "SECTION": html.escape(section_label), "NAV": nav_html(index, registry, "../../", slug, menu), "TOC": toc, "STATUS": status_html,
                  "SLUG": slug, "EDIT_URL": f"https://github.com/ketworks-org/ketworks/edit/{source_ref}/wiki/{slug}.md", "HISTORY_URL": f"https://github.com/ketworks-org/ketworks/commits/{source_ref}/wiki/{slug}.md", "CONTENT": article["html"]}
        page_html = re.sub(r"\{\{([A-Z_]+)\}\}", lambda match: values[match[1]], template).replace("<!--SUPPORT-->", supporters_html("../../"))
        page_dir = destination / "wiki" / slug
        page_dir.mkdir(parents=True, exist_ok=True)
        (page_dir / "index.html").write_text(page_html)
    vendor = destination / "vendor/katex"
    vendor.mkdir(parents=True, exist_ok=True)
    package = root / "node_modules/katex"
    shutil.copy2(package / "dist/katex.min.css", vendor / "katex.min.css")
    shutil.copy2(package / "LICENSE", vendor / "LICENSE")
    shutil.copytree(package / "dist/fonts", vendor / "fonts", dirs_exist_ok=True)
    return index, rendered["equations"], menu


SITE_URL = os.getenv("KETWORKS_SITE_URL", "https://ketworks.org").rstrip("/")


def sitemap(wiki):
    """The landing page, the pages outside Ketbook and every Ketbook page; Ketboard views are part of the landing page."""
    urls = [SITE_URL + "/"] + [f"{SITE_URL}/{slug}/" for slug in PAGES] + [f"{SITE_URL}/wiki/{page['slug']}/" for page in wiki]
    entries = "".join(f"  <url><loc>{html.escape(url)}</loc></url>\n" for url in urls)
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{entries}</urlset>\n'


PREVIEW_BANNER = ('<div class="preview-banner" role="note">Preview of a pull request, not the published site. '
                  '<a href="https://ketworks.org/">ketworks.org</a></div>')


def mark_preview(destination):
    """A pull-request preview: keep search engines out and say on every page that it is a preview."""
    (destination / "robots.txt").write_text("User-agent: *\nDisallow: /\n")
    headers = destination / "_headers"
    headers.write_text((headers.read_text() if headers.exists() else "/*\n") + "  X-Robots-Tag: noindex\n")
    for page in destination.rglob("*.html"):
        text = page.read_text()
        page.write_text(text.replace('<meta name="viewport"', '<meta name="robots" content="noindex"><meta name="viewport"', 1).replace("<body>", "<body>" + PREVIEW_BANNER, 1))


def board_stats(rows):
    """The size of Ketboard in one line (results, the instances they are for, papers), rewritten at every build."""
    def count(n, word):
        return f"{n:,} {word}{'' if n == 1 else 's'}"
    instances = {row["benchmark_id"] for row in rows}
    papers = {row["paper"]["id"] for row in rows}
    return f"{count(len(rows), 'result')} on {count(len(instances), 'instance')}, from {count(len(papers), 'paper')}"


def build(root=ROOT, destination=None):
    registry = validate_tree(root)
    destination = destination or root / "dist"
    # This directory is generated output; clean it so deleted wiki pages cannot survive.
    if destination.exists():
        shutil.rmtree(destination)
    destination.mkdir(parents=True, exist_ok=True)
    for path in (root / "site").iterdir():
        if path.is_file() and not path.name.endswith(".template.html"):
            shutil.copy2(path, destination / path.name)
        elif path.is_dir():
            # The search tagger's weights and vocabulary (site/search-model, written by tagger/train.py).
            shutil.copytree(path, destination / path.name, dirs_exist_ok=True)
    wiki, equations, menu = render_content(root, destination, registry)
    slugs = {page["slug"] for page in wiki}
    for benchmark in registry.values():
        if wiki and benchmark.get("wiki") and benchmark["wiki"] not in slugs:
            raise ValueError(f"{benchmark['id']}: wiki page {benchmark['wiki']!r} does not exist")
    rows, papers, records = [], set(), {}
    for path in sorted((root / "data/results").glob("*.json")):
        record = json.loads(path.read_text())
        papers.add(record["paper"]["id"])
        records[path.stem] = {key: record[key] for key in ("schema_version", "paper", "source_url", "source_sha256", "extraction_model", "issues")}
        for row in record["results"]:
            energy, error = per_site(row, registry)
            rows.append({**row, "energy_per_site": energy, "uncertainty_per_site": error, "variance_per_site": variance_per_site(row, registry), "paper": record["paper"], "source_url": record["source_url"]})
    source_ref = os.getenv("KETWORKS_SOURCE_REF", "main")
    home = destination / "index.html"
    if home.exists():
        home_html = home.read_text().replace("<!--HERO_MATH-->", equations.get("hero", "")).replace("<!--NAV-->", nav_html(registry=registry, index=wiki, package=menu)).replace("<!--SUPPORT-->", supporters_html()).replace("<!--BOARD_STATS-->", html.escape(board_stats(rows)))
        for action in ("new", "edit", "blob"):
            home_html = home_html.replace(f"https://github.com/ketworks-org/ketworks/{action}/main/", f"https://github.com/ketworks-org/ketworks/{action}/{quote(source_ref, safe='/')}/")
            home_html = home_html.replace(f"https://github.com/ketworks-org/ketworks/{action}/main?", f"https://github.com/ketworks-org/ketworks/{action}/{quote(source_ref, safe='/')}?")
        home.write_text(home_html)
    documents = definitions(root, registry)
    write_definitions(destination, documents)
    for key, doc in documents.items():
        registry[key] = {**registry[key], "short_id": doc["short_id"]}
    # One small file per instance, read by the ketworks package and its command line.
    (destination / "energies").mkdir()
    for name, document in instance_files(root, registry).items():
        (destination / "energies" / f"{name}.json").write_text(json.dumps(document, ensure_ascii=False, separators=(",", ":")) + "\n")
    # Proposal files and extraction artifacts never enter the public payload.
    payload = {"source_ref": source_ref, "benchmarks": [{**b, "hamiltonian_html": equations.get(b["id"]), "parameters_html": equations.get(b["id"] + ":parameters")} for b in registry.values()], "wiki": wiki, "results": rows, "papers": records, "paper_count": len(papers), "categories": CATEGORIES}
    (destination / "data.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
    (destination / "sitemap.xml").write_text(sitemap(wiki))
    if os.getenv("KETWORKS_PREVIEW"):
        mark_preview(destination)
    (destination / ".nojekyll").touch()
    print(f"Built {destination}: {len(wiki)} wiki pages, {len(rows)} reviewed rows from {len(papers)} papers")
    return payload


if __name__ == "__main__":
    build()
