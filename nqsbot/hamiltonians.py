"""Expand Ketboard lattice definitions into exact, downloadable operators."""

import json
import re

from ketworks import models
from ketworks.catalogue import _unique, document, fingerprint, from_description


# Fields of a benchmark row that state the problem. Links, categories and descriptions can
# change without a review of the mapping; problem_of compares the family and lattice.
SOURCE_FIELDS = ("sites", "geometry", "hamiltonian", "hamiltonian_latex", "parameters_latex", "sector",
                 "instance_label", "lattice_size", "boundary_conditions", "unit", "per")


_NUMBER = r"-?[0-9]+(?:\.[0-9]+)?"
_EXCHANGE = "spin-1/2 operators S = sigma/2; "
_HOP = r"\(c†_is c_js \+ h\.c\.\)"

# The complete Hamiltonian text of each supported family. Named groups are the couplings that vary.
# A coupling on a logarithmic grid, "U = 10^(5/9) = 3.593813664", takes the printed decimal value.
# The boundary conditions that some rows repeat after the constant are read from the geometry.
HAMILTONIANS = {
    "Heisenberg": (models.J1J2, rf"H = J sum_<ij> S_i · S_j; {_EXCHANGE}J = 1; no constant shift"),
    "J₁–J₂ Heisenberg": (models.J1J2, rf"H = J1 sum_<ij> S_i · S_j \+ J2 sum_<<ij>> S_i · S_j; {_EXCHANGE}"
                                      rf"J1 = 1; J2 = (?P<J2>{_NUMBER}); no constant shift"),
    "Shastry–Sutherland": (models.ShastrySutherland,
                           rf"H = J sum_<ij> S_i · S_j \+ J' sum_dimers S_i · S_j; {_EXCHANGE}"
                           rf"J' = 1; J = (?P<J>{_NUMBER}); no constant shift"),
    "Transverse-field Ising": (models.Ising, r"H = -J sum_<ij> sigma\^z_i sigma\^z_j - h sum_i sigma\^x_i; "
                                             rf"Pauli matrices; J = 1; h = (?P<h>{_NUMBER}); no constant shift"),
    "Hubbard": (models.Hubbard, rf"H = -t sum_<ij>,s {_HOP} \+ U sum_i n_iup n_idown; t = 1; "
                                rf"U = (?:10\^\(-?[0-9]+/[0-9]+\) = )?(?P<U>{_NUMBER}); tprime = 0; "
                                r"no chemical-potential term or constant shift"
                                r"(?P<twist>; antiperiodic boundary condition along y|"
                                r"; periodic boundary condition along one direction and antiperiodic along the other)?"),
    "t–t′ Hubbard": (models.Hubbard, rf"H = -t sum_<ij>,s {_HOP} - t' sum_<<ij>>,s {_HOP} \+ U sum_i n_iup n_idown; "
                                     rf"t = 1; t' = (?P<tp>{_NUMBER}); U = (?P<U>{_NUMBER}); "
                                     r"no chemical-potential term or constant shift"
                                     r"(?P<twist>; antiperiodic boundary condition along y for both hoppings)?"),
    "t–V": (models.TV, r"H = -t sum_<ij> \(c†_i c_j \+ c†_j c_i\) \+ V sum_<ij> n_i n_j; spinless fermions; t = 1; "
                       rf"V = (?P<V>{_NUMBER}); no chemical-potential term or constant shift"),
    "Bose–Hubbard": (models.BoseHubbard, r"H = -J sum_<ij> \(b†_i b_j \+ h\.c\.\) \+ \(U/2\) sum_i n_i \(n_i - 1\); "
                                         rf"J = 1; U = (?P<U>{_NUMBER}); no truncation of the occupation per site; "
                                         r"no chemical-potential term or constant shift"),
}

