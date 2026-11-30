"""
ENVIPE data dictionary: turns INEGI's "Descriptor de archivos" PDF (fd_envipeYYYY.pdf) into
two CSV files that can be searched and joined with the survey data.

What it does
------------
INEGI publishes the ENVIPE data dictionary only as a PDF (checked 2026-11-30: no CSV
version for 2026). Plain text extraction scrambles it: a code and its label end up in
different places, and a variable can be split across pages. So the PDF is read word by
word, with each word's position, and every word is placed in its column by the table's
own vertical rules. The rules move between odd and even pages (by ~14pt), so they are
read on every page, never fixed.

The result is checked before anything is written; a failed check stops the write,
because a wrong dictionary would silently mislabel the whole analysis:
  - the number of variables per table equals the count the PDF itself states (chapter 2);
  - each table's variables are numbered 1..N, with no gaps or repeats;
  - each table's variables are exactly the columns of that table's data CSV;
  - every code has a label, and no code repeats within a variable.

Pipeline
--------
  1. Read every page's words (with position, size and boldness) and vertical rules.
  2. Read the variable count per table that the PDF states (chapter 2).
  3. Parse the dictionary pages (from "Tabla <first>" up to the catalog of urban areas).
  4. Check the result against the PDF's counts and the data CSVs' columns.
  5. Write the two CSVs next to the PDF, unless --dry-run.

How a table line is read
------------------------
Columns: 1 Cons., 2 Pregunta, 3 Mnemónico, 4 Tipo, 5 Códigos válidos, 6 Concepto, 7 Long.
  - Which rules cross a line decides its columns. Questions and descriptions sit in a
    cell merged across columns 2-7, where the PDF draws only the outer rules; reading
    them with the page's full set of rules split them into columns 3-7 (first run,
    2026-11-30: 783 problems, almost all from this).
  - A name in column 3 with a type in column 4 starts a variable. (A name alone in
    column 3 is the wrapped end of the one above: "FAC_HOG_" + "AM".)
  - The number in column 1 is read apart: it can sit on the row, ~3pt above it, a line
    below it, or on the question's line. A number off the row goes to the open variable
    if that has none yet, else to the next one.
  - Merged text above a variable, in blocks separated by more than LINE_GAP: a block
    starting with a question number ("4.4 ¿...") is the question; any other block is a
    description ("Clave del municipio") or, inside a grid, a sub-question ("Porque vivió
    personalmente..." in 5.8). Grid items, each with its text in column 2 ("su casa"),
    share the question and sub-question printed above the first item. A variable with
    neither ends the grid.
  - Text in column 2 that is not merged continues the grid item above it ("(COLONIA," +
    "LOCALIDAD)").
  - Column 5 holds a range ("01,…,30", whose column 6 is the concept) or a code (whose
    column 6 is its label). A range can come after a code ("0000000 No considera gasto",
    then "0000001,…,9999998 Pesos"). A line with text only in column 6 continues the
    label (or the concept) above it. A range ending in "," continues on the next line.
  - Bold 11pt lines are table titles ("Tabla TSDem") or section titles.

Known quirks, don't fix
-----------------------
  - AREAM skips codes (no 11, 20, 22...): that is how INEGI defines it.
  - "b" (blanco) is a real code: the answer is empty.
  - Some variables point to an outside catalog (concepto "Catálogo de municipio"): they
    have a range and no codes here.
  - The PDF writes ranges with "…" or "...": both are written as "…".
  - TSDem.GRA has no question or description: in the PDF it follows NIV (question 3.7,
    the level) with nothing above it; it is that question's grade.
Not covered yet: the catalog of urban areas at the end of the PDF (areas,
municipalities and localities). Parsing stops at its title.

Output
------
In the same Drive folder as the PDF, with the year taken from the PDF's file name and
checked against the PDF's own text:
  diccionario_envipe_YYYY_variables.csv   one row per variable
  diccionario_envipe_YYYY_codigos.csv     one row per code with its label
Written as UTF-8 with BOM, so Excel shows the accents. Existing files are not replaced
unless --overwrite is given.

Column names follow the PDF's own headings (decided 2026-11-30), so anyone who knows
the PDF recognizes them: lowercase, no accents or symbols, spaces as "_" ("Códigos
válidos" -> codigos_validos, "Long." -> long). The PDF's 7 columns come first, in its
order; the ones added here come after:
  variables: cons, pregunta, mnemonico, tipo, codigos_validos (the range), concepto (what
             the range means), long, then tabla, seccion, inciso, n_codigos, pagina.
  codes:     tabla, mnemonico, codigos_validos (the code), concepto (its label): in the
             PDF a code sits under "Códigos válidos" and its label under "Concepto".
`pregunta` is everything that says what a variable asks, in reading order: question
number, question, sub-question or description, grid item ("4.4 ... seguro(a) o
inseguro(a) en… su casa"). `inciso` is kept apart too, to tell a grid's items apart.
`n_codigos` is how many rows the variable has in the codes file (0: nothing to look up).

Run
---
    .venv/bin/python -m inseguridad_en_mexico.envipe_diccionario --anio 2026 --dry-run
    .venv/bin/python -m inseguridad_en_mexico.envipe_diccionario --anio 2026
    .venv/bin/python -m inseguridad_en_mexico.envipe_diccionario --pdf <file> --datos <folder> --overwrite
--anio uses the only fd_envipe*.pdf in that edition's Drive folder
(paths.envipe_year_dir(), "10. ENVIPE/2026") and the only folder next to it whose name has
the year and holds CSV files. --pdf and --datos point at files elsewhere instead.
"""

