# Local files still needed

The following commands are examples for the existing Mac checkout. Run from the new repository root. They copy only if sources exist, do not delete originals, and stage them in the ignored `local_imports/` directory for review. Do not commit this directory wholesale.

```sh
mkdir -p local_imports
for d in "$HOME/CPCellUCSD/expanded-solve" "$HOME/CPCellUCSD/topcell-bfs-study" "$HOME/Documents/ChatGPT/GNN Project/topcell-bfs-study"; do
  if [ -d "$d" ]; then
    name="$(basename "$d")"
    dest="local_imports/$name"
    if [ ! -e "$dest" ]; then cp -R "$d" "$dest"; fi
  fi
done
if [ -f "$HOME/CPCellUCSD/topcell/BFS.md" ]; then
  cp -n "$HOME/CPCellUCSD/topcell/BFS.md" local_imports/
fi
```

Locate any updated BFS source/test files in the actual working checkout. Review configs, GDS/layout artifacts and model outputs individually; large artifacts and upstream libraries should not be committed without checking size and redistribution rights. Compare hashes against original manifests. Exact latest paths and contents cannot be verified here.