# Boundary conditions as stated in the geometry and repeated in their own field.
# Where a row does not say which direction is antiperiodic, the operator takes y.
_ALONG = r"\(hopping across (?:the y|that) boundary changes sign\)"
BOUNDARIES = {
    r"open in all directions": (False, "Open in all directions"),
    r"periodic": (True, "Periodic"),
    r"periodic in both directions(?: \(no twist\))?": (True, "Periodic in both directions"),
    r"periodic along both primitive vectors": (True, "Periodic along both primitive vectors"),
    r"periodic along x, open along y": ((True, False), "Periodic along x, open along y"),
    rf"periodic along x and antiperiodic along y {_ALONG}": (
        (True, "anti"), "Periodic along x, antiperiodic along y"),
    rf"periodic along one direction and antiperiodic along the other {_ALONG}": (
        (True, "anti"), "Periodic along one direction, antiperiodic along the other"),
}

_N, _Z = "([0-9]+)", "(-?[0-9]+)"
_NEAR = "each nearest-neighbor bond counted once"
_HOPS = r"nearest-neighbor hopping t and next-nearest-neighbor \(diagonal\) hopping t'|nearest-neighbor hopping only"
_FCC = (r"pyrochlore lattice: face-centered cubic Bravais vectors e1 = \(1, 1, 0\), e2 = \(0, 1, 1\), "
        r"e3 = \(1, 0, 1\), with four sites per cell at 0 and e_alpha/2 \(alpha = 1, 2, 3\), forming a tetrahedron; ")
_DIMERS = (r"J on every nearest-neighbor bond, counted once; J' on one diagonal of every other plaquette in the "
           r"orthogonal-dimer \(Shastry-Sutherland\) pattern: the plaquette with lower-left corner \(x, y\) carries "
           r"the dimer \(x, y\)-\(x\+1, y\+1\) when x and y are both even and the dimer \(x\+1, y\)-\(x, y\+1\) "
           r"when both are odd, so that every site belongs to exactly one dimer \([0-9]+ dimers, one quarter of the "
           r"next-nearest-neighbor pairs\)")

