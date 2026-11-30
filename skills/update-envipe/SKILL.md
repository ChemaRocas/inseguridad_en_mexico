---
name: update-envipe
description: >
  Step-by-step guide to bringing a new edition of INEGI's ENVIPE microdata (Encuesta
  Nacional de Victimización y Percepción sobre Seguridad Pública) into this project:
  download the CSV microdata and the Descriptor de archivos (FD) PDF, store them in the
  edition's Drive folder, read how the tables fit together, generate the data dictionary
  CSVs, and compare against the previous edition. Use it when the user asks to update,
  download or add a new ENVIPE year, asks "what's next" or "what am I missing" during
  that update, or wants an edition's dictionary regenerated. Do not use it to analyse the
  data, for INEGI's published tabulados (the user handles those separately), or for other
  INEGI surveys (ENSU, ENVE...).
---

# Update the ENVIPE microdata

Once a year INEGI publishes a new ENVIPE edition. This skill takes that edition from
INEGI's site to a checked data dictionary next to the data, ready for analysis.

**Who does what** (decided 2026-11-30):

- **The user** downloads, unzips and stores the files by hand.
- **The session** guides: it says what comes next or what is missing whenever the user
  asks, checks the folder, reads the PDF's chapter 1, runs the converter, and compares
  with the previous edition.
- Anything that writes, moves or deletes (Drive, the repo) waits for the user's explicit
  go, one step at a time.

**Edition year vs. reference year:** the ENVIPE 2026 asks about crimes in 2025. Folders
and file names use the edition year; say "reference year" when you mean the crimes'.
Each edition holds one reference year only (checked for 2026: no earlier years in the
data), so comparing years means one edition per year.

## Where things live

Each edition has its own folder in Google Drive, reached in code with
`paths.envipe_year_dir(<year>)` (the machine-specific part of the path comes from
`GOOGLE_DRIVE_ROOT` in `.env`; never write the path by hand). The 2026 edition, as the
reference layout:

```
10. ENVIPE/
  2026/
    fd_envipe2026.pdf                       Descriptor de archivos (FD), from INEGI
    bd_envipe_2026_csv/                     the unzipped data: one CSV per table (6)
      TVivienda.csv  THogar.csv  TSDem.csv  TPer_Vic1.csv  TPer_Vic2.csv  TMod_Vic.csv
    diccionario_envipe_2026_variables.csv   made by the converter: one row per variable
    diccionario_envipe_2026_codigos.csv     made by the converter: one row per code
```

Keep INEGI's own file and folder names: the converter finds the PDF by `fd_envipe*.pdf`
and the data folder as the only folder next to it with the year in its name and CSV files
inside.

## When the user asks "what's next?" or "what am I missing?"

Look at the edition's folder (read only) and answer from this checklist, in order. The
first item not done is what comes next.

1. The edition's folder exists: `10. ENVIPE/<year>/`.
2. The PDF is in it: exactly one `fd_envipe<year>.pdf`.
3. The data is unzipped in it: a folder with the year in its name holding the 6 table
   CSVs (compare the list with chapter 1 of the PDF: a new edition may add or drop one).
4. The `.zip` is gone from the folder, moved to the Trash, never deleted permanently,
   and only after item 3 checks out (an incomplete unzip is recoverable from the Trash).
5. Chapter 1 has been read and the entity-relationship model is in hand (next section).
6. The two `diccionario_envipe_<year>_*.csv` files exist and the converter's checks passed.
7. The comparison with the previous edition has been reported.

## Before touching the data: the context to read or ask for

