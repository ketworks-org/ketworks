# Ketboard benchmark IDs and Hamiltonians

Enter a short ID in the Ketboard search box and press Enter. The ID at the top
of the instance links to that page. Choose **Download Hamiltonian (JSON)** for
the complete bond list and sector. The original key is under **Full geometry
and conventions**. Existing links and result files still use that key.

| ID | Square lattice | Boundaries | Parameters | Sector |
| --- | --- | --- | --- | --- |
| [KW-0001](https://ketworks.org/#benchmarks?system=KW-0001) | 10 × 10 | Periodic | J₁ = 1, J₂ = 1/2 | Sᶻ = 0 |
| [KW-0002](https://ketworks.org/#benchmarks?system=KW-0002) | 16 × 16 | Periodic | t = 1, U = 8 | N↑ = N↓ = 112 |
| [KW-0003](https://ketworks.org/#benchmarks?system=KW-0003) | 10 × 10 | Periodic | J = 1 | Sᶻ = 0 |
| [KW-0004](https://ketworks.org/#benchmarks?system=KW-0004) | 6 × 6 | Periodic | J = 1 | Sᶻ = 0 |
| [KW-0005](https://ketworks.org/#benchmarks?system=KW-0005) | 6 × 6 | Open | J = 1 | Sᶻ = 0 |
| [KW-0006](https://ketworks.org/#benchmarks?system=KW-0006) | 8 × 8 | Periodic | t = 1, U = 8 | N↑ = N↓ = 28 |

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
   Give the square-lattice definition a fresh ID in [the mapping](../data/hamiltonians.json).
   IDs do not encode physical parameters or depend on list order.
2. Compare every coupling, sector, boundary and unit with the page. Check
   the bond list independently. The build computes `source_sha256` from the
   complete source row and `operator_sha256` from the expanded `operator`.
   Both use SHA-256 over JSON with sorted object keys, ASCII escapes and
   separators `(",", ":")`, without a trailing newline. The Python helpers
   are `nqsbot.hamiltonians.fingerprint` and `expand`.
3. Run `python -m nqsbot.schema`, `python -m unittest discover -s tests`,
   `npm test` and `python -m nqsbot.build`. Check the downloaded file and
   both links in the PR preview.

A change to the source row requires review even for editorial changes.
Update the source digest only after checking the correspondence again.
Published IDs keep their original key and operator. Assign a new ID to a
different physical problem.
