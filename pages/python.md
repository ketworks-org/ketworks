# Ketworks in Python

The `ketworks` package gives you the Hamiltonian of a [Ketboard](../#benchmarks) benchmark from its short ID, and finds the benchmark that matches an operator of your own. It covers 262 lattice instances. Hamiltonians work offline, and published energies are read from this site. [NetKet](https://www.netket.org) is optional.

## Install

```sh
pip install ketworks
```

This needs Python 3.11 or newer and installs no other library. If NetKet already works in your environment, it stays as it is. To install both in a new environment:

```sh
pip install "ketworks[netket]"
```

New benchmarks arrive with new releases, so upgrade with `pip install --upgrade ketworks`.

## Load a benchmark

Every lattice instance with an ID shows it at the top of its Ketboard page. [KW-0001](../#benchmarks?system=KW-0001) is the periodic 10 × 10 $J_1$–$J_2$ model at $J_2/J_1 = 1/2$.

```python
import ketworks as kw

problem = kw.benchmark("KW-0001")
problem.sites                                # 100
H = problem.hamiltonian(backend="netket")    # NetKet operator
H.hilbert                                    # its Hilbert space, with the sector
```

The total energy of `H` divided by `problem.sites` is the energy on the page. For a model on a lattice, `problem.graph()` returns the NetKet graph. Some samplers and networks need it. NetKet keeps only the edges, and only in some operators, such as `H.edges` of Ising and Bose–Hubbard. All current benchmarks are lattice models, but code for any problem should not rely on a graph.

`problem.hamiltonian()` without a backend returns a dictionary with the exact couplings and needs no NetKet.

## Train a state

This example trains a small restricted Boltzmann machine on [KW-0126](../#benchmarks?system=KW-0126), the periodic Heisenberg chain of 16 spins. It takes about half a minute on a CPU.

The network has real parameters and cannot represent the signs of an antiferromagnet. `sign_rule=True` rotates the spins on one sublattice, which removes these signs and leaves the energy unchanged.

```python
import ketworks as kw
import netket as nk
import optax

problem = kw.benchmark("KW-0126")
H = problem.hamiltonian(backend="netket", sign_rule=True)

state = nk.vqs.MCState(
    nk.sampler.MetropolisExchange(H.hilbert, graph=problem.graph()),
    nk.models.RBM(alpha=2),
    n_samples=1024,
    seed=1,
    sampler_seed=2,
)
driver = nk.VMC(
    H,
    optax.sgd(0.02),
    variational_state=state,
    preconditioner=nk.optimizer.SR(diag_shift=0.01),
)
driver.run(300)

state.n_samples = 16384
energy = state.expect(H)
per_site = energy.mean.real / problem.sites
error = energy.error_of_mean / problem.sites
print(f"{per_site:.5f} ± {error:.5f}")
```

One run printed −0.44625 ± 0.00004. The exact energy is −0.446394 per site, and Ketboard lists −0.446383 for a vision transformer. Your digits depend on the versions of NetKet and JAX.

If your energy is for a paper, [submit it](../#submit).

## Get published energies

`energies` returns what is recorded for a benchmark: the neural quantum states on Ketboard and the energies of other methods, such as exact diagonalization or DMRG. They are in the unit of the page, lowest first.

```python
problem = kw.benchmark("KW-0036")            # J1-J2 model on 4 × 4 sites
for entry in problem.energies():
    print(entry.text, entry.kind, entry.method, entry.source)

lowest = problem.energies()[0]
lowest.energy, lowest.error                  # numbers, to compare with your own
lowest.url                                   # the paper
```

The same from the command line:

```sh
ketworks energies KW-0036
ketworks energies KW-0001 --only references
ketworks energies KW-0001 --json
```

`kind` is `"neural"` for a neural quantum state. Other methods are `"exact"`, `"upper bound"` if the energy is variational, or `"estimate"` if it is not, such as an extrapolation. An estimate can lie below the exact energy.

`kw.energies` and the command also accept the key of an instance without an ID, such as `mol-be-isolated-atom-s0`. The key is at the top of its page. Each call reads the current data from ketworks.org, so it needs a connection.

## Match your own operator

If your script builds its own operator, `kw.identify` finds the benchmark and converts the energy. It accepts a different unit of energy, a constant shift, another numbering of the sites and other signs of the basis states. `match.exact` is true only if nothing had to be converted.

```python
kagome = nk.graph.Kagome((6, 6))
H = nk.operator.Heisenberg(nk.hilbert.Spin(0.5, N=108, total_sz=0), kagome)

match = kw.identify(H)
match.id       # "KW-0146"
match.exact    # False, the conventions differ
match.scale    # 4.0, from Pauli matrices to spins
```

`match.energy_per_site(E)` turns the total energy `E` of your operator into the energy per site on Ketboard.

It raises `ValueError` if nothing matches. `kw.nearest` then lists the closest benchmarks on the same sites and sector. The distance goes from 0 to 1, and 0.05 means couplings that differ by about 5 %.

```python
custom = kw.models.J1J2(L=10, J2=0.52)
for close, distance, scale in kw.nearest(custom):
    print(close.id, round(distance, 3))
# KW-0001 0.016
# KW-0059 0.023
# KW-0058 0.057
```

To be sure that a script uses exactly the operator of a benchmark, call `problem.check_hamiltonian(H)`. It raises `ValueError` on any difference, including units and signs.

## Define a model

The same classes describe problems that are not on Ketboard. Change any parameter with `replace`. The `id` is `None` if the result is not a benchmark.

```python
larger = kw.benchmark("KW-0001").replace(L=20, J2=0.45)
larger.id                                    # None

cylinder = kw.models.Hubbard(L=(4, 16), pbc=(True, False), U=8, n_up=28, n_down=28)
twisted = kw.models.Hubbard(L=16, pbc=(True, "anti"), U=8, n_up=107, n_down=107)
tilted = kw.models.Hubbard(L=((12, 12), (12, -12)), U=4, n_up=120, n_down=120)
kagome = kw.models.Heisenberg(L=6, lattice="kagome", sz=18)
```

- `L` counts unit cells: one length, one per direction, or the period vectors of a tilted cluster.
- `pbc` is `True`, `False` or, for fermions, `"anti"`, once or per direction.
- `lattice` is `"square"`, `"chain"`, `"triangular"`, `"honeycomb"`, `"kagome"` or `"pyrochlore"`.
- Decimals are exact: 0.45 means 9/20. Write other fractions as a string, such as `"1/3"`.

## Reference

### Functions

| Function | Result |
| --- | --- |
| `kw.benchmark(code)` | The problem with this ID, such as `"KW-0001"`. |
| `kw.energies(benchmark)` | The published energies of a problem, an ID or a Ketboard key, lowest first. |
| `kw.identify(operator)` | A match with a benchmark in any convention. Raises `ValueError` if there is none. |
| `kw.nearest(operator, n=3)` | The `n` closest benchmarks on the same sites and sector, as `(problem, distance, scale)`. |
| `kw.distance(a, b)` | Hilbert–Schmidt distance $\sqrt{\operatorname{Tr}\lvert A-B\rvert^2/D}$ in the unit of the operators. Conventions matter here. |
| `kw.load(path)` | The problem in a Hamiltonian file downloaded from Ketboard, after checking it. |

An `operator` is a NetKet operator, a dictionary from `problem.hamiltonian()` or a problem. `identify` and `nearest` also take `problems=[...]` to search your own list instead of the benchmarks.

### Models

Every model takes `L`, `pbc=True` and `lattice="square"`, and its own parameters.

| Model | Own parameters | Unit |
| --- | --- | --- |
| `kw.models.Heisenberg` | `sz=0` | $J$ |
| `kw.models.J1J2` | `J2=0`, `sz=0` | $J_1$ |
| `kw.models.ShastrySutherland` | `J`, `sz=0` | $J'$ |
| `kw.models.Ising` | `h` | $J$ |
| `kw.models.Hubbard` | `U`, `n_up`, `n_down`, `tp=0` | $t$ |
| `kw.models.TV` | `V`, `n` | $t$ |
| `kw.models.BoseHubbard` | `U`, `n` | $J$ |

All arguments are given by name. `ShastrySutherland` exists only on the periodic square lattice. Problems cannot be changed after they are made.

### Problems

| Attribute or method | Result |
| --- | --- |
| `problem.id` | The ID, or `None` for a custom problem. |
| `problem.sites` | The number of sites. |
| `problem.unit` | The unit of energy. |
| `problem.hamiltonian()` | A dictionary with the exact bonds, couplings and sector. |
| `problem.hamiltonian(backend="netket")` | The NetKet operator. Options: `hilbert`, to use the Hilbert space of an existing state, and `sign_rule=True`, for Marshall's sign rule in exchange models with two sublattices. |
| `problem.hilbert()` | The same Hilbert space as `H.hilbert`, without building the operator. |
| `problem.graph()` | The NetKet graph of a lattice model, for samplers and networks. Edge colors number the couplings. |
| `problem.energies()` | The published energies, as `kw.energies(problem)`. |
| `problem.replace(**changes)` | A new problem with other parameters. |
| `problem.check_hamiltonian(operator)` | Nothing if the operator is the same. Raises `ValueError` otherwise. |

### Energies

| Attribute | Value |
| --- | --- |
| `entry.energy`, `entry.error` | Numbers. The error is `None` if none is given. |
| `entry.text` | The energy with its error bar, such as `"-0.49755(1)"`. |
| `entry.kind` | `"neural"`, `"exact"`, `"upper bound"` or `"estimate"`. |
| `entry.method`, `entry.source`, `entry.url` | The method, the citation and the link to the paper. |
| `entry.unit` | The unit and normalization, such as `"J1 per site"`. |

### Matches

`kw.identify` finds `operator = scale * problem + shift`, after a change of site numbers and signs.

| Attribute or method | Result |
| --- | --- |
| `match.id`, `match.problem` | The benchmark. |
| `match.exact` | Whether the operator already has the convention of the benchmark. |
| `match.energy_per_site(E)` | The energy per site as on Ketboard, from the total energy `E` of your operator. |
| `match.energy(E)` | The same for the total energy. |
| `match.scale`, `match.shift` | The factor and the constant. Divide an error bar by `match.scale * match.problem.sites`. |
| `match.sites`, `match.signs` | The site of the benchmark for each of your sites, and the sign of each mode. |

### Conventions

Site order, operator signs, the order of spin-up and spin-down modes, and the file format are in [Hamiltonians and conventions](https://github.com/ketworks-org/ketworks/blob/main/docs/hamiltonians.md). Report a problem on [GitHub](https://github.com/ketworks-org/ketworks/issues).