import argparse
import csv
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

from inseguridad_en_mexico import paths


# --------------------------------------------------------------------------- #
# Configuration
# --------------------------------------------------------------------------- #

# --- Which words are read ----------------------------------------------------
BODY_SIZES = (7.5, 8.5)   # table text is 8pt; the vertical margin text is 2-7.5pt, the footer 9pt, page numbers 10pt
TITLE_MIN_SIZE = 10.5     # table and section titles are bold 11pt (the intro paragraph is 11pt too, but not bold)
PAGE_BREAK_MARKERS = {"Continúa", "Concluye"}   # printed in column 7 when a table goes on to the next page

# --- Lines and columns -------------------------------------------------------
SAME_LINE = 2.0           # words whose tops differ by less than this are on the same line
LINE_GAP = 12.0           # wrapped text sits ~10pt below the line it continues; a new question ~14pt or more
RULE_MIN_HEIGHT = 5.0     # shorter vertical strokes are not column rules
RULE_MERGE = 2.0          # rules this close are one border (two tables on a page can be ~1pt apart)
COLUMNS = 7
COL_NUM, COL_QUESTION, COL_VARIABLE, COL_TYPE, COL_CODE, COL_LABEL, COL_LENGTH = range(1, COLUMNS + 1)
OUTSIDE = 0               # the "column" of a word outside the table's rules

# --- Text patterns -----------------------------------------------------------
TABLE_TITLE = re.compile(r"^Tabla (T\w+)$")
CATALOG_TITLE_START = "Catálogo"
QUESTION_NUMBER = re.compile(r"^\d+(\.\d+)+[a-zA-Z]?$")   # "4.1", "4.4", "7.10a"
STATED_TABLE = re.compile(r"^(T[A-Z][A-Za-z_0-9]*)$")      # a table name alone on its line, in chapter 2
STATED_COUNT = re.compile(r"^Número de variables (\d+)$")
YEAR_IN_NAME = re.compile(r"(20\d{2})")
ELLIPSIS = "…"
ASCII_ELLIPSIS = "..."

# --- Files -------------------------------------------------------------------
PDF_PATTERN = "fd_envipe*.pdf"
VARIABLES_FILE = "diccionario_envipe_{year}_variables.csv"
CODES_FILE = "diccionario_envipe_{year}_codigos.csv"
# Named after the PDF's headings (see "Output" in the docstring); the PDF's 7 first.
VARIABLE_FIELDS = [
    "cons", "pregunta", "mnemonico", "tipo", "codigos_validos", "concepto", "long",
    "tabla", "seccion", "inciso", "n_codigos", "pagina",
]
CODE_FIELDS = ["tabla", "mnemonico", "codigos_validos", "concepto"]


@dataclass
class Word:
    text: str
    x0: float
    top: float
    size: float
    bold: bool


@dataclass
class Rule:
    x: float
    top: float
    bottom: float


