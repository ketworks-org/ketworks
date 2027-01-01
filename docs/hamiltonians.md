# Hamiltonians and conventions

What each benchmark ID means, how its Hamiltonian is written, and how the
`ketworks` package compares operators. To use the package, start with
**[Ketworks in Python](https://ketworks.org/python/)**: installation, examples and the reference.

## The catalogue

Enter a short ID in the Ketboard search box and press Enter. The ID at the top
of the instance links to that page. Choose **Download Hamiltonian (JSON)** for
the complete bond list and sector. The original key is under **Full geometry
and conventions**. Existing links and result files still use that key.

The catalogue covers 262 of the 280 lattice instances on Ketboard.

| Model | IDs | Clusters |
| --- | --- | --- |
| Heisenberg | KW-0003 to KW-0005, KW-0007 to KW-0035, KW-0126 to KW-0160 | Square, chain, triangular, honeycomb, kagome, pyrochlore |
| J₁–J₂ Heisenberg | KW-0001, KW-0036 to KW-0090, KW-0161 to KW-0173 | Square, chain, triangular, honeycomb |
| Shastry–Sutherland | KW-0174 to KW-0180 | Square |
| Transverse-field Ising | KW-0181 to KW-0194 | Chain, square |
| Hubbard | KW-0002, KW-0006, KW-0091 to KW-0125, KW-0195 to KW-0221 | Square, rectangular, cylinder, tilted, antiperiodic, chain |
| t–t′ Hubbard | KW-0222 to KW-0236 | Square, rectangular, tilted, antiperiodic |
| t–V | KW-0237 to KW-0254 | Square |
| Bose–Hubbard | KW-0255 to KW-0262 | Square |

[KW-0001](https://ketworks.org/#benchmarks?system=KW-0001), for example, is the periodic
10 × 10 J₁–J₂ model at J₂ = 1/2. The page of an instance shows its ID, and
[the mapping](../ketworks/hamiltonians.json) lists the parameters of each one.
New IDs take the next free number, so later additions will not follow these ranges.

Some definitions need a choice that the page leaves open.

- Seven 4 × 4 Hubbard instances have a coupling on the grid U = 10^(k/9). Their
  operators use the decimal printed on the page, such as U = 3.593813664 for 10^(5/9).
- Twelve Hubbard instances are antiperiodic along "one direction". Their operators take y.
  The other choice is the same model with x and y exchanged.
- The page of the 18-site kagome cluster uses primitive vectors at 120°. Its operator
  describes the same cluster with vectors at 60°, as for the other kagome instances.

The gauge theories, the Holstein model and the Kondo–Heisenberg model have no ID. They
need link variables, unbounded phonons or two species per site, which this format lacks.

## The Hamiltonian file

The build writes one file per operator under `dist/hamiltonians/`.
After deployment, the corresponding URL is
`https://ketworks.org/hamiltonians/KW-0001.json` for the first entry.
The main site payload only adds a `short_id` to each participating instance.

```python
from fractions import Fraction
import json
from pathlib import Path

data = json.loads(Path("KW-0001.json").read_text())
h = data["operator"]
assert h["sites"] == 100 and h["counts"] == [50]
assert sum(Fraction(j) == Fraction(1, 2) for i, k, j in h["bonds"]) == 200
```

The operator describes the **total Hamiltonian** with zero constant
shift. Divide its energy by the number of sites for comparison with the
per-site energies on these pages. Sites are numbered from zero, and
`site_order` states how. On the square lattice this is `i = x + length*y`. Each undirected bond occurs once as `[i, j, coupling]`
with `i < j`. Bonds are sorted by endpoints. Couplings are integers or
reduced fraction strings. A bond across an antiperiodic boundary has the opposite sign.

- For `spin`, `counts` gives the number of up spins. Each bond contributes
  J **S**ᵢ · **S**ⱼ with **S** = **σ**/2 in the unrotated basis.
- For `ising`, each bond contributes −J σᶻᵢ σᶻⱼ and each site −h σˣᵢ, in Pauli matrices.
  Nothing is conserved, so there are no `counts`.
- For `hubbard`, `counts` gives the up and down populations in that order.
  Order all up modes before all down modes, with sites ascending in each
  block. A bond of weight t contributes hopping −t in both directions for
  each spin. The only other term is the onsite interaction U n↑ n↓ at each site.
- For `spinless`, `counts` gives the number of fermions. Each bond contributes hopping −t in
  both directions and the repulsion V nᵢ nⱼ.
- For `boson`, `counts` gives the number of particles. Each bond contributes hopping −J in
  both directions and each site U/2 nᵢ (nᵢ − 1). The occupation of a site is not limited.

`problem.hamiltonian()` returns a fresh copy of the `operator` section. Use `kw.load("KW-0001.json")` for a complete download.
Its ID, operator, model parameters and conventions must match the installed
catalogue. An editorial change to the page digest alone does not invalidate it.

Version 2 downloads store the model under `problem`. The loader also accepts
the six original version 1 downloads with `square` and the version 1 preview
with `problem`. It checks the full document against the corresponding layout.
The first six IDs retain their original operator fingerprints.

## Conventions of the NetKet operators

- Exchange models are native Heisenberg local operators, with coefficients divided by four
  for the Pauli convention. The sign rule is off unless you pass `sign_rule=True`. Edge colors of the graph number the
  couplings in the order J₁, J₂, or J, J′.
- The Ising model is an `IsingJax` with J = −1, the ferromagnetic sign in NetKet.
- The Hubbard Hamiltonian is a native `FermiHubbardJax`. Its Hilbert space
  uses NetKet's down-then-up mode blocks. The API names the populations
  explicitly and converts their order. When moving configurations between
  conventions, exchange the two blocks. The graph is the spatial lattice.
- The t–V model is a `FermionOperator2ndJax`. The Bose–Hubbard model is a `BoseHubbardJax`
  that allows all particles on one site, since the benchmarks have no occupation cutoff.

## How operators are compared

`kw.distance` compares two operators as they are. Spin operators are expanded in Pauli strings, fermion operators in products of 1, Z = 1 − 2n,
c and c† on each mode. These sets are orthogonal under the trace, so the coefficients give
the Hilbert–Schmidt distance √(Tr |A − B|² / D), with D the number of states without
particle-number constraint. No state is enumerated. The arguments can be problems, operator
dictionaries or NetKet operators, on the same Hilbert space and sector.

- The class, the order of terms and the normal ordering do not matter. Supported classes are
  `LocalOperator` (including `Heisenberg`), `PauliStrings`, `Ising`, `FermionOperator2nd`,
  `FermiHubbardJax`, `BoseHubbard` and sums of these.
- A uniform field or chemical potential counts through its constant value in the sector.
- For bosons the trace diverges, and the distance is the norm of the difference of the
  coefficients.
- A Hilbert space that truncates the bosons is a different model and is refused.

`kw.identify` allows other conventions. It fits `H ≈ scale * problem + shift` after moving site i to
`match.sites[i]` and applying `match.signs`. It allows a positive scale, a
real constant shift and relative error up to 10⁻⁹ (10⁻⁶ in single precision).
Graph isomorphism supplies candidate site numberings. The search omits
particle–hole transformations and exchanges of up and down spins. A failed
search alone cannot establish that two models differ.

**Use `match.exact` to distinguish strict matches from discovery results.**
A match requiring a conversion or accepted only within tolerance has
`exact=False`. Even a distance of zero in floating point can hide a difference
between two rational inputs. For example,

```python
problem = kw.benchmark("KW-0001")
nearby = problem.replace(J2="5000000000000000001/10000000000000000000")
match = kw.identify(nearby)
assert match.id == problem.id and not match.exact
# problem.check_hamiltonian(nearby) raises ValueError
```

Strict checks compare dictionaries and model specifications before converting
couplings to floating point. For supported NetKet inputs they require equal
expanded coefficients in the same sector, including the constant, after
rounding the benchmark couplings to the operator precision. They use no
relative tolerance. This checks the represented numerical operator. It cannot
recover precision lost before construction. Use the exact dictionary when
the distinction between nearby rational couplings matters. Operators with
a cutoff that can suppress stored matrix elements are rejected.

`kw.nearest` ignores constants and the unit of energy. Changing U in a Hubbard model, for
example, shifts a constant that depends only on the particle numbers. Site numbering and sign
rules still matter there.

## Supported versions

CPU tests cover NetKet 3.22.4, 3.23.0 and the latest release that the
`netket` extra installs. They compare complete small matrices and a NetKet expectation
against direct action in the occupation basis, and they run the examples of the Python page.

- `pip install 'ketworks[netket]'` installs NetKet 3.23 or later in the 3.x series. It limits JAX
  to 0.12.0.1 or earlier because Flax 0.12.12 fails to import with JAX 0.12.2.
- `pip install 'ketworks[netket322]'` installs NetKet 3.22.4 with JAX 0.10.1. NetKet 3.22.4 has
  a separate import failure with JAX 0.12.0.1.

Maintainers add IDs and publish releases as described in [maintainers.md](maintainers.md#benchmark-ids).
