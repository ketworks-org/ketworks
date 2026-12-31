# Ketboard benchmark IDs and Hamiltonians

Enter a short ID in the Ketboard search box and press Enter. The ID at the top
of the instance links to that page. Choose **Download Hamiltonian (JSON)** for
the complete bond list and sector. The original key is under **Full geometry
and conventions**. Existing links and result files still use that key.

The catalogue covers the L × L square lattices of three models with J = J₁ = t = 1.
The spin models have Sᶻ = 0. The Hubbard instances fix N↑ and N↓.

| IDs | Model | Boundaries | L |
| --- | --- | --- | --- |
| KW-0003, KW-0004, KW-0007 to KW-0015 | Heisenberg | Periodic | 6 to 32 |
| KW-0005, KW-0016 to KW-0035 | Heisenberg | Open | 6 to 52 |
| KW-0001, KW-0036 to KW-0073 | J₁–J₂ | Periodic | 4 to 20 |
| KW-0074 to KW-0090 | J₁–J₂ | Open | 8 to 12 |
| KW-0002, KW-0006, KW-0091 to KW-0121 | Hubbard | Periodic | 4 to 32 |
| KW-0122 to KW-0125 | Hubbard | Open | 4 to 16 |

[KW-0001](https://ketworks.org/#benchmarks?system=KW-0001), for example, is the periodic
10 × 10 J₁–J₂ model at J₂ = 1/2. The page of an instance shows its ID, and
[the mapping](../ketworks/hamiltonians.json) lists the parameters of each one.
New IDs take the next free number, so later additions will not follow these ranges.

Seven 4 × 4 Hubbard instances have a coupling on the logarithmic grid U = 10^(k/9).
Their operators use the value printed on the page, such as U = 3.593813664 for 10^(5/9).
Pass that decimal, since `kw.identify` does not match the unrounded `10 ** (5 / 9)`.

Rectangular and tilted clusters, cylinders, antiperiodic boundaries and other
models have no ID yet.

## Work with exact operators in Python

Run `python -m pip install .` from this checkout with Python 3.11 or newer.
The catalogue ships with the package and works offline.

```python
import ketworks as kw

problem = kw.benchmark("KW-0001")
operator = problem.hamiltonian()
assert operator["sites"] == 100
assert kw.identify(operator) == problem
problem.check_hamiltonian(operator)
```

The default `backend="spec"` returns a fresh dictionary matching the
`operator` section of the download. It is equivalent to `problem.spec()`.
Changing the returned dictionary leaves the problem unchanged.
`kw.identify` and `check_hamiltonian` compare the exact dictionary,
including bond order and fraction spelling. To load a complete downloaded
file, use `kw.load("KW-0001.json")`. Its ID, operator and conventions must
match the installed catalogue. The digest of the page text is not compared,
so an editorial change on the site does not invalidate a download.

## Use an existing NetKet workflow

From a checkout, use Python 3.11 or newer. Choose the command that fits
your environment.

- If NetKet already works, `python -m pip install .` leaves your numerical stack alone.
- For a new environment, `python -m pip install '.[netket]'` installs NetKet 3.23 or later in the 3.x series. This extra limits JAX to 0.12.0.1 or earlier because Flax 0.12.12 fails to import with JAX 0.12.2.
- For a new environment with NetKet 3.22.4, `python -m pip install '.[netket322]'` installs the tested stack with JAX 0.10.1. NetKet 3.22.4 has a separate import failure with JAX 0.12.0.1.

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
If you already have an operator, `problem.check_hamiltonian(H)` raises
`ValueError` on a mismatch. Passing `hilbert` requires the NetKet backend.

### Vary the physics

```python
spin = kw.models.J1J2(L=10, J2=0.5)
assert spin.id == "KW-0001"
custom = spin.replace(L=20, J2=0.45)
assert custom.id is None
assert spin.replace(J2=0).id == "KW-0003"

open_square = kw.models.Heisenberg(L=6, pbc=False)
fermions = kw.models.Hubbard(L=8, U=8, n_up=28, n_down=28)
exact = custom.hamiltonian()
```

Models are immutable. A replacement resolves its ID from the new parameters.
These square lattices have length at least three and default to periodic
boundaries. The spin models use J₁ = 1 and default to total `sz=0`. For odd
lengths give a half-integer sector, for example `sz="1/2"`. Hubbard uses
t = 1 and requires both particle counts. A decimal such as 0.45 means 9/20.
Pass a fraction string for an exact rational like `"1/3"`. The NetKet
operator uses numerical coefficients. The default dictionary keeps exact values.

### NetKet conventions and scope

- The spin Hamiltonian is NetKet's native Heisenberg local operator, with
  coefficients divided by four for the Pauli convention and the sign rule
  disabled. The graph uses color 0 for axial edges and 1 for diagonals.
- The Hubbard Hamiltonian is a native `FermiHubbardJax`. Its Hilbert space
  uses NetKet's down-then-up mode blocks. The API names the populations
  explicitly and converts their order. When moving configurations between
  conventions, exchange the two blocks. The graph is the spatial lattice.
- `kw.identify(H)` requires a unique match among the catalogue
  definitions. It checks the fixed sector and compares the complete local
  spin terms, normal-ordered `FermionOperator2nd` strings, or the JAX
  representation of a freshly constructed `FermiHubbardJax` in the same
  installation. It does not sample states or construct a dense matrix.
  An unsupported operator class, different basis, sign transformation or
  site permutation can fail even if the spectrum is the same.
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

The version 1 operator describes the **total Hamiltonian** with zero constant
shift. Divide its energy by the number of sites for comparison with the
per-site energies on these pages. Sites are numbered from zero as
`i = x + length*y`. Each undirected bond occurs once as `[i, j, coupling]`
with `i < j`. Bonds are sorted by endpoints. Couplings are integers or
reduced fraction strings.

- For `spin`, `counts` gives the number of up spins. Each bond contributes
  J **S**ᵢ · **S**ⱼ with **S** = **σ**/2 in the unrotated basis. J₂ connects both
  diagonal directions. The nearest-neighbor Heisenberg case has J₂ = 0.
- For `hubbard`, `counts` gives the up and down populations in that order.
  Order all up modes before all down modes, with sites ascending in each
  block. A bond of weight t contributes hopping −t in both directions for
  each spin. The only other term is the onsite interaction U n↑ n↓ at each site.

## Adding or reviewing an ID

1. Review the instance in [the benchmark catalogue](../data/benchmarks.json).
   Give the square-lattice definition a fresh ID in [the mapping](../ketworks/hamiltonians.json).
   IDs do not encode physical parameters or depend on list order.
2. Compare every coupling, sector, boundary and unit with the page. The build
   checks them against the Hamiltonian text, sector and boundaries. Check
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
