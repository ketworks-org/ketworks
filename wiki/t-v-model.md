# Spinless t–V model

> **In brief.** The t–V model describes spinless fermions with nearest-neighbour hopping $t$ and nearest-neighbour repulsion $V$. It is the simplest interacting lattice-fermion problem: the sign structure comes from fermionic exchange alone. Ketboard compares periodic $L\times L$ square tori at fixed particle number: $4\times4$ and $6\times6$ away from half filling, where exact diagonalization gives the exact energy, and $8\times8$ at half filling, where DMRG gives an upper bound. The tables on this page are generated from Ketboard and from those references.

Notation follows the [conventions page](../notation/). Reviewed entries live in [Ketboard](../../#benchmarks?family=t%E2%80%93V), not here.

## Hamiltonian and instances

For spinless fermions with annihilation operators $c_i$ and occupations $n_i=c_i^\dagger c_i$,

$$
H=-t\sum_{\langle i,j\rangle}\left(c_i^\dagger c_j+c_j^\dagger c_i\right)+V\sum_{\langle i,j\rangle}n_i n_j,
$$

where $\langle i,j\rangle$ runs over nearest-neighbour bonds, each counted once, with $t=1$ and $V\ge0$.

- **Energy.** The sources print total energies in units of $t$. The tables below give the energy per site, $E/L^2$.
- **Sector.** The number of fermions $N$ is fixed: canonical, with no chemical-potential term. Half filling means $N=L^2/2$.
- **Boundary conditions.** Periodic in both directions, with no twist.
- **Instances.** $4\times4$ with $N=5$ and $6\times6$ with $N=13$, at $V/t=0.01$, $0.1$, $1$ and $10$, from the Varbench data release (Wu et al., arXiv:2302.04919). $6\times6$ with $N=9$, $12$ and $15$ at $V/t$ up to $6$, and $8\times8$ at half filling with $V/t=1$, $2$ and $4$, from Humeniuk, Wan and Wang (arXiv:2210.05871).

**Conventions to check.** The interaction is also written in the particle–hole symmetric form $V\sum_{\langle i,j\rangle}(n_i-\tfrac12)(n_j-\tfrac12)$. On the $L\times L$ square torus, with four bonds per site and $2L^2$ bonds, that Hamiltonian is $H-2VN+VL^2/2$, so at fixed $N$ its energies are shifted by a known constant, $-VL^2/2$ at half filling. An entry in that convention states it. A sum over ordered pairs counts each bond twice and doubles both $t$ and $V$.

## Why the t–V model

**Fermionic signs without spin.** With one species and a density–density interaction, the only source of signs is the exchange of identical fermions. Neural states for this model start from a Slater determinant and add correlations through a Jastrow factor, a backflow transformation of the orbitals, or a symmetry projection. Ketboard entries span these choices: a Slater determinant times a restricted Boltzmann machine, a convolutional backflow with translation projection (Romero, Nys and Carleo, arXiv:2406.09077, whose ground-state energies are released in Varbench), and an autoregressive network as the Jastrow factor (arXiv:2210.05871).

**Shells of the free Fermi sea.** At $V=0$ the orbitals are plane waves with $\varepsilon_{\mathbf k}=-2t(\cos k_x+\cos k_y)$ and $\mathbf k=\tfrac{2\pi}{L}(m,n)$. On the $4\times4$ torus the lowest levels hold $1$ and $4$ states, so $N=5$ fills a closed shell. On $6\times6$ they hold $1$, $4$, $4$, $4$ and then $10$ states, so $N=5$, $9$ and $13$ are closed shells and $N=12$ and $15$ are not: their non-interacting ground state is degenerate, and a single Slater determinant is not fixed by symmetry. On $8\times8$ at half filling, $14$ of the $64$ orbitals have $\varepsilon_{\mathbf k}=0$ and $7$ fermions occupy them.

**Exact references, and where they stop.** At half filling on a bipartite lattice with $V\ge0$, quantum Monte Carlo has no sign problem (Huffman and Chandrasekharan, arXiv:1311.0034; Li, Jiang and Yao, arXiv:1408.2269). Both constructions need half filling. Away from it the only exact energies here are from exact diagonalization: Varbench reaches $6\times6$ with $N=13$, while Humeniuk, Wan and Wang give no exact energy for $N=15$, whose Hilbert space they call too large (arXiv:2210.05871, caption of Table `tab:arSJ_vs_ED`).

## Known energies

The tables are generated when the site is built, from the reviewed Ketboard entries and the reference energies stored with them; they change when an entry is added. Energies per site in units of $t$.

**$4\times4$, $N=5$**, against exact diagonalization (Varbench, computed with NetKet):

```ketboard
summary
instances: tv-square-4x4-pbc-*-n5
```

At $V/t=10$ the three neural states differ most:

```ketboard
entries
instances: tv-square-4x4-pbc-v10-n5
```

**$6\times6$, $N=13$**, against exact diagonalization (Varbench, computed with lattice-symmetries):

```ketboard
summary
instances: tv-square-6x6-pbc-*-n13
```

**$6\times6$, $N=9$, $12$ and $15$**, against the exact energies printed by Humeniuk, Wan and Wang (arXiv:2210.05871, Table `tab:arSJ_vs_ED`). $N=15$ has no exact reference.

```ketboard
summary
instances: tv-square-6x6-pbc-v1-n9 tv-square-6x6-pbc-v3-n9 tv-square-6x6-pbc-v6-n9 tv-square-6x6-pbc-v1-n12 tv-square-6x6-pbc-v3-n12 tv-square-6x6-pbc-v6-n12 tv-square-6x6-pbc-v6-n15
```

**$8\times8$ at half filling**, against DMRG with bond dimension $4096$ (arXiv:2210.05871, Table `tab:L8Np32`):

```ketboard
summary
instances: tv-square-8x8-pbc-*-n32
```

The autoregressive Slater–Jastrow energies on these tori lie above the Hartree–Fock energies printed in the same table, at all three values of $V/t$. The continuous-time quantum Monte Carlo energies of that table (Wang et al., arXiv:1501.00986) are not used as references: at $V/t=4$ the Monte Carlo value lies above the DMRG upper bound.

**Not recorded.**
- **Two-body Jastrow rows of Varbench.** The rows labelled "Slater-Jastrow (RBM) Ansatz with K=0 projections" use a two-body, translation-invariant Jastrow factor: in the Varbench methods code (`programs/tV_model_bf/symm_models.py`), `jastrow_rbm` is false by default and `run_nqs.py` does not set it. Without a neural network these states are not entries. The backflow rows with $K=0$ projection are entries because the backflow is a convolutional network; their Jastrow factor is the same two-body one.
- **Extrapolations.** The variance-extrapolated energies of arXiv:2210.05871 (Table `tab:arSJ_vs_ED`, fifth column).
- **Figure-only data.** Romero, Nys and Carleo (arXiv:2406.09077) show ground-state and low-lying excited energies up to $10\times10$ in figures only; their $4\times4$ and $6\times6$ ground-state energies are the Varbench rows above, credited to arXiv:2302.04919.
- **Excitation energies.** The energies of the lowest states in other momentum or point-group sectors.

## Candidates not yet on Ketboard

- **The 32-site chain at half filling**, $V/t=1$, $2$ and $4$ (Varbench `tV/chain_32_P_16_*`). Exact diagonalization, DMRG and quantum Monte Carlo energies are released; there is no neural energy yet.
- **$10\times10$ with open boundaries at half filling.** Zhou, Zhou and Liang (arXiv:2308.11823) compare tensor-represented backflow states with fermionic PEPS at three values of $V/t$, but print no error bars, and Ketboard has no open-boundary t–V instance.

## Reporting a result for these instances

1. State the Hamiltonian with its interaction convention, the lattice $L\times L$ with periodic boundaries, $N$ and $V/t$.
2. Give the energy, total or per site, in units of $t$, with its error bar from a dedicated evaluation of the final state, and the number of samples; the [binning analysis](../variational-monte-carlo/) applies.
3. Report the variance or the V-score if available (Wu et al., arXiv:2302.04919).
4. Name the Jastrow factor and any symmetry projection: a state whose only correlation factor is a two-body Jastrow is not a neural state.
5. Give the printed digits exactly as in the paper, with the arXiv version, table and row, through the [Ketboard form](../../#submit). The form has no t–V template yet: "Add an instance like this one" on an instance page opens a proposal from the existing definition, and a curator adds the instance.

## References

- E. F. Huffman, S. Chandrasekharan, *Solution to sign problems in half-filled spin-polarized electronic systems*, arXiv:1311.0034 (2013). Fermion-bag quantum Monte Carlo without a sign problem at half filling on bipartite lattices.
- Z.-X. Li, Y.-F. Jiang, H. Yao, *Solving fermion sign problem in quantum Monte Carlo by Majorana representation*, arXiv:1408.2269 (2014). Majorana-representation quantum Monte Carlo without a sign problem at half filling.
- L. Wang, M. Iazzi, P. Corboz, M. Troyer, *Efficient continuous-time quantum Monte Carlo method for the ground state of correlated fermions*, arXiv:1501.00986 (2015). The continuous-time Monte Carlo energies quoted at half filling.
- L. Wang, Y.-H. Liu, M. Troyer, *Stochastic series expansion simulation of the $t$-$V$ model*, arXiv:1602.02095 (2016). The source Varbench links for its quantum Monte Carlo energies.
- S. Humeniuk, Y. Wan, L. Wang, *Autoregressive neural Slater-Jastrow ansatz for variational Monte Carlo simulation*, arXiv:2210.05871 (2022). Autoregressive Slater–Jastrow energies on all t–V instances, with exact, Hartree–Fock, DMRG and Monte Carlo energies.
- D. Wu et al., *Variational benchmarks for quantum many-body problems*, arXiv:2302.04919 (2023). The Varbench data release: the $4\times4$ and $6\times6$ instances, their exact and DMRG energies, and the V-score.
- Y.-T. Zhou, Z.-W. Zhou, X. Liang, *Solving Fermi-Hubbard-type models by tensor representations of backflow corrections*, arXiv:2308.11823 (2023). $10\times10$ open-boundary energies against fermionic PEPS.
- I. Romero, J. Nys, G. Carleo, *Spectroscopy of two-dimensional interacting lattice electrons using symmetry-aware neural backflow transformations*, arXiv:2406.09077 (2024). Group-equivariant neural backflow away from half filling, ground and low-lying excited states up to $10\times10$.
