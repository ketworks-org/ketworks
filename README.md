<p><img src="brand/logo.svg" alt="Ketworks" width="260"></p>

# Ketworks

Ketworks is a community project on neural quantum states, published at **[ketworks.org](https://ketworks.org)**. It has two parts.

- **Ketbook** is a reference on neural quantum states: variational Monte Carlo, optimization, network architectures and benchmark problems. Its pages are Markdown files with LaTeX in [`wiki/`](wiki/).
- **Ketboard** lists variational energies of neural quantum states on benchmark problems that are defined exactly. Each entry is the energy printed in a versioned arXiv paper, with the table or line it comes from. Instances are defined in [`data/benchmarks.json`](data/benchmarks.json), entries are in [`data/results/`](data/results/).

Spin, Hubbard, t–V and Bose–Hubbard instances on lattices have [short benchmark IDs and downloadable Hamiltonians](docs/hamiltonians.md). Search Ketboard for `KW-0001` to open the 10 × 10 J₁–J₂ model at J₂/J₁ = 1/2.

Pages are marked as drafts until a maintainer has reviewed them.

## Python package

`pip install ketworks` gives you the Hamiltonian of any benchmark from its ID, and finds the benchmark that matches an operator of your own.

```python
import ketworks as kw

problem = kw.benchmark("KW-0001")
H = problem.hamiltonian(backend="netket")    # without backend: an exact dictionary, no NetKet needed
match = kw.identify(H)                       # also in other units, site orders and sign rules
```

`ketworks energies KW-0001` prints the energies recorded for it, from Ketboard and from other methods.

**[Documentation](https://ketworks.org/python/)** with a complete NetKet example and the reference. Its source is [`pages/python.md`](pages/python.md). The exact definitions are in [Hamiltonians and conventions](docs/hamiltonians.md).

## Contributing

Corrections, new pages and new results are welcome as pull requests. Every page has an *Edit this page* link, and the site has a form that prepares a result file from the printed energy and the arXiv identifier. [CONTRIBUTING.md](CONTRIBUTING.md) explains both, with the editorial rules for pages and the eligibility rules for results.

## Running the site locally

```sh
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
npm ci --ignore-scripts
npm test && python -m unittest discover -s tests
python -m nqsbot.build
python -m http.server 8080 --directory dist
```

This needs Python 3.12 and Node.js 22. The build renders LaTeX with KaTeX and writes the site to `dist/`.

## Repository layout

| Path | Contents |
| --- | --- |
| `wiki/` | Ketbook pages; their order and sections are in `wiki/index.json` |
| `data/benchmarks.json` | Ketboard instances: Hamiltonian, cluster, boundaries, couplings, sector |
| `data/results/` | Reviewed Ketboard entries, one file per paper |
| `data/proposals/` | Results for instances not yet defined; never published |
| `site/` | Page templates, styles and scripts; `site/search.mjs` reads Ketboard search queries |
| `site/search-model/`, `tagger/` | The learned search tagger: its weights, and the code that trains it ([tagger/README.md](tagger/README.md)) |
| `nqsbot/` | Validation, paper metadata from arXiv, and the site build |
| `ketworks/` | The Python package, with the mapping from IDs to Hamiltonians |
| `pages/` | Pages outside Ketbook: the Python documentation and About |
| `docs/hamiltonians.md` | Hamiltonians, file format and operator conventions |
| `brand/` | The Ketworks mark, avatar and social-preview image; supporter logos in `brand/supporters/` |
| `docs/maintainers.md` | Deployment, repository rules, benchmark IDs and package releases |

## Support

Ketworks is supported by the [Computational Quantum Science Laboratory (CQSL)](https://www.epfl.ch/labs/cqsl/) at [EPFL](https://www.epfl.ch/).

<p>
  <a href="https://www.epfl.ch/labs/cqsl/"><img src="brand/supporters/cqsl.svg" alt="CQSL" height="56"></a>
  &nbsp;&nbsp;&nbsp;
  <a href="https://www.epfl.ch/"><img src="brand/supporters/epfl-logo-red.svg" alt="EPFL" height="40"></a>
</p>

## License

Everything in this repository, the pages and data as well as the code, is released under the [MIT License](LICENSE).
