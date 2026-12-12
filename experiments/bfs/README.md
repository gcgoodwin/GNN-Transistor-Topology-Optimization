# BFS topology enumeration — historical report

The notebook reports a comparison of binary pivot subset enumeration, alternate swap orders and BFS over topology states. The reported six-family totals were 52, 60 and 68 fixed-pin candidates, respectively, with the same 13 symmetry classes; 30.8% more fixed-pin candidates relative to the 52-candidate baseline. No improvement to the observed area/routing trade-off was reported from the extra BFS candidates. This is an archived research observation, not independently reproduced here.

Two different BFS applications must not be conflated: the included generator uses BFS for common diffusion-boundary discovery; the separate dynamic state-space BFS experiment explores legal topology transformations. The latter source and final manifest were not available in the accessible files. The included original and expanded generator packages do **not** claim to implement that later state-space search.

Import the original `topcell/BFS.md`, BFS implementation, tests and `topcell-bfs-study/dataset.json`/`report.md` from the working Mac checkout, if present, before treating this experiment as fully reproducible. Keep exact filenames and source hashes. The factorial count in the notebook applies to freely permutable series groups, not arbitrary pivot graphs.
