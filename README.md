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

```bash
.venv/bin/python -m inseguridad_en_mexico.envipe_diccionario --anio 2026 --dry-run
```

Turns an ENVIPE edition's Descriptor de archivos (PDF, in its Drive folder
`10. ENVIPE/<year>/`) into two CSVs next to it, one row per variable and one per code,
after checking them against the PDF and the data. `--dry-run` checks without writing; drop
it to write. The whole yearly update is in
[skills/update-envipe/SKILL.md](skills/update-envipe/SKILL.md).

TODO: the other command(s) to run, and what they produce.

## Where things are

- `inseguridad_en_mexico/`: the code
- `data/`: inputs the code is built from (committed)
- `output/`: everything a run produces (not committed: may contain personal data)
- `docs/`: how to run and maintain each process
- `tests/`: run them with `.venv/bin/python -m pytest`

Notes for AI coding agents are in [AGENTS.md](AGENTS.md).
