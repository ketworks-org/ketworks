# Ketboard benchmark IDs and Hamiltonians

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

## Work with exact operators in Python

Run `pip install ketworks` with Python 3.11 or newer.
The catalogue ships with the package and works offline.

```python
import ketworks as kw

problem = kw.benchmark("KW-0001")
operator = problem.hamiltonian()
assert operator["sites"] == 100
assert kw.identify(operator).problem == problem
problem.check_hamiltonian(operator)
```

The default `backend="spec"` returns a fresh dictionary matching the
`operator` section of the download. It is equivalent to `problem.spec()`.
Changing the returned dictionary leaves the problem unchanged.
`check_hamiltonian` compares the exact dictionary, including bond order and
fraction spelling. Use `kw.load("KW-0001.json")` for a complete download.
Its ID, operator, model parameters and conventions must match the installed
catalogue. An editorial change to the page digest alone does not invalidate it.

Version 2 downloads store the model under `problem`. The loader also accepts
the six original version 1 downloads with `square` and the version 1 preview
with `problem`. It checks the full document against the corresponding layout.
The first six IDs retain their original operator fingerprints.

## Use an existing NetKet workflow

From a checkout, use Python 3.11 or newer. Choose the command that fits
your environment.

- If NetKet already works, `pip install ketworks` leaves your numerical stack alone.
- For a new environment, `pip install 'ketworks[netket]'` installs NetKet 3.23 or later in the 3.x series. This extra limits JAX to 0.12.0.1 or earlier because Flax 0.12.12 fails to import with JAX 0.12.2.
- For a new environment with NetKet 3.22.4, `pip install 'ketworks[netket322]'` installs the tested stack with JAX 0.10.1. NetKet 3.22.4 has a separate import failure with JAX 0.12.0.1.

Request a native operator with `backend="netket"`. The separate `graph()`
method builds the NetKet spatial graph.

```python
import ketworks as kw

problem = kw.benchmark("KW-0001")
H = problem.hamiltonian(backend="netket")
hi = H.hilbert
graph = problem.graph()
assert kw.identify(H).id == "KW-0001"
```

For an existing NetKet state on the same Hilbert space, use
`H = problem.hamiltonian(backend="netket", hilbert=vstate.hilbert)` and
`vstate.expect(H).mean / problem.sites` to estimate energy per site.
If you already have an operator, `kw.identify(H)` finds its benchmark, and
`problem.check_hamiltonian(H)` raises `ValueError` unless it matches as it stands. Passing `hilbert` requires the NetKet backend.

### Compare Hamiltonians

The same Hamiltonian can be written in many ways in NetKet. `kw.distance` compares the
operators themselves.

```python
import netket as nk

mine = nk.operator.Heisenberg(hi, graph, J=[0.25, 0.125], sign_rule=[False, False])
kw.distance(mine, problem)                    # 0.0
kw.distance(problem, problem.replace(J2=0.6)) # 0.61, in units of J1
```

Spin operators are expanded in Pauli strings, fermion operators in products of 1, Z = 1 − 2n,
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

### Find the benchmark of an operator

`kw.identify` searches for a benchmark across changes of convention. To require
a strict match in the benchmark convention, use `problem.check_hamiltonian(H)`.

```python
g = nk.graph.Kagome((6, 6))
H = nk.operator.Heisenberg(nk.hilbert.Spin(0.5, N=108, total_sz=0), g)

match = kw.identify(H)
match.id                      # KW-0146
match.exact                   # False, the conventions differ
match.scale                   # 4.0, NetKet uses Pauli matrices
match.energy(E)               # total energy E of H, in the unit of the benchmark
match.energy_per_site(E)      # comparable with the energies on the page
```

Both take the total energy, such as `vstate.expect(H).mean`. An error bar has no shift, so
divide it by `match.scale * match.problem.sites`.

The search fits `H ≈ scale * problem + shift` after moving site i to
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

`kw.nearest` ranks the benchmarks on the same sites and sector, for an operator that is not
in the catalogue.

```python
custom = kw.models.J1J2(L=10, J2=0.52)
for close, distance, scale in kw.nearest(custom):
    print(close.id, round(distance, 3))
# KW-0001 0.016
# KW-0059 0.023
# KW-0058 0.057
```

The distance is relative to the norm of the operator, from 0 to 1. The unit of energy and
constants do not count: `scale` is the unit that fits best. Changing U in a Hubbard model, for
example, shifts a constant that depends only on the particle numbers. Site numbering and sign
rules still matter here.

### Vary the physics