@dataclass
class Page:
    number: int
    words: list
    rules: list       # every vertical rule segment on the page
    text: str         # plain text, only used for the stated counts and the year check


@dataclass
class Line:
    page: int
    top: float
    title: str = ""                              # a bold 11pt title line
    cells: dict = field(default_factory=dict)    # column number -> text, for a table line
    header: bool = False                         # the bold column headings each table repeats
    merged: bool = False                         # in a cell spanning columns 2-7: a question or description


@dataclass
class Code:
    codigo: str
    etiqueta: str


@dataclass
class Variable:
    tabla: str
    seccion: str
    num: int
    variable: str
    pagina: int
    pregunta_num: str = ""
    pregunta_texto: str = ""
    inciso: str = ""
    descripcion: str = ""
    tipo: str = ""
    rango: str = ""
    concepto: str = ""
    longitud: str = ""
    codes: list = field(default_factory=list)

    def pregunta(self):
        """Everything that says what the variable asks, in reading order, as one text."""
        parts = [self.pregunta_num, self.pregunta_texto, self.descripcion, self.inciso]
        return " ".join(part for part in parts if part)

    def row(self):
        """The variable as a row of the variables CSV."""
        return {
            "cons": self.num, "pregunta": self.pregunta(), "mnemonico": self.variable,
            "tipo": self.tipo, "codigos_validos": self.rango, "concepto": self.concepto,
            "long": self.longitud, "tabla": self.tabla, "seccion": self.seccion,
            "inciso": self.inciso, "n_codigos": len(self.codes), "pagina": self.pagina,
        }


def joined(first, second):
    """Two pieces of wrapped text as one, with a single space between them."""
    return f"{first} {second}".strip()


def is_range(value):
    """True for a range of valid values ("01,…,30") rather than a single code."""
    return ELLIPSIS in value or ASCII_ELLIPSIS in value


def normalized_range(value):
    """The range with the PDF's two ways of writing "…" made one."""
    return value.replace(ASCII_ELLIPSIS, ELLIPSIS)


# --------------------------------------------------------------------------- #
# 1. Read the PDF
# --------------------------------------------------------------------------- #

def read_pdf(pdf_path):
    """Every page's words, vertical rules and plain text."""
    # Imported here so the parser and its tests don't need the PDF library.
    import pdfplumber

    pages = []
    with pdfplumber.open(pdf_path) as pdf:
        for number, page in enumerate(pdf.pages, start=1):
            raw_words = page.extract_words(extra_attrs=["size", "fontname"])
            words = [
                Word(w["text"], w["x0"], w["top"], w["size"], "Bold" in w["fontname"])
                for w in raw_words
            ]
            rules = [
                Rule(edge["x0"], edge["top"], edge["bottom"]) for edge in page.edges
                if edge["orientation"] == "v" and edge["bottom"] - edge["top"] >= RULE_MIN_HEIGHT
            ]
            pages.append(Page(number, words, rules, page.extract_text() or ""))
    return pages


def is_title_word(word):
    """True for a word of a table or section title (bold 11pt)."""
    return word.bold and word.size >= TITLE_MIN_SIZE


def is_body_word(word):
    """True for a word of the table itself (8pt); margin text, footer and page numbers are not."""
    return BODY_SIZES[0] <= word.size <= BODY_SIZES[1]


def word_lines(words):
    """The title and table words grouped into lines, top to bottom, each left to right."""
    kept = sorted((w for w in words if is_title_word(w) or is_body_word(w)), key=lambda w: (w.top, w.x0))
    lines = []
    for word in kept:
        starts_new_line = len(lines) == 0 or word.top - lines[-1][0].top > SAME_LINE
        if starts_new_line:
            lines.append([word])
        else:
            lines[-1].append(word)
    return [sorted(line, key=lambda w: w.x0) for line in lines]


def title_text(line_words):
    """The line's text if it is a title line, else ""."""
    is_title = all(is_title_word(w) for w in line_words)
    return " ".join(w.text for w in line_words) if is_title else ""


def column_borders(rule_xs):
    """The x of each column border: rules closer than RULE_MERGE are one border."""
    groups = []
    for x in sorted(rule_xs):
        starts_new_border = len(groups) == 0 or x - groups[-1][-1] > RULE_MERGE
        if starts_new_border:
            groups.append([x])
        else:
            groups[-1].append(x)
    return [sum(group) / len(group) for group in groups]


