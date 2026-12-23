<p align="center">
  <picture><source media="(prefers-color-scheme: dark)" srcset="assets/name-dark.svg"><img src="assets/name-light.svg" alt="Akshat Bhaskar"></picture>
  <br>
  <a href="https://akshatb.com"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/site-dark.svg"><img src="assets/site-light.svg" alt="akshatb.com"></picture></a>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;<a href="mailto:bhaskarakshat22@gmail.com"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/email-dark.svg"><img src="assets/email-light.svg" alt="bhaskarakshat22@gmail.com"></picture></a>
</p>

I work on compilers, systems software and scientific computing. I also study problems in number theory and graph theory and formalize proofs in Lean 4.

## Research

### [Iannucci’s conjecture on the excess of weird numbers](https://github.com/aksbhaskar/iannucci-weird-numbers)

A weird number’s proper divisors add up to more than the number itself, yet no subset adds up to it exactly. How large can that excess be?

For weird numbers of the form 2<sup>k</sup>pq, where k ≥ 1 and p < q are odd primes, I proved Iannucci’s 2015 conjecture. I also proved a sharper bound when the excess is at least q. Both bounds are verified in Lean 4.

[Preprint on Zenodo](https://doi.org/10.5281/zenodo.25501048) · [Lean proof](https://github.com/aksbhaskar/iannucci-weird-numbers/blob/main/lean/ReadBack.lean#L11) · [118-digit example](https://github.com/aksbhaskar/iannucci-weird-numbers/blob/main/checks/example.txt)

### [Sharp bounds for the degree–eccentricity index of trees](https://github.com/aksbhaskar/tree-extrema)

For trees with a fixed number of vertices and prescribed maximum degree, I proved the sharp minimum and maximum asked for in Casselgren and Masre’s Problem 3.1. I verified both bounds and the constructions that attain them in Lean 4.

[Full paper](https://github.com/aksbhaskar/tree-extrema/blob/main/paper/tree-extrema.pdf) · [Three-page proof](https://github.com/aksbhaskar/tree-extrema/blob/main/paper/finite-bounds.pdf) · [Lean proof](https://github.com/aksbhaskar/tree-extrema/blob/main/FiniteBounds.lean#L3924)

## Selected open source contributions

[<!-- merged-count -->180+ pull requests merged into 61 projects<!-- /merged-count -->](https://github.com/search?type=pullrequests&q=is%3Apr+author%3Aaksbhaskar+is%3Amerged+-user%3Aaksbhaskar+sort%3Aupdated-desc).

| Project | Change |
| :--- | :--- |
| <img src="https://avatars.githubusercontent.com/u/8596759?s=64" width="18" height="18" align="absmiddle" alt=""> &nbsp;[Google&nbsp;DeepMind](https://github.com/google-deepmind/formal-conjectures/pull/10913) | Preserved Unicode theorem names in Formal Conjectures and [flagged invalid UTF-8 in CI](https://github.com/google-deepmind/formal-conjectures/pull/10914). |
| <img src="https://avatars.githubusercontent.com/u/58486408?s=64" width="18" height="18" align="absmiddle" alt=""> &nbsp;[JAX](https://github.com/jax-ml/ml_dtypes/pull/469) | Extended `ml_dtypes` integer constructors to accept NumPy scalars and byte strings. |
| <img src="https://avatars.githubusercontent.com/u/21003710?s=64" width="18" height="18" align="absmiddle" alt=""> &nbsp;[PyTorch](https://github.com/pytorch/pytorch/commit/7403683a34db30c6f8770dbf75ea83cdec137b39) | Kept `collect_env` running when PowerShell can’t read the Windows version. |
| <img src="https://avatars.githubusercontent.com/u/2393912?s=64" width="18" height="18" align="absmiddle" alt=""> &nbsp;[FoundationDB](https://github.com/FoundationDB/fdb-kubernetes-operator/pull/2591) | Kept storage processes balanced across data halls when shrinking a cluster. |
| <img src="https://avatars.githubusercontent.com/u/1342004?s=64" width="18" height="18" align="absmiddle" alt=""> &nbsp;[Google&nbsp;Highway](https://github.com/google/highway/pull/3625) | Fixed CPU detection on Windows machines with multiple processor groups. |
| <img src="https://avatars.githubusercontent.com/u/87819669?s=64" width="18" height="18" align="absmiddle" alt=""> &nbsp;[xDSL](https://github.com/xdslproject/xdsl/pull/6943) | Fixed out-of-bounds memory views when lowering stencils with negative indices to MLIR. |
| <img src="https://avatars.githubusercontent.com/u/4030929?s=64" width="18" height="18" align="absmiddle" alt=""> &nbsp;[libuv](https://github.com/libuv/libuv/pull/5530) | Enabled polling of FreeBSD `kqueue` descriptors. |
| <img src="https://avatars.githubusercontent.com/u/23617963?s=64" width="18" height="18" align="absmiddle" alt=""> &nbsp;[Svelte](https://github.com/sveltejs/svelte/pull/19674) | Restored component context after `await` so `getContext()` works when execution resumes. |
| <img src="https://avatars.githubusercontent.com/u/9141961?s=64" width="18" height="18" align="absmiddle" alt=""> &nbsp;[.NET&nbsp;MSBuild](https://github.com/dotnet/msbuild/pull/15771) | Made command-line errors name the property missing a value. |

I co-maintain [ECX](https://github.com/saksham10arora-dotcom/ecx), a shared memory layer for coding tools. I worked on [Windows support](https://github.com/saksham10arora-dotcom/ecx/pull/182) and the [2.0 release](https://github.com/saksham10arora-dotcom/ecx/pull/166).

[More merged pull requests](https://github.com/search?type=pullrequests&q=is%3Apr+author%3Aaksbhaskar+is%3Amerged+-user%3Aaksbhaskar+sort%3Aupdated-desc)

<!-- curated-profile -->