```python
spin = kw.models.J1J2(L=10, J2=0.5)
assert spin.id == "KW-0001"
custom = spin.replace(L=20, J2=0.45)
assert custom.id is None
assert spin.replace(J2=0).id == "KW-0003"

fermions = kw.models.Hubbard(L=8, U=8, tp=-0.2, n_up=28, n_down=28)
cylinder = kw.models.Hubbard(L=(4, 16), pbc=(True, False), U=8, n_up=28, n_down=28)
twisted = kw.models.Hubbard(L=16, pbc=(True, "anti"), U=8, n_up=107, n_down=107)
tilted = kw.models.Hubbard(L=((12, 12), (12, -12)), U=4, n_up=120, n_down=120)
kagome = kw.models.Heisenberg(L=6, lattice="kagome", sz=18)
ising = kw.models.Ising(L=12, pbc=False, h=3)
```

The models are `J1J2`, `Heisenberg`, `ShastrySutherland`, `Ising`, `Hubbard`, `TV` and
`BoseHubbard`. They are immutable. A replacement resolves its ID from the new parameters.

`L` counts unit cells: one length, one per direction, or the period vectors of a tilted
cluster. `lattice` is `square` by default, or `chain`, `triangular`, `honeycomb`, `kagome` or
`pyrochlore`. `pbc` is a boolean or one per direction, with `"anti"` for antiperiodic fermions.
Clusters so small that a bond would count twice are refused.

The first coupling is one: J₁, t, the hopping or exchange J, and J′ for Shastry–Sutherland.
The spin models default to total `sz=0`. For an odd number of sites give a half-integer
sector, for example `sz="1/2"`. A decimal such as 0.45 means 9/20. Pass a fraction string for
an exact rational like `"1/3"`. The NetKet operator uses numerical coefficients. The default
dictionary keeps exact values.

### NetKet conventions and scope

- Exchange models are native Heisenberg local operators, with coefficients divided by four
  for the Pauli convention and the sign rule disabled. Edge colors of the graph number the
  couplings in the order J₁, J₂, or J, J′.
- The Ising model is an `IsingJax` with J = −1, the ferromagnetic sign in NetKet.
- The Hubbard Hamiltonian is a native `FermiHubbardJax`. Its Hilbert space
  uses NetKet's down-then-up mode blocks. The API names the populations
  explicitly and converts their order. When moving configurations between
  conventions, exchange the two blocks. The graph is the spatial lattice.
- The t–V model is a `FermionOperator2ndJax`. The Bose–Hubbard model is a `BoseHubbardJax`
  that allows all particles on one site, since the benchmarks have no occupation cutoff.
- CPU tests cover NetKet 3.22.4, 3.23.0 and the latest release that the
  `netket` extra installs. They compare complete small
  matrices and a NetKet expectation against direct action in the occupation basis.

## Using the data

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

## Adding or reviewing an ID

1. Review the instance in [the benchmark catalogue](../data/benchmarks.json).
   Give the definition a fresh ID in [the mapping](../ketworks/hamiltonians.json).
   IDs do not encode physical parameters or depend on list order.
2. Compare every coupling, sector, boundary and unit with the page. The build
   reads the problem again from the Hamiltonian, geometry and sector of the page
   (`problem_of`) and rejects any difference or unknown wording. Check
   the bond list independently. The build computes `source_sha256` from the
   fields of the source row that state the problem (`SOURCE_FIELDS` in
   [nqsbot/hamiltonians.py](../nqsbot/hamiltonians.py)) and `operator_sha256` from the expanded `operator`.
   Both use SHA-256 over JSON with sorted object keys, ASCII escapes and
   separators `(",", ":")`, without a trailing newline. The Python helpers
   are `nqsbot.hamiltonians.source_fingerprint`,
   `ketworks.catalogue.fingerprint` and `problem.spec()`.
3. Run `python -m nqsbot.schema`, `python -m unittest discover -s tests`,
   `npm test` and `python -m nqsbot.build`. Check the downloaded file and
   both links in the PR preview.

A change to one of these fields requires review even if it is editorial.
Links, categories and descriptions can change freely. Update the source digest only after checking the correspondence again.
Published IDs keep their original key and operator. Assign a new ID to a
different physical problem.

## Releasing the package

The catalogue ships inside the package, so new IDs reach users with a new release.

1. Raise `version` in [pyproject.toml](../pyproject.toml) in a pull request and merge it.
   PyPI never accepts the same version twice.
2. On GitHub, publish a release whose tag is `v` followed by that version, such as `v0.1.0`.
   The [release workflow](../.github/workflows/release.yml) tests the package and uploads it.