# Complete geometry texts: pattern, lattice and the period vectors or lengths built from its groups.
# A named group "boundary" is looked up in BOUNDARIES. The other clusters are periodic.
GEOMETRIES = [
    (rf"{_N} by {_N} (?:square|rectangular) lattice(?: with sites \(x, y\)| \({_N} sites along x, {_N} along y\))?; "
     rf"(?P<boundary>[^;]+); (?:{_NEAR}|each nearest-neighbor and diagonal next-nearest-neighbor bond counted once|"
     rf"{_HOPS}|{_DIMERS})", "square", lambda x, y, a, b: (x, y) if (a or x, b or y) == (x, y) else None),
    (rf"{_N}-site cluster of the square lattice spanned by the periodic vectors \({_Z}, {_Z}\) and \({_Z}, {_Z}\), "
     rf"an? {_N}√2 by {_N}√2 square tilted by 45 degrees; (?P<boundary>[^;]+); (?:{_HOPS})", "square",
     lambda n, a, b, c, d, *_: ((a, b), (c, d))),
    (rf"chain of {_N} sites; (?P<boundary>[^;]+); (?:{_NEAR}|{_HOPS})", "chain", lambda x: (x,)),
    (rf"{_N} by {_N} triangular Bravais lattice; (?P<boundary>[^;]+); nearest-neighbor displacements "
     r"\(1,0\), \(0,1\), \(1,-1\), each undirected bond counted once", "triangular", lambda x, y: (x, y)),
    (rf"triangular Bravais lattice with primitive vectors a1 = \(1, 0\) and a2 = \(1/2, sqrt\(3\)/2\); the {_N}-site "
     rf"cluster periodic along T1 = {_N} a1 \+ {_N} a2 = \([^=]*\) and T2 = {_N} a1 - {_N} a2 = \([^=]*\), which is not "
     r"an L by L rhombus; nearest-neighbor displacements a1, a2 and a2 - a1(?:; next-nearest neighbors at distance "
     r"sqrt\(3\) \(displacements a1 \+ a2, 2 a2 - a1 and a2 - 2 a1\);|,) each undirected bond counted once\. "
     r"This is the .*", "triangular", lambda n, a, b, c, d: ((a, b), (c, -d))),
    (rf"{_N} by {_N} honeycomb lattice \(two sites per unit cell, {_N} sites\); (?P<boundary>[^;]+); {_NEAR}",
     "honeycomb", lambda x, y, n: (x, y)),
    (rf"kagome lattice of {_N} by {_N} unit cells with three sites each \({_N} sites\); Bravais vectors a1 = \(1, 0\) "
     rf"and a2 = \(1/2, sqrt\(3\)/2\), sites at 0, a1/2 and a2/2 in each cell; periodic along {_N} a1 and {_N} a2 "
     rf"\(rhombic torus\); {_NEAR}", "kagome", lambda x, y, n, a, b: (x, y) if (x, y) == (a, b) else None),
    # Vectors at 120 degrees: b2 = a2 - a1. The sites are those of the entry above, moved by a1/2 or a2/2.
    (rf"kagome lattice of {_N} by {_N} unit cells with three sites each; Bravais vectors a1 = \(1, 0\) and "
     rf"a2 = \(-1/2, sqrt\(3\)/2\), {_N} cells along a1 and {_N} along a2; sites at \(1/2, 0\), \(1/4, sqrt\(3\)/4\) "
     rf"and \(3/4, sqrt\(3\)/4\) in each cell; periodic along a1 and a2; {_NEAR}\. This is the .*", "kagome",
     lambda x, y, a, b: ((x, 0), (-y, y)) if (x, y) == (a, b) else None),
    (rf"{_FCC}{_N} by {_N} by {_N} cells along e1, e2, e3 \({_N} sites\); periodic along e1, e2 and e3; "
     r"each nearest-neighbor bond counted once \(12 bonds per cell\)\. Cluster .*", "pyrochlore",
     lambda x, y, z, n: (x, y, z)),
    # The cubic axes of length 2 are e1 - e2 + e3, e1 + e2 - e3 and -e1 + e2 + e3.
    (r"pyrochlore lattice in its conventional cubic cell of edge 2 \(in units where the FCC primitive vectors are "
     rf"\(1, 1, 0\), \(0, 1, 1\), \(1, 0, 1\)\), 16 sites per cubic cell; {_N} by {_N} by {_N} cubic cells \({_N} sites\); "
     rf"periodic along the three cubic axes; {_NEAR}\. The .*", "pyrochlore",
     lambda x, y, z, n: ((x, -x, x), (y, y, -y), (-z, z, z))),
]

SECTORS = {
    models.J1J2: rf"Total Sz = (?P<sz>{_NUMBER})(?:;| \(magnetization).*",
    models.ShastrySutherland: rf"Total Sz = (?P<sz>{_NUMBER});.*",
    models.Ising: r"Full Hilbert space;.*",
    models.Hubbard: rf"Nup = (?P<n_up>{_N}); Ndown = (?P<n_down>{_N});.*",
    models.TV: rf"N = (?P<n>{_N}) spinless fermions(?: \(half filling\))?;.*",
    models.BoseHubbard: rf"N = (?P<n>{_N}) bosons \(unit filling\);.*",
}


def source_fingerprint(row):
    return fingerprint({field: row[field] for field in SOURCE_FIELDS if field in row})


def _geometry(row):
    """Lattice, lengths or period vectors, and boundary conditions stated by a page."""
    for pattern, lattice, build in GEOMETRIES:
        m = re.fullmatch(pattern, row["geometry"])
        if not m:
            continue
        numbers = [g and int(g) for i, g in enumerate(m.groups(), 1) if i != m.re.groupindex.get("boundary")]
        L = build(*numbers)
        pbc = True
        if "boundary" in m.groupdict():
            stated = [v for k, v in BOUNDARIES.items() if re.fullmatch(k, m["boundary"])]
            if len(stated) != 1 or stated[0][1] != row["boundary_conditions"]:
                raise ValueError(f"{row['id']}: inconsistent boundary conditions")
            pbc = stated[0][0]
        elif not row["boundary_conditions"].startswith("Periodic along "):
            raise ValueError(f"{row['id']}: inconsistent boundary conditions")
        if L is None:
            break
        return {"lattice": lattice, "L": L, "pbc": pbc}
    raise ValueError(f"{row['id']}: unsupported geometry text")


