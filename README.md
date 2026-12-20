<p align="center">
  <picture><source media="(prefers-color-scheme: dark)" srcset="assets/name-dark.svg"><img src="assets/name-light.svg" alt="Akshat Bhaskar"></picture>
  <br>
  <a href="https://akshatb.com"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/site-dark.svg"><img src="assets/site-light.svg" alt="akshatb.com"></picture></a>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;<a href="mailto:bhaskarakshat22@gmail.com"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/email-dark.svg"><img src="assets/email-light.svg" alt="bhaskarakshat22@gmail.com"></picture></a>
</p>

I work on compilers, systems software and scientific computing. I’m especially interested in bugs that only show up when a familiar assumption breaks, like a machine with more than one processor group or an array whose first index is negative.

## Selected contributions

| Project | What changed |
| --- | --- |
| **[PyTorch](https://github.com/pytorch/pytorch/commit/7403683a34db30c6f8770dbf75ea83cdec137b39)** | Kept `collect_env` running when a Windows PowerShell query fails, so a missing OS version no longer costs the entire diagnostic report. |
| **[Google Highway](https://github.com/google/highway/pull/3625)** | Fixed CPU topology detection across Windows processor groups. The code now uses each group’s identifier instead of its position in an array. |
| **[libuv](https://github.com/libuv/libuv/pull/5530)** | Enabled polling of FreeBSD `kqueue` descriptors while preserving error handling for other descriptor types. |
| **[Svelte](https://github.com/sveltejs/svelte/pull/19674)** | Restored component context after `await` in instance scripts so calls such as `getContext()` work when execution resumes. |
| **[.NET MSBuild](https://github.com/dotnet/msbuild/pull/15771)** | Made command-line diagnostics identify the property that’s missing a value. |
| **[xDSL](https://github.com/xdslproject/xdsl/pull/6943)** | Fixed out-of-bounds memory views when lowering stencils with negative lower bounds to MLIR. Also corrected [index generation for unrolled stores](https://github.com/xdslproject/xdsl/pull/6952). |

## Maintenance

I co-maintain [Everything Claude Codex](https://github.com/saksham10arora-dotcom/everything-claude-codex), a shared memory layer for coding tools. My work includes [keeping integrations working after Python upgrades](https://github.com/saksham10arora-dotcom/everything-claude-codex/pull/207) and preparing the [2.0 release](https://github.com/saksham10arora-dotcom/everything-claude-codex/pull/166).

## Mathematics

**[Sharp bounds for the degree–eccentricity index of trees](https://github.com/aksbhaskar/tree-extrema)**

Among trees with a fixed number of vertices and a prescribed maximum degree, which shapes minimize or maximize a weighted sum of vertex degrees and eccentricities? I study this question for negative powers of degree and positive powers of eccentricity.

[Read the manuscript](https://github.com/aksbhaskar/tree-extrema/blob/main/paper/tree-extrema.pdf) · [Finite bounds](https://github.com/aksbhaskar/tree-extrema/blob/main/paper/finite-bounds.pdf) · [LaTeX sources](https://github.com/aksbhaskar/tree-extrema/tree/main/paper)

<!-- curated-profile -->
