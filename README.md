# Inseguridad En Mexico

TODO: what this project does and who it's for, in two or three sentences.

## Setup (once per computer)

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
cp .env.example .env      # then set GOOGLE_DRIVE_ROOT (.env.example explains how)
```

The data lives in Google Drive, not in the repo. On a new computer: install Google Drive
for desktop, sign in to the personal account, wait for the project's folder to sync, and
put this computer's "My Drive" path in `.env`. Everything after "My Drive" is already in
[inseguridad_en_mexico/paths.py](inseguridad_en_mexico/paths.py).

## Running it

TODO: the command(s) to run, and what they produce.

## Where things are

- `inseguridad_en_mexico/`: the code
- `data/`: inputs the code is built from (committed)
- `output/`: everything a run produces (not committed: may contain personal data)
- `docs/`: how to run and maintain each process
- `tests/`: run them with `.venv/bin/python -m pytest`

Notes for AI coding agents are in [AGENTS.md](AGENTS.md).
