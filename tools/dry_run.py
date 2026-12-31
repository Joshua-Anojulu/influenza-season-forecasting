"""Run the notebooks without the CDC files, on invented ones.

Copies the notebooks and src/ into a throw-away folder, writes invented CDC files into its
data/raw (see invented_cdc.py) and runs the notebooks there, in order, as plain Python.
The committed results/ and figures/ are never touched.

    python tools/dry_run.py               # all eight notebooks, a few minutes
    python tools/dry_run.py 02 04         # only some of them
    python tools/dry_run.py --keep out    # keep the folder, to look at the figures

The numbers that come out are not results. They show that the code runs.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import invented_cdc  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]

# Notebook 08 grows 114 forests of 500 trees and scores thousands of random redraws, which takes
# minutes. A dry run needs neither.
SHORTCUTS = {"BOOTSTRAP_N = 20000": "BOOTSTRAP_N = 100", "n_estimators=500": "n_estimators=25",
             "(2000, n)": "(100, n)", "size=2000": "size=100"}


def make_copy(target: Path, seed: int = 0, source: Path = ROOT) -> Path:
    """A copy of the project with invented data and empty results/ and figures/."""
    shutil.copytree(source / "notebooks", target / "notebooks")
    if (source / "src").exists():
        shutil.copytree(source / "src", target / "src", ignore=shutil.ignore_patterns("__pycache__"))
    for folder in ("results", "figures"):
        (target / folder).mkdir()
    invented_cdc.write_all(target / "data" / "raw", seed)
    (target / "INVENTED_DATA.txt").write_text(
        "The files in data/raw are invented, so nothing in results/ or figures/ here is a result.\n", encoding="utf-8")
    return target


def code_of(notebook: Path) -> str:
    """The code cells of a notebook, one after the other."""
    cells = json.loads(notebook.read_text(encoding="utf-8"))["cells"]
    return "\n\n".join("".join(c["source"]) for c in cells if c["cell_type"] == "code")


def run(copy: Path, numbers: list[str] | None = None, shortcuts: bool = True, echo=lambda line: None) -> set[str]:
    """Run the notebooks of a copy in order and return the names of the files they wrote.

    Raises RuntimeError with the traceback if a notebook fails.
    """
    notebooks = sorted((copy / "notebooks").glob("*.ipynb"))
    lent = set()
    if numbers:
        notebooks = [n for n in notebooks if n.name[:2] in numbers]
        # 05, 06 and 07 read the summaries of 04 and 05. Lend them the committed ones of a
        # notebook that is left out.
        for path in (ROOT / "results").glob("0[45]_*summary.json"):
            if path.name[:2] not in numbers:
                shutil.copy(path, copy / "results")
                lent.add(path.name)
    for notebook in notebooks:
        code = code_of(notebook)
        if shortcuts:
            for slow, fast in SHORTCUTS.items():
                code = code.replace(slow, fast)
        script = copy / f"{notebook.stem}.py"
        script.write_text(code, encoding="utf-8")
        started = time.time()
        done = subprocess.run([sys.executable, script.name], cwd=copy, capture_output=True, encoding="utf-8",
                              env={**os.environ, "MPLBACKEND": "Agg", "PYTHONIOENCODING": "utf-8"})
        (copy / f"{notebook.stem}.log").write_text(done.stdout + done.stderr, encoding="utf-8")
        if done.returncode:
            raise RuntimeError(f"{notebook.name} failed:\n{done.stderr[-3000:]}")
        echo(f"{notebook.name:38} ran in {time.time() - started:5.1f} s")
    return {path.name for folder in ("results", "figures") for path in (copy / folder).iterdir()} - lent


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the notebooks on invented CDC files, in a throw-away copy.")
    parser.add_argument("numbers", nargs="*", metavar="NN", help="notebook numbers, for example 02 04 (default: all)")
    parser.add_argument("--keep", type=Path, metavar="FOLDER", help="keep the copy here instead of deleting it")
    options = parser.parse_args()
    known = [notebook.name[:2] for notebook in sorted((ROOT / "notebooks").glob("*.ipynb"))]
    if unknown := set(options.numbers) - set(known):
        parser.error(f"no notebook {', '.join(sorted(unknown))}, there are {', '.join(known)}")
    if options.keep and options.keep.exists():
        parser.error(f"{options.keep} exists already")

    with tempfile.TemporaryDirectory() as scratch:
        copy = make_copy(Path(scratch) / "copy")
        try:
            written = run(copy, options.numbers, echo=lambda line: print(line, flush=True))
        except RuntimeError as problem:
            print(problem, file=sys.stderr)
            return 1
        print(f"{len(written)} files written. Invented data: these are not results.")
        if options.keep:
            shutil.copytree(copy, options.keep)
            print(f"kept in {options.keep}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