def nearest_border(x, borders):
    """The index of the border closest to x."""
    return min(range(len(borders)), key=lambda index: abs(borders[index] - x))


def crossing_borders(rules, y, borders):
    """The indexes of the borders whose rules actually cross height y.

    A question or description sits in a cell merged across columns 2-7: the PDF draws
    only the outer rules there. So which rules cross a line says how its cells are split.
    """
    crossing = {nearest_border(rule.x, borders) for rule in rules if rule.top - SAME_LINE <= y <= rule.bottom + SAME_LINE}
    # A line no rule crosses (between two tables, say) falls back to all the columns.
    return sorted(crossing) if crossing else list(range(len(borders)))


def column_of(x, borders, crossing):
    """The column (1..7) a word starting at x falls in: its cell opens at the nearest crossing rule to its left."""
    to_the_left = [index for index in crossing if borders[index] <= x]
    is_inside_table = len(to_the_left) > 0 and x < borders[-1]
    return to_the_left[-1] + 1 if is_inside_table else OUTSIDE


def page_lines(page):
    """The page's lines, each a title, a header or a table line with its cells by column."""
    borders = column_borders([rule.x for rule in page.rules])
    has_table_borders = len(borders) == COLUMNS + 1
    lines = []
    for line_words in word_lines(page.words):
        top = line_words[0].top
        title = title_text(line_words)
        if title:
            lines.append(Line(page.number, top, title=title))
            continue
        is_header = all(w.bold for w in line_words)
        if is_header:
            lines.append(Line(page.number, top, header=True))
            continue
        # A table line on a page without the 7 columns' rules can't be placed: refuse
        # rather than guess which column each word belongs to.
        if has_table_borders:
            middle = top + line_words[0].size / 2
            crossing = crossing_borders(page.rules, middle, borders)
            has_inner_rules = any(index in crossing for index in range(COL_QUESTION, COLUMNS))
            cells = cells_by_column(line_words, borders, crossing)
            # A line that held only the page-break marker leaves nothing to read.
            if cells:
                lines.append(Line(page.number, top, cells=cells, merged=not has_inner_rules))
        else:
            sys.exit(f"Page {page.number}: expected {COLUMNS + 1} column rules, found "
                     f"{len(borders)}. The PDF's layout changed; nothing was written.")
    return lines


def cells_by_column(line_words, borders, crossing):
    """The line's words joined per column; the page-break marker is dropped."""
    cells = {}
    for word in line_words:
        is_content = word.text not in PAGE_BREAK_MARKERS
        if is_content:
            column = column_of(word.x0, borders, crossing)
            cells[column] = joined(cells.get(column, ""), word.text)
    return cells


def dictionary_pages(pages):
    """(first, end) page indexes of the dictionary: from the first table title up to the catalog."""
    first = end = None
    for index, page in enumerate(pages):
        titles = [title_text(words) for words in word_lines(page.words)]
        has_table_title = any(TABLE_TITLE.match(t) for t in titles)
        has_catalog_title = any(t.startswith(CATALOG_TITLE_START) for t in titles)
        if has_table_title and first is None:
            first = index
        if has_catalog_title and first is not None and end is None:
            end = index
    if first is None:
        sys.exit("No 'Tabla T...' title found in the PDF; is it the Descriptor de archivos? Nothing was written.")
    return first, end if end is not None else len(pages)


# --------------------------------------------------------------------------- #
# 2. The variable counts the PDF states
# --------------------------------------------------------------------------- #

def stated_counts(texts):
    """{table: number of variables} from chapter 2 ("TSDem ... Número de variables 27")."""
    counts = {}
    table = None
    for text in texts:
        for raw_line in text.splitlines():
            line = raw_line.strip()
            table_match = STATED_TABLE.match(line)
            count_match = STATED_COUNT.match(line)
            if table_match:
                table = table_match.group(1)
            elif count_match and table is not None:
                counts[table] = int(count_match.group(1))
    return counts


# --------------------------------------------------------------------------- #
# 3. Parse the dictionary
# --------------------------------------------------------------------------- #