def problem_of(row):
    """Read the complete problem from the text of a benchmark page.

    Every pattern covers the whole text, so an unknown term, twist or cluster is an error.
    """
    key = row["id"]
    if row["family"] not in HAMILTONIANS:
        raise ValueError(f"{key}: unsupported model")
    model, pattern = HAMILTONIANS[row["family"]]
    text = re.fullmatch(pattern, row["hamiltonian"])
    if not text:
        raise ValueError(f"{key}: unsupported Hamiltonian text")
    sector = re.fullmatch(SECTORS[model], row["sector"])
    if not sector:
        raise ValueError(f"{key}: unsupported sector text")
    couplings = {k: v for k, v in text.groupdict().items() if k != "twist"}
    counts = {k: v if k == "sz" else int(v) for k, v in sector.groupdict().items()}
    geometry = _geometry(row)
    if text.groupdict().get("twist") and geometry["pbc"] != (True, "anti"):
        raise ValueError(f"{key}: inconsistent boundary conditions")
    problem = model(**geometry, **couplings, **counts)
    if problem.sites != row["sites"] or problem.lattice != row["part"].lower():
        raise ValueError(f"{key}: inconsistent lattice or number of sites")
    if (row["family"] in ("J₁–J₂ Heisenberg", "t–t′ Hubbard")) != (problem._shells == 2):
        raise ValueError(f"{key}: inconsistent next-nearest-neighbor coupling")
    if row.get("per", "site") != "site" or row["unit"] != problem.unit:
        raise ValueError(f"{key}: inconsistent energy unit")
    return problem


def definitions(root, registry):
    """Bind a short ID to both the reviewed page and the exact operator."""
    path = root / "ketworks/hamiltonians.json"
    if not path.exists():  # Smaller catalogues can omit this extension.
        return {}
    entries = json.loads(path.read_text(), object_pairs_hook=_unique)
    if type(entries) is not list or not entries:
        raise ValueError("Expected a nonempty list of Hamiltonian definitions")
    by_key, ids, operators = {}, set(), set()
    reserved = {key.upper() for key in registry}
    for entry in entries:
        if type(entry) is not dict or set(entry) != {"short_id", "benchmark_id", "problem", "source_sha256", "operator_sha256"}:
            raise ValueError("Invalid Hamiltonian definition fields")
        code, key = entry["short_id"], entry["benchmark_id"]
        if type(code) is not str or not re.fullmatch(r"KW-[0-9]{4,}", code) or code in ids or code in reserved:
            raise ValueError(f"Invalid or duplicate short ID {code}")
        if type(key) is not str or key not in registry or key in by_key:
            raise ValueError(f"Unknown or duplicate benchmark {key}")
        row = registry[key]
        if source_fingerprint(row) != entry["source_sha256"]:
            raise ValueError(f"{code}: benchmark entry changed, review the Hamiltonian mapping")
        problem = from_description(entry["problem"])
        if problem != problem_of(row):
            raise ValueError(f"{code}: the problem differs from the text of the page")
        doc = document(entry, problem)
        if entry["operator_sha256"] in operators:
            raise ValueError(f"{code}: duplicate Hamiltonian")
        ids.add(code)
        operators.add(entry["operator_sha256"])
        by_key[key] = doc
    return by_key


def write_definitions(destination, documents):
    if not documents:
        return
    folder = destination / "hamiltonians"
    folder.mkdir()
    for doc in documents.values():
        path = folder / (doc["short_id"] + ".json")
        path.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")) + "\n")