1. **Chapter 1 of the Descriptor de archivos, by text extraction only.** It is the part
   that is not the dictionary: objective, tables, unit of analysis, expansion factors and
   how the tables relate. In the 2026 PDF it is pages 3 to 6. Read it with text
   extraction (for example `pdfplumber`'s `extract_text()` on those pages). Never take
   screenshots of the PDF, and never read a PDF made of scanned images. Do not read the
   rest of the PDF (the dictionary, ~50,000 tokens): the converter turns it into CSV.
2. **The entity-relationship model.** In the PDF it is an image (page 6 in 2026), so text
   extraction does not bring it. If the user has not shared it in this session, ask them
   to paste the image into the chat.

From chapter 1, note the following and compare it with the previous edition. If anything
changed (a new table, another key, another expansion factor), report it before going on:
it changes how the tables are joined and weighted. The 2026 edition, for reference:

| Table | What it holds | Questionnaire sections | Primary key |
| --- | --- | --- | --- |
| TVivienda | The selected dwelling, its residents and number of households | I and II | UPM + VIV_SEL |
| THogar | Interview result, respondent, household factor | (none) | UPM + VIV_SEL + HOGAR |
| TSDem | Sociodemographics of every resident | III | UPM + VIV_SEL + HOGAR + N_REN |
| TPer_Vic1 | Perception of public safety and of institutions | IV and V | UPM + VIV_SEL + HOGAR + R_SEL |
| TPer_Vic2 | Household and personal victimisation | VI and VII | UPM + VIV_SEL + HOGAR + R_SEL |
| TMod_Vic | One row per crime from the victimisation module | Module | UPM + VIV_SEL + HOGAR + R_SEL + BPCOD + ND_TIPO |

- **Unit of analysis:** people aged 18 and over; from section IV on, the selected
  respondent answers.
- **Representativeness:** national and state level, plus the urban areas of interest (33
  in the 2026 PDF; INEGI's site counts 34, splitting Mexico City in four). Not municipal:
  the data carries `CVE_MUN`, but samples per municipality are too small to estimate.
- **Expansion factors (8):** `FAC_VIV` (dwellings), `FAC_HOG` (households), `FAC_ELE`
  (people 18+), `FAC_DEL` (crimes), and their `_AM` versions, adjusted to the urban
  areas of interest.
- **Relations:** TVivienda → THogar by `UPM + VIV_SEL`; THogar → TSDem by `+ HOGAR`;
  TSDem → TPer_Vic1, TPer_Vic2 and TMod_Vic by `+ R_SEL`. In TSDem, `R_SEL` is called
  `N_REN`.

## Steps

One step at a time: report when each is done and wait for the user's go before the next.

1. **Confirm there is a new edition.** INEGI's ENVIPE page is
   https://www.inegi.org.mx/programas/envipe/ (the 2026 microdata were at
   https://www.inegi.org.mx/programas/envipe/2026/#microdatos). The page is built with
   JavaScript: a plain fetch returns only its title, so use a browser. Also check
   whether INEGI published the data dictionary as CSV that year (in 2026 it did not, only
   the PDF). If it did, the official CSV replaces the converter: tell the user.
2. **The user downloads** two files from the edition's microdata section: the data in
   **CSV** (a .zip) and the **Descriptor de archivos (FD)** PDF.
3. **The user unzips and stores** them in `10. ENVIPE/<year>/` (see "Where things live"),
   then moves the .zip to the Trash. Before that, the session checks the 6 CSVs are there.
4. **Read the context** (previous section): chapter 1 and the entity-relationship model.
   Report what changed against the previous edition.
5. **Generate the dictionary as a dry run**, which reads and checks everything and writes
   nothing:

   ```bash
   .venv/bin/python -m inseguridad_en_mexico.envipe_diccionario --anio <year> --dry-run
   ```

   If it fails, see "Checks" below.
6. **Generate it for real** when the user says so: the same command without `--dry-run`.
   It writes `diccionario_envipe_<year>_variables.csv` and `diccionario_envipe_<year>_codigos.csv`
   next to the PDF, and never replaces existing files without `--overwrite`.
7. **Compare with the previous edition**, by hand, from the two editions' variables CSVs,
   matching rows on `tabla` + `mnemonico`: variables added, removed, or with a different
   `pregunta`, `codigos_validos` or `n_codigos`, per table. This says whether analysis
   built on the previous edition still works: a question renumbered or reworded breaks a
   time series without any error. Keep it short; the user does not want to dwell on it.
8. **Report:** files created and where, the checks' result, the changes against the
   previous edition, and what is left.

## The dictionary CSVs

Column names follow the PDF's headings (lowercase, no accents, spaces as `_`); the PDF's
7 columns come first, in its order.

- **Variables:** `cons, pregunta, mnemonico, tipo, codigos_validos` (the range),
  `concepto` (what the range means), `long`, then `tabla, seccion, inciso, n_codigos,
  pagina`. `pregunta` joins the question number, question, sub-question or description,
  and grid item. `n_codigos` = rows in the codes file (0: nothing to look up). `pagina` =
  the PDF page where the variable starts.
- **Codes:** `tabla, mnemonico, codigos_validos` (the code), `concepto` (its label).

## Checks, and what to do when they fail

The converter writes nothing if a single check fails: a wrong dictionary would mislabel
the whole analysis without raising any error. Every expected value comes from the PDF or
the data, never typed by hand:

- variables per table = the count the PDF states in its chapter 2;
- each table's variables numbered 1 to N, no gaps or repeats;
- each table's variables = the columns of that table's data CSV, both ways;
- every code has a label, and no code repeats within a variable;
- the year in the PDF's name appears in its text, and matches `--anio`.

**When checks fail**, INEGI most likely changed the PDF's layout:

1. Group the problems by pattern. In 2026 the first run gave 783 problems, nearly all one
   pattern (merged cells).
2. Look at the PDF lines around a problem with the module's `page_lines()`, from
   `scratch/` or a temporary folder, never from the repo.
3. Propose the converter change with a new test reproducing the case, and wait for the go.
4. **Never** relax or skip a check to make it pass.
5. After three failed attempts at the same problem, stop and report what was tried and
   what each attempt showed.

**Even when everything passes**, check a sample against the PDF by hand (`pagina` says
where): the checks guarantee counts and names, not the exact text of every question or
label. In 2026 these were checked: `AREAM`, `AP1_2`, `EST_DIS`, `NIV`, `AP4_3_2`,
`AP5_8_01_1`, `AP4_12`, `BPCOD`, `FAC_HOG_AM`.

## Traps

**Reading the PDF** (learned with the 2026 edition; the converter handles them, see its
module docstring):

- **Plain text extraction scrambles the columns:** it separates codes from labels and
  splits variables across pages. The converter reads every word with its position.
- **Columns shift ~14 points** between odd and even pages: they are read from each page's
  vertical rules, never fixed.
- **Questions sit in merged cells** spanning columns 2 to 7, where the PDF draws only the
  outer rules.
- **A variable's number is not always on its row:** 3 points above, a line below, or on
  the question's line.
- **Long names wrap** onto two lines (`FAC_HOG_` + `AM`).
- **Printed page numbers do not match the PDF's pages:** the footer runs 2 behind (PDF
  page 17 prints "15" in 2026). This skill and the `pagina` column always use the PDF's
  page, as a viewer shows it.

**Working with the files:**

- The data CSVs are UTF-8 with a BOM: read them with `encoding="utf-8-sig"`.
- The same `mnemonico` appears in several tables (`CVE_MUN` is in 5): look codes up by
  `tabla` **and** `mnemonico`.
- The Drive path differs per computer: always through `paths.envipe_year_dir()`.

## Known quirks, don't fix

- `AREAM` skips codes (no 11, 20, 22...): that is how INEGI defines it.
- `b` (blanco) is a real code: an empty answer.
- `TSDem.GRA` has no question: it is the grade for question 3.7, whose level is `NIV`.
- Some variables point to an outside catalog (concepto "Catálogo de municipio"): they
  have a range and no codes.

## Not covered yet

- The catalog of urban areas at the end of the PDF (areas, municipalities, localities;
  pages 85 to 98 in 2026): the converter stops at its title. When it exists, it becomes
  part of step 6.
- INEGI's tabulados: the user handles them on their own.
