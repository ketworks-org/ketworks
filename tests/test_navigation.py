"""Reading groups retain stable links and reveal the current article."""
from html.parser import HTMLParser
import unittest

from nqsbot.build import nav_html, outline


class Navigation(HTMLParser):
    def __init__(self, markup):
        super().__init__()
        self.groups = []
        self.links = []
        self.feed(markup)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "details":
            self.groups.append(attrs)
        elif tag == "a":
            self.links.append((attrs, list(self.groups)))

    def handle_endtag(self, tag):
        if tag == "details":
            self.groups.pop()


class NavigationTests(unittest.TestCase):
    def test_reading_groups_open_only_the_current_path(self):
        pages = [
            {"slug": "guide", "title": "Guide", "section": "Architectures"},
            {"slug": "lattice", "title": "Lattice", "section": "Architectures", "subsection": "Lattice systems"},
            {"slug": "continuum", "title": "Continuous", "section": "Architectures", "subsection": "Continuous space"},
            {"slug": "benchmark", "title": "Benchmark", "section": "Benchmarks"},
        ]
        parsed = Navigation(nav_html(pages, {}, "../../", current="continuum"))
        articles = [(a, groups) for a, groups in parsed.links if a["href"].startswith("../../wiki/")]
        self.assertEqual([a["href"] for a, _ in articles],
                         ["../../wiki/guide/", "../../wiki/lattice/", "../../wiki/continuum/", "../../wiki/benchmark/"])
        paths = {a["href"]: groups for a, groups in articles}
        self.assertEqual([g["class"] for g in paths["../../wiki/guide/"]], ["nav-sub"])
        self.assertEqual([g["class"] for g in paths["../../wiki/continuum/"]], ["nav-sub", "nav-topic"])
        self.assertEqual([("open" in g) for g in paths["../../wiki/continuum/"]], [True, True])
        self.assertEqual([("open" in g) for g in paths["../../wiki/lattice/"]], [True, False])
        self.assertEqual([("open" in g) for g in paths["../../wiki/benchmark/"]], [False])
        self.assertEqual([a["href"] for a, _ in parsed.links if a.get("aria-current") == "page"],
                         ["../../wiki/continuum/"])

        home = Navigation(nav_html(pages, {}))
        self.assertFalse(any("open" in group for _, groups in home.links for group in groups))

    def test_package_menu_follows_the_headings_of_its_page(self):
        headings = [{"id": i, "text": i.title(), "level": level} for i, level in (("install", 2), ("train", 2), ("reference", 2), ("functions", 3), ("models", 3))]
        package = outline(headings)
        self.assertEqual(package, {"Guide": [("install", "Install"), ("train", "Train")], "Reference": [("functions", "Functions"), ("models", "Models")]})
        for current in (None, "python"):
            links = [(a["href"], "open" in groups[-1]) for a, groups in Navigation(nav_html([], {}, "../", current, package)).links if "#" in a["href"] and "python/" in a["href"]]
            self.assertEqual(links, [(f"../python/#{i}", current == "python") for i in ("install", "train", "functions", "models")])


if __name__ == "__main__":
    unittest.main()