class DictionaryParser:
    """Reads the table lines in order and builds the variables, remembering what is still open."""

    def __init__(self):
        self.variables = []
        self.problems = []
        self.table = ""
        self.section = ""
        self.page = 0
        self.current = None         # the variable whose codes and wrapped text are being read
        self.stem = []              # blocks of question or description text waiting for their variable
        self.question = None        # (number, text) of the last numbered question, which grid items share
        self.pending_number = None  # a number in column 1 printed above its variable's row
        self.last_top = None        # top of the previous line on the same page

    def feed(self, line):
        """Read one line."""
        gap = self._gap(line)
        has_cells = len(line.cells) > 0
        inside_a_table = self.table != ""
        if line.title:
            self._title(line.title)
        elif has_cells and inside_a_table:
            self._table_line(line, gap)

    def _gap(self, line):
        """Distance from the previous line; infinite at the top of a page."""
        same_page = line.page == self.page and self.last_top is not None
        gap = line.top - self.last_top if same_page else float("inf")
        self.page = line.page
        self.last_top = line.top
        return gap

    def _title(self, text):
        """A table title starts a table; any other title is a section."""
        match = TABLE_TITLE.match(text)
        if match:
            self.table = match.group(1)
            self.section = ""
        else:
            self.section = text
        # Nothing carries over a title: a wrapped label or a grid question never spans one.
        self.current = None
        self.stem = []
        self.question = None
        self.pending_number = None

    def _table_line(self, line, gap):
        """Route a line: a new variable, a question or description, or a continuation."""
        # The number in column 1 isn't always on its variable's line (it can sit a few
        # points above, a line below, or on the question's line), so it is read apart.
        number = line.cells.get(COL_NUM, "")
        has_number = number.isdigit()
        cells = {c: t for c, t in line.cells.items() if c != COL_NUM} if has_number else line.cells
        # A wrapped name ("AM" under "FAC_HOG_") has no type: only a row with both starts a variable.
        starts_variable = cells.get(COL_VARIABLE, "") != "" and cells.get(COL_TYPE, "") != ""
        only_question_column = set(cells) == {COL_QUESTION}
        if starts_variable:
            self._start_variable(cells, int(number) if has_number else None)
            return
        if has_number:
            self._loose_number(int(number))
        if line.merged and only_question_column:
            self._stem_line(cells[COL_QUESTION], gap)
        elif cells:
            self._continuation(cells)

    def _loose_number(self, number):
        """A number off its variable's line: it belongs to the open variable if that has none, else to the next."""
        current_lacks_number = self.current is not None and self.current.num is None
        if current_lacks_number:
            self.current.num = number
        else:
            self.pending_number = number

    def _stem_line(self, text, gap):
        """A line of a merged cell: a new block of question or description text, or the wrapped rest of one."""
        starts_with_question_number = QUESTION_NUMBER.match(text.split()[0]) is not None
        continues_block = len(self.stem) > 0 and gap <= LINE_GAP and not starts_with_question_number
        if continues_block:
            self.stem[-1].append(text)
        else:
            self.stem.append([text])

    def _start_variable(self, cells, number):
        """A row with a name and a type: a new variable, taking the question above it."""
        if number is None:
            number, self.pending_number = self.pending_number, None
        variable = Variable(
            tabla=self.table, seccion=self.section, num=number,
            variable=cells[COL_VARIABLE], pagina=self.page,
            inciso=cells.get(COL_QUESTION, ""), tipo=cells.get(COL_TYPE, ""),
            longitud=cells.get(COL_LENGTH, ""),
        )
        self._set_question(variable)
        value, label = cells.get(COL_CODE, ""), cells.get(COL_LABEL, "")
        if is_range(value):
            variable.rango, variable.concepto = normalized_range(value), label
        elif value:
            variable.codes.append(Code(value, label))
        else:
            variable.concepto = label
        unexpected = set(cells) - {COL_NUM, COL_QUESTION, COL_VARIABLE, COL_TYPE, COL_CODE, COL_LABEL, COL_LENGTH}
        if unexpected:
            self.problems.append(f"page {self.page}: text outside the columns on {variable.variable}'s row: "
                                 f"{[cells[c] for c in unexpected]}")
        self.variables.append(variable)
        self.current = variable

    def _set_question(self, variable):
        """The question and description above the variable, or the ones it shares as a grid item.

        Blocks of text above a variable: a numbered one is its question ("5.8 ¿Por qué...?");
        an unnumbered one is a description ("Clave del municipio") or, inside a grid, a
        sub-question ("Porque vivió personalmente..."). Grid items ("su casa") with no text
        above them share the question, and sub-question, of the item before.
        """
        blocks = [" ".join(block) for block in self.stem]
        self.stem = []
        previous = self.current
        is_grid_item = variable.inciso != ""
        grid_continues = is_grid_item and self.question is not None
        first_is_numbered = len(blocks) > 0 and QUESTION_NUMBER.match(blocks[0].split()[0]) is not None

        if first_is_numbered:
            number, _, text = blocks[0].partition(" ")
            self.question = (number, text)
            variable.descripcion = " ".join(blocks[1:])
        elif blocks:
            variable.descripcion = " ".join(blocks)
        elif grid_continues and previous is not None:
            variable.descripcion = previous.descripcion

        shares_question = first_is_numbered or grid_continues
        if shares_question:
            variable.pregunta_num, variable.pregunta_texto = self.question
        else:
            # A variable outside any question ends the grid: later items don't inherit.
            self.question = None

    def _continuation(self, cells):
        """A line that adds to the open variable: more codes, wrapped labels, a split range."""
        if self.current is None:
            self.problems.append(f"page {self.page}: text that belongs to no variable: {list(cells.values())}")
            return
        variable = self.current
        for column, text in sorted(cells.items()):
            if column == COL_QUESTION:
                variable.inciso = joined(variable.inciso, text)
            elif column == COL_VARIABLE:
                # A long name wraps ("FAC_HOG_" + "AM"); names have no spaces.
                variable.variable += text
            elif column == COL_CODE:
                self._code_cell(text, cells.get(COL_LABEL, ""))
            elif column == COL_LABEL and COL_CODE in cells:
                pass   # read together with its code, just above
            elif column == COL_LABEL:
                self._wrapped_label(text)
            else:
                self.problems.append(f"page {self.page}: unexpected text in column {column} "
                                     f"after {variable.variable}: {text!r}")

    def _code_cell(self, text, label):
        """Column 5 below a variable's row: the rest of a split range, or one more code."""
        variable = self.current
        range_is_split = variable.rango.endswith(",")
        if range_is_split:
            variable.rango += normalized_range(text)
            if label:
                variable.concepto = joined(variable.concepto, label)
        elif is_range(text) and variable.rango == "":
            # A range can follow a code ("0000000 No considera gasto", then
            # "0000001,…,9999998 Pesos"): its label is the range's concept.
            variable.rango, variable.concepto = normalized_range(text), label
        elif is_range(text):
            self.problems.append(f"page {self.page}: a second range for {variable.variable}: {text!r}")
        else:
            variable.codes.append(Code(text, label))

    def _wrapped_label(self, text):
        """Text only in column 6: it continues the last code's label, or the concept."""
        variable = self.current
        if variable.codes:
            variable.codes[-1].etiqueta = joined(variable.codes[-1].etiqueta, text)
        else:
            variable.concepto = joined(variable.concepto, text)


