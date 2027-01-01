# ketworks

Exact lattice Hamiltonians for benchmarks of neural quantum states, from
[Ketboard](https://ketworks.org/#benchmarks). Each benchmark has a short ID, such as `KW-0001`
for the periodic 10 × 10 J₁–J₂ model at J₂ = 1/2.

```sh
pip install ketworks
```

The package needs Python 3.11 or newer and no other library. Hamiltonians work offline.
[NetKet](https://www.netket.org) is optional and gives native operators.

## Get a benchmark

```python
import ketworks as kw

problem = kw.benchmark("KW-0001")
spec = problem.hamiltonian()                  # exact dictionary: sites, bonds, sector
H = problem.hamiltonian(backend="netket")     # native NetKet operator, with its H.hilbert
```

## Find the benchmark of your own operator

```python
match = kw.identify(H)        # in any units, site numbering or sign rule
match.id                      # "KW-0001"
match.energy_per_site(E)      # total energy E of H, as listed on Ketboard

kw.nearest(H)                 # closest benchmarks, if there is no match
kw.distance(H, problem)       # Hilbert–Schmidt distance
```

## Get published energies

```python
for entry in problem.energies():              # Ketboard and other methods, lowest first
    print(entry.text, entry.kind, entry.method, entry.source)
```

```sh
ketworks energies KW-0001
```

Energies are read from ketworks.org, so they are always current.

## Define other problems

```python
kw.models.J1J2(L=20, J2=0.45)
kw.models.Heisenberg(L=6, lattice="kagome")
kw.models.Hubbard(L=(4, 16), pbc=(True, False), U=8, n_up=28, n_down=28)
```

The models are Heisenberg, J₁–J₂, Shastry–Sutherland, transverse-field Ising, Hubbard with t′,
t–V and Bose–Hubbard. The lattices are chain, square, triangular, honeycomb, kagome and
pyrochlore.

## NetKet

If NetKet already works in your environment, `pip install ketworks` leaves it alone. For a new
environment, `pip install "ketworks[netket]"` installs both.

New benchmarks come with new releases: `pip install --upgrade ketworks`.

[Documentation](https://ketworks.org/python/) ·
[Source](https://github.com/ketworks-org/ketworks) ·
[Ketboard](https://ketworks.org/#benchmarks)
