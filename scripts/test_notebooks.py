"""Check that the Colab notebooks execute (also runs in CI).

Usage:  python scripts/test_notebooks.py [notebooks/09-classification.ipynb ...]
Cells tagged `skip-execution` (PyTorch) are skipped.
"""
import sys
import time
from pathlib import Path

import nbformat
from nbclient import NotebookClient

ROOT = Path(__file__).resolve().parents[1]
files = [Path(a) for a in sys.argv[1:]] or sorted((ROOT / "notebooks").glob("*.ipynb"))
errors = 0
for f in files:
    nb = nbformat.read(f, as_version=4)
    nb.cells = [c for c in nb.cells if "skip-execution" not in c.get("metadata", {}).get("tags", [])]
    t0 = time.time()
    try:
        NotebookClient(nb, timeout=900, kernel_name="python3", resources={"metadata": {"path": str(ROOT)}}).execute()
        print(f"ok    {f.name}  ({time.time() - t0:.0f} s)")
    except Exception as e:                       # noqa: BLE001
        errors += 1
        print(f"ERROR {f.name}: {str(e).splitlines()[-1][:200]}")
sys.exit(1 if errors else 0)