def parse_dictionary(lines):
    """(variables, problems) from the dictionary pages' lines."""
    parser = DictionaryParser()
    for line in lines:
        parser.feed(line)
    return parser.variables, parser.problems


# --------------------------------------------------------------------------- #
# 4. Check
# --------------------------------------------------------------------------- #

def by_table(variables):
    """{table: [variables]}, tables in the order they appear."""
    tables = {}
    for variable in variables:
        tables.setdefault(variable.tabla, []).append(variable)
    return tables


def check(variables, stated, data_columns):
    """Every reason the dictionary can't be trusted; empty if it can.

    data_columns is {table: [column names]} read from the data CSVs.
    """
    problems = []
    tables = by_table(variables)
    for table in stated:
        if table not in tables:
            problems.append(f"{table}: the PDF lists it, but no variables were read for it")
    for table, table_variables in tables.items():
        problems += check_table(table, table_variables, stated.get(table), data_columns.get(table))
    return problems


def check_table(table, table_variables, stated_count, columns):
    """The problems of one table: count, numbering, names, codes, data columns."""
    problems = []
    count = len(table_variables)
    count_matches = stated_count == count
    if stated_count is None:
        problems.append(f"{table}: the PDF doesn't state its number of variables")
    elif not count_matches:
        problems.append(f"{table}: read {count} variables, the PDF says {stated_count}")

    numbers = [v.num for v in table_variables]
    numbered_in_order = numbers == list(range(1, count + 1))
    if not numbered_in_order:
        problems.append(f"{table}: variables aren't numbered 1..{count} in order "
                        f"(gaps or repeats near {first_break(numbers)})")

    names = [v.variable for v in table_variables]
    repeated = sorted({n for n in names if names.count(n) > 1})
    if repeated:
        problems.append(f"{table}: repeated variable names {repeated}")

    for variable in table_variables:
        problems += check_codes(table, variable)

    if columns is None:
        problems.append(f"{table}: no data CSV to compare the variables with")
    else:
        missing_in_data = [n for n in names if n not in columns]
        missing_in_dictionary = [c for c in columns if c not in names]
        if missing_in_data:
            problems.append(f"{table}: in the dictionary but not in the data: {missing_in_data}")
        if missing_in_dictionary:
            problems.append(f"{table}: in the data but not in the dictionary: {missing_in_dictionary}")
    return problems


