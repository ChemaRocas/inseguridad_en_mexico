"""
Every location the project uses, resolved once, plus the one way to read a secret.

Import this module instead of building paths by hand:

    from inseguridad_en_mexico import paths

    source = paths.DATA_DIR / "rubric.xlsx"
    envipe = paths.envipe_year_dir(2026) # one ENVIPE edition's folder in Google Drive

Why one module: if each script finds the project root on its own (counting ".." levels,
or a hardcoded "/Users/..." path), the folder layout can never change and the code breaks
on anyone else's computer. Here the root is found once, from this file's own location.

Need a new location? Add it below, under DATA_DIR (committed inputs) or OUTPUT_DIR (things
a run produces), and be deliberate about which: OUTPUT_DIR is git-ignored, DATA_DIR is not.
Machine-specific locations (a synced Drive folder, say) belong in .env, not here.

Google Drive
------------
The survey data (ENVIPE and others) lives in Google Drive, not in the repo: it's large, and
it must be reachable from every computer where the repo is installed. The Drive path is
split in two (decided 2026-11-30):
  - GOOGLE_DRIVE_ROOT, in .env: this computer's Drive folder, up to "My Drive". It differs
    per computer (user name, the account's email) and holds a personal email, so it never
    goes into this public repo.
  - DRIVE_PROJECT_FOLDER, below: the rest of the path, the same on every computer.
Missing folders are never created: a wrong GOOGLE_DRIVE_ROOT, or Drive not running, would
otherwise put the data somewhere it doesn't sync. drive_dir() stops with a message instead.
"""

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

# inseguridad_en_mexico/paths.py -> the project root is one level up from this folder.
ROOT = Path(__file__).resolve().parent.parent

# Inputs the code is built from: templates, reference tables, rubrics. Committed.
DATA_DIR = ROOT / "data"

# Everything a run produces or downloads. Git-ignored: it can contain personal data.
OUTPUT_DIR = ROOT / "output"

# .env holds this computer's settings (git-ignored); .env.example lists their names.
ENV_FILE = ROOT / ".env"
load_dotenv(ENV_FILE)

# --- Google Drive (see "Google Drive" in the docstring above) ---------------------------
# The name of the .env setting with this computer's Drive folder, up to "My Drive".
DRIVE_ROOT_SETTING = "GOOGLE_DRIVE_ROOT"
# The project's folder inside "My Drive": the same on every computer.
DRIVE_PROJECT_FOLDER = Path("04. Estudio", "05. Deep Dives", "01. Inseguridad en México")
# The ENVIPE folder, inside the project's folder.
ENVIPE_FOLDER = "10. ENVIPE"


def output_dir(*parts):
    """A folder under OUTPUT_DIR, created if missing. Use for anything a run writes."""
    path = OUTPUT_DIR.joinpath(*parts)
    path.mkdir(parents=True, exist_ok=True)
    return path


def require_env(name):
    """The value of a key from .env (or the environment); exits with a clear message if unset.

    A missing key stops the run here, with instructions, instead of failing later with a
    confusing error from whatever service the key was for.
    """
    value = os.environ.get(name, "").strip()
    if not value:
        sys.exit(
            f"Missing {name}. Add it to {ENV_FILE} (copy .env.example to .env if it doesn't "
            "exist yet) and run again."
        )
    return value


def drive_root():
    """This computer's Google Drive folder, from .env; exits with a clear message if it isn't there."""
    root = Path(require_env(DRIVE_ROOT_SETTING)).expanduser()
    if root.is_dir():
        return root
    sys.exit(
        f"{DRIVE_ROOT_SETTING} in {ENV_FILE} points to {root}, which doesn't exist on this "
        "computer. Check that Google Drive for desktop is running, then fix the path "
        "(.env.example explains how to find it)."
    )


def drive_dir(*parts):
    """A folder inside the project's Drive folder; exits with a clear message if it doesn't exist."""
    folder = drive_root().joinpath(DRIVE_PROJECT_FOLDER, *parts)
    if folder.is_dir():
        return folder
    sys.exit(
        f"{folder} doesn't exist. Drive may still be syncing, or the folder was renamed or "
        "moved: check it in Finder. If it was renamed, update DRIVE_PROJECT_FOLDER or "
        f"ENVIPE_FOLDER in {Path(__file__).name}. Nothing was created."
    )


def envipe_dir():
    """The ENVIPE folder in Google Drive, which holds one folder per edition."""
    return drive_dir(ENVIPE_FOLDER)


def envipe_year_dir(year):
    """One ENVIPE edition's folder ("10. ENVIPE/2026"); exits with a clear message if it doesn't exist.

    One folder per edition (decided 2026-11-30): each holds that year's Descriptor de
    archivos PDF, its data folder and its dictionary CSVs, so editions never mix. The
    year is the edition's (ENVIPE 2026), not the year its crimes happened (2025).
    """
    return drive_dir(ENVIPE_FOLDER, str(year))