def first_break(numbers):
    """The first number out of sequence, to point at where to look in the PDF."""
    for expected, number in enumerate(numbers, start=1):
        if number != expected:
            return number
    return len(numbers) + 1


def check_codes(table, variable):
    """The problems of one variable's codes: an empty label, or a code listed twice."""
    problems = []
    codes = [c.codigo for c in variable.codes]
    repeated = sorted({c for c in codes if codes.count(c) > 1})
    unlabelled = [c.codigo for c in variable.codes if c.etiqueta == ""]
    if repeated:
        problems.append(f"{table}.{variable.variable}: repeated codes {repeated}")
    if unlabelled:
        problems.append(f"{table}.{variable.variable}: codes without a label {unlabelled}")
    return problems


def year_of(pdf_path, texts):
    """The survey year, from the PDF's file name, confirmed by the PDF's own text."""
    match = YEAR_IN_NAME.search(pdf_path.name)
    if match is None:
        sys.exit(f"No year in the file name {pdf_path.name!r}; rename it like fd_envipe2026.pdf. Nothing was written.")
    year = match.group(1)
    title = f"Seguridad Pública {year}"
    mentions_year = any(title in text for text in texts)
    if mentions_year:
        return year
    sys.exit(f"{pdf_path.name} says {year} in its name, but its text never says {title!r}. "
             "Check it's the right file. Nothing was written.")


def find_pdf(year):
    """The only fd_envipe*.pdf in that edition's Drive folder."""
    folder = paths.envipe_year_dir(year)
    found = sorted(folder.glob(PDF_PATTERN))
    if len(found) == 1:
        return found[0]
    sys.exit(f"Found {len(found)} files like {PDF_PATTERN} in {folder}: "
             f"{[p.name for p in found]}. Say which with --pdf. Nothing was written.")


def check_requested_year(year, requested):
    """Stop if the PDF is from another edition than the one asked for with --anio."""
    asked_for_a_year = requested is not None
    same_year = str(requested) == year
    if asked_for_a_year and not same_year:
        sys.exit(f"Asked for the {requested} edition, but the PDF is from {year}. Nothing was written.")


def find_data_folder(next_to, year):
    """The only folder next to the PDF whose name has the year and holds CSV files, or None."""
    candidates = [
        folder for folder in sorted(next_to.iterdir())
        if folder.is_dir() and year in folder.name and any(folder.glob("*.csv"))
    ]
    return candidates[0] if len(candidates) == 1 else None


def data_columns(folder, tables):
    """{table: [column names]} from each table's CSV header; tables without a CSV are left out."""
    columns = {}
    for table in tables:
        csv_path = folder / f"{table}.csv"
        if csv_path.is_file():
            with open(csv_path, newline="", encoding="utf-8-sig") as f:
                columns[table] = next(csv.reader(f))
    return columns


# --------------------------------------------------------------------------- #
# 5. Write
# --------------------------------------------------------------------------- #

def code_rows(variables):
    """One row per code, for the codes CSV."""
    return [
        {"tabla": v.tabla, "mnemonico": v.variable, "codigos_validos": c.codigo, "concepto": c.etiqueta}
        for v in variables for c in v.codes
    ]


def write_csv(path, fieldnames, rows):
    """Write rows as UTF-8 with BOM (-sig), so Excel shows the accents."""
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #

def parse_args():
    parser = argparse.ArgumentParser(description="Turn the ENVIPE Descriptor de archivos PDF into CSV files.")
    parser.add_argument("--anio", type=int, help="the edition (2026): uses the PDF and data in its Drive folder")
    parser.add_argument("--pdf", type=Path, help="the PDF, when it isn't in the edition's Drive folder")
    parser.add_argument("--datos", type=Path, help="the folder with the data CSVs, to check the variables against")
    parser.add_argument("--dry-run", action="store_true", help="read and check everything, write nothing")
    parser.add_argument("--overwrite", action="store_true", help="replace the CSVs if they already exist")
    return parser.parse_args()


def print_summary(variables, stated, columns):
    """One line per table: variables read vs stated, codes, data columns."""
    for table, table_variables in by_table(variables).items():
        codes = sum(len(v.codes) for v in table_variables)
        in_data = len(columns[table]) if table in columns else "no CSV"
        print(f"  {table:<10} {len(table_variables):>4} variables (PDF says {stated.get(table, '?')}), "
              f"{codes:>5} codes, data CSV columns: {in_data}")


def main():
    """Read the PDF, parse and check the dictionary, then write the two CSVs."""
    args = parse_args()
    if args.pdf:
        pdf_path = args.pdf.expanduser()
    elif args.anio:
        pdf_path = find_pdf(args.anio)
    else:
        sys.exit("Say which edition with --anio (e.g. --anio 2026), or which PDF with --pdf. Nothing was written.")
    print(f"Reading {pdf_path.name} ...")

    # 1. Read every page; the year is checked before anything else is done with it.
    pages = read_pdf(pdf_path)
    year = year_of(pdf_path, [p.text for p in pages])
    check_requested_year(year, args.anio)
    first, end = dictionary_pages(pages)
    print(f"  {len(pages)} pages; the dictionary is on pages {pages[first].number}-{pages[end - 1].number}")

    # 2. What the PDF says each table should have.
    stated = stated_counts([p.text for p in pages[:first]])

    # 3. Parse.
    lines = [line for page in pages[first:end] for line in page_lines(page)]
    variables, problems = parse_dictionary(lines)

    # 4. Check, against the PDF and the data.
    data_folder = args.datos.expanduser() if args.datos else find_data_folder(pdf_path.parent, year)
    if data_folder is None:
        columns = {}
        problems.append(f"no single data folder with '{year}' in its name next to the PDF; "
                        "say which with --datos")
    else:
        print(f"  checking against the data in {data_folder.name}/")
        columns = data_columns(data_folder, by_table(variables))
    problems += check(variables, stated, columns)

    print_summary(variables, stated, columns)
    if problems:
        print(f"\n{len(problems)} problems, so nothing was written:")
        for problem in problems:
            print(f"  - {problem}")
        sys.exit(1)
    print("  all checks passed")

    # 5. Write next to the PDF, never over existing files unless asked.
    outputs = [
        (pdf_path.parent / VARIABLES_FILE.format(year=year), VARIABLE_FIELDS, [v.row() for v in variables]),
        (pdf_path.parent / CODES_FILE.format(year=year), CODE_FIELDS, code_rows(variables)),
    ]
    existing = [path.name for path, _, _ in outputs if path.exists()]
    if args.dry_run:
        for path, _, rows in outputs:
            already_there = " - already there: needs --overwrite" if path.name in existing else ""
            print(f"  dry run: would write {path.name} ({len(rows)} rows){already_there}")
        return
    if existing and not args.overwrite:
        sys.exit(f"Already there: {existing}. Use --overwrite to replace them. Nothing was written.")
    for path, fieldnames, rows in outputs:
        write_csv(path, fieldnames, rows)
        print(f"  wrote {path.name} ({len(rows)} rows)")


if __name__ == "__main__":
    main()
