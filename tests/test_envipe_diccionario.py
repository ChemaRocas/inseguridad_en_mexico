"""
The ENVIPE dictionary converter: reading the PDF's table lines into variables and codes,
and the checks that stop a wrong dictionary from being written.

A mistake here is silent: a label attached to the wrong code, or a question to the wrong
variable, would mislabel the analysis without any error. So each reading rule from the
module docstring has a case. All lines are made up, in the shape the real PDF has (read
2026-11-30); no test opens a PDF.
"""

from pathlib import Path

import pytest

from inseguridad_en_mexico import envipe_diccionario as ed
from inseguridad_en_mexico.envipe_diccionario import (
    COL_CODE, COL_LABEL, COL_LENGTH, COL_NUM, COL_QUESTION, COL_TYPE, COL_VARIABLE, Line, Word,
)


def title(top, text, page=1):
    return Line(page, top, title=text)


def row(top, num, name, kind="Carácter", code="", label="", length="2", question="", page=1):
    """A variable's row; empty cells are left out, as in the PDF. num=None: printed off the row."""
    cells = {COL_NUM: "" if num is None else str(num), COL_VARIABLE: name, COL_TYPE: kind, COL_LENGTH: length,
             COL_CODE: code, COL_LABEL: label, COL_QUESTION: question}
    return Line(page, top, cells={c: t for c, t in cells.items() if t})


def cells(top, page=1, **by_column):
    """A line with text in some columns: num=, question=, variable=, code=, label=."""
    columns = {"num": COL_NUM, "question": COL_QUESTION, "variable": COL_VARIABLE, "code": COL_CODE, "label": COL_LABEL}
    return Line(page, top, cells={columns[k]: v for k, v in by_column.items()})


def stem(top, text, page=1, num=""):
    """A line of a cell merged across columns 2-7: a question or a description."""
    line = Line(page, top, cells={COL_QUESTION: text}, merged=True)
    if num:
        line.cells[COL_NUM] = num
    return line


def parse(lines):
    variables, problems = ed.parse_dictionary([title(10, "Tabla TPrueba")] + lines)
    assert problems == []
    return {v.variable: v for v in variables}


# --------------------------------------------------------------------------- #
# Reading lines
# --------------------------------------------------------------------------- #

def test_a_range_and_its_concept():
    v = parse([row(30, 1, "R_SEL", code="01,…,30", label="Renglón de la persona")])["R_SEL"]
    assert (v.rango, v.concepto, v.codes) == ("01,…,30", "Renglón de la persona", [])


def test_both_ways_of_writing_the_ellipsis_become_one():
    v = parse([row(30, 1, "HOGAR", code="01,...,06")])["HOGAR"]
    assert v.rango == "01,…,06"


def test_each_code_gets_the_label_on_its_own_line():
    """Codes are matched to labels by line, never by order: a code without a label must
    show up as a problem, not take the next code's label."""
    v = parse([
        row(30, 1, "SEXO", kind="Numérico", code="1", label="Hombre"),
        cells(45, code="2", label="Mujer"),
    ])["SEXO"]
    assert [(c.codigo, c.etiqueta) for c in v.codes] == [("1", "Hombre"), ("2", "Mujer")]


def test_a_label_that_wraps_continues_on_the_next_lines():
    v = parse([
        row(30, 1, "BPCOD", code="01", label="Robo total de vehículo"),
        cells(40, label="(automóvil, camioneta o"),
        cells(50, label="camión)"),
        cells(65, code="02", label="Robo de accesorios"),
    ])["BPCOD"]
    assert v.codes[0].etiqueta == "Robo total de vehículo (automóvil, camioneta o camión)"
    assert v.codes[1].etiqueta == "Robo de accesorios"


def test_a_range_split_over_two_lines_is_joined():
    v = parse([
        row(30, 1, "ID_HOG", kind="Alfanumérico", code="0100001.01.01,…,", length="13"),
        cells(40, code="3299999.99.99"),
    ])["ID_HOG"]
    assert (v.rango, v.codes) == ("0100001.01.01,…,3299999.99.99", [])


def test_a_range_can_be_followed_by_special_codes():
    v = parse([
        row(30, 1, "EDAD", kind="Numérico", code="18,…,96", label="Años cumplidos"),
        cells(45, code="97", label="97 o más años"),
        cells(60, code="98", label="Edad no especificada en"),
        cells(70, label="personas de 18 años o más"),
    ])["EDAD"]
    assert (v.rango, v.concepto) == ("18,…,96", "Años cumplidos")
    assert [(c.codigo, c.etiqueta) for c in v.codes] == [
        ("97", "97 o más años"), ("98", "Edad no especificada en personas de 18 años o más")]


def test_text_above_a_variable_without_a_number_is_its_description():
    v = parse([stem(30, "Clave del municipio"), row(44, 1, "CVE_MUN", code="001,…,570")])["CVE_MUN"]
    assert (v.descripcion, v.pregunta_num, v.pregunta_texto) == ("Clave del municipio", "", "")


def test_text_above_a_variable_with_a_number_is_its_question():
    v = parse([
        stem(30, "4.1 ¿Cuánto tiempo tiene habitando en esta vivienda?"),
        row(44, 1, "AP4_1", code="1", label="Menos de seis meses"),
    ])["AP4_1"]
    assert (v.pregunta_num, v.pregunta_texto, v.descripcion) == (
        "4.1", "¿Cuánto tiempo tiene habitando en esta vivienda?", "")


def test_a_question_that_wraps_is_joined():
    v = parse([
        stem(30, "2.1 ¿Cuántas personas viven en esta vivienda?"),
        stem(39, "(Incluya a trabajadores(as) domésticos(as) que vivan aquí)"),
        row(54, 1, "AP2_1", code="01,…,99", label="Personas"),
    ])["AP2_1"]
    assert v.pregunta_texto == "¿Cuántas personas viven en esta vivienda? (Incluya a trabajadores(as) domésticos(as) que vivan aquí)"


def test_a_grid_question_is_shared_by_its_items():
    found = parse([
        stem(30, "4.4 ¿Se siente seguro(a) en…"),
        row(44, 1, "AP4_4_01", code="1", label="Seguro(a)", question="su casa"),
        cells(60, code="2", label="Inseguro(a)"),
        row(76, 2, "AP4_4_02", code="1", label="Seguro(a)", question="su trabajo"),
    ])
    for name, item in [("AP4_4_01", "su casa"), ("AP4_4_02", "su trabajo")]:
        assert (found[name].pregunta_num, found[name].inciso) == ("4.4", item)


def test_a_sub_question_inside_a_grid_is_the_description_its_items_share():
    """Question 5.8 has two parts, each a sub-question over the same list of authorities."""
    found = parse([
        stem(30, "5.8 ¿Por qué identifica a la (AUTORIDAD)?"),
        stem(45, "Porque vivió personalmente situaciones (contacto directo)."),
        row(60, 1, "AP5_8_01_1", code="1", label="Sí", question="Policía de Tránsito"),
        row(76, 2, "AP5_8_02_1", code="1", label="Sí", question="Policía Estatal"),
        stem(92, "Porque lo vio en medios (contacto indirecto)."),
        row(107, 3, "AP5_8_01_2", code="1", label="Sí", question="Policía de Tránsito"),
    ])
    for name, part in [("AP5_8_01_1", "directo"), ("AP5_8_02_1", "directo"), ("AP5_8_01_2", "indirecto")]:
        assert found[name].pregunta_num == "5.8"
        assert f"(contacto {part})" in found[name].descripcion


def test_a_grid_item_that_wraps_continues_below():
    """'LOCALIDAD)' is in column 2 with the column rules drawn: the item's end, not a description."""
    found = parse([
        stem(30, "4.3 ¿Considera que vivir en (ÁMBITO) es…"),
        row(45, 1, "AP4_3_1", code="1", label="seguro?", question="(COLONIA,"),
        cells(55, question="LOCALIDAD)"),
        cells(60, code="2", label="inseguro?"),
    ])
    assert found["AP4_3_1"].inciso == "(COLONIA, LOCALIDAD)"
    assert found["AP4_3_1"].pregunta_num == "4.3"


def test_a_description_belongs_to_the_next_variable_not_the_one_above():
    found = parse([
        row(30, 1, "VIV_SEL", code="01,…,99"),
        stem(46, "Clave geoestadística"),
        row(60, 2, "CVEGEO", code="01001,…,32999"),
    ])
    assert (found["VIV_SEL"].inciso, found["VIV_SEL"].descripcion) == ("", "")
    assert found["CVEGEO"].descripcion == "Clave geoestadística"


def test_a_plain_variable_ends_a_grid():
    found = parse([
        stem(30, "4.4 ¿Se siente seguro(a) en…"),
        row(44, 1, "AP4_4_01", code="1", label="Seguro(a)", question="su casa"),
        stem(60, "Factor vivienda"),
        row(75, 2, "FAC_VIV", code="1,…,9"),
    ])
    assert (found["FAC_VIV"].pregunta_num, found["FAC_VIV"].descripcion) == ("", "Factor vivienda")


def test_a_number_printed_above_its_row_goes_to_the_next_variable():
    """In the PDF, EST_DIS's '18' sits ~3pt above its row, on a line of its own."""
    found = parse([
        row(30, 17, "DOMINIO", code="U", label="Urbano"),
        stem(50, "Estrato de diseño"),
        cells(65, num="18"),
        row(68, None, "EST_DIS", code="001,…,607"),
    ])
    assert (found["DOMINIO"].num, found["EST_DIS"].num) == (17, 18)


def test_a_number_printed_below_its_row_goes_to_the_variable_above():
    """In the PDF, NIV's '18' sits a line below its row, next to its second code."""
    found = parse([
        stem(30, "3.7 ¿Hasta qué año o grado aprobó?"),
        row(45, None, "NIV", code="00", label="Ninguno"),
        cells(59, num="18", code="01", label="Preescolar"),
    ])
    assert found["NIV"].num == 18
    assert [c.codigo for c in found["NIV"].codes] == ["00", "01"]


def test_a_number_printed_on_the_question_line_goes_to_the_next_variable():
    found = parse([
        stem(30, "5.8 ¿Por qué identifica a la (AUTORIDAD)?"),
        stem(45, "Porque vivió personalmente situaciones.", num="193"),
        row(60, None, "AP5_8_01_1", code="1", label="Sí", question="Policía de Tránsito"),
    ])
    assert found["AP5_8_01_1"].num == 193
    assert found["AP5_8_01_1"].pregunta_num == "5.8"


def test_a_long_name_that_wraps_is_joined_without_a_space():
    v = parse([row(30, 1, "FAC_HOG_", code="000001,…,999999"), cells(40, variable="AM")])
    assert list(v) == ["FAC_HOG_AM"]


def test_a_range_can_follow_a_code():
    v = parse([
        row(30, 1, "AP4_12", kind="Numérico", code="0000000", label="No considera gasto"),
        cells(49, code="0000001,...,9999998", label="Pesos"),
        cells(68, code="9999999", label="No sabe / no responde"),
    ])["AP4_12"]
    assert (v.rango, v.concepto) == ("0000001,…,9999998", "Pesos")
    assert [c.codigo for c in v.codes] == ["0000000", "9999999"]


def test_a_variable_goes_on_after_a_page_break():
    found = parse([
        row(700, 1, "AREAM", code="01", label="Ciudad de México", page=1),
        cells(47, code="16", label="Toluca", page=2),
        cells(62, code="b", label="blanco", page=2),
    ])
    assert [c.codigo for c in found["AREAM"].codes] == ["01", "16", "b"]


def test_a_variable_without_a_question_after_a_description_shares_nothing():
    """Only grid items inherit a question; a plain variable keeps its fields empty."""
    found = parse([
        stem(30, "4.1 ¿Cuánto tiempo?"),
        row(44, 1, "AP4_1", code="1", label="Poco"),
        row(70, 2, "OTRA", code="01,…,10"),
    ])
    assert (found["OTRA"].pregunta_num, found["OTRA"].pregunta_texto) == ("", "")


def test_titles_set_the_table_and_the_section():
    variables, problems = ed.parse_dictionary([
        title(10, "Tabla TUno"), title(20, "Llave"), row(40, 1, "ID_VIV", code="1,…,9"),
        title(60, "SECCIÓN IV. PERCEPCIÓN"), row(80, 2, "AP4_1", code="1", label="Sí"),
        title(100, "Tabla TDos"), row(120, 1, "UPM", code="1,…,9"),
    ])
    assert problems == []
    assert [(v.tabla, v.seccion, v.variable) for v in variables] == [
        ("TUno", "Llave", "ID_VIV"), ("TUno", "SECCIÓN IV. PERCEPCIÓN", "AP4_1"), ("TDos", "", "UPM")]


def test_text_outside_any_variable_is_reported_not_dropped():
    _, problems = ed.parse_dictionary([title(10, "Tabla TPrueba"), cells(30, code="1", label="Suelto")])
    assert len(problems) == 1 and "Suelto" in problems[0]


# --------------------------------------------------------------------------- #
# From words to lines
# --------------------------------------------------------------------------- #

BORDERS = [44, 78, 166, 228, 299, 407, 515, 554]


def word(text, x0, top, size=8.0, bold=False):
    return Word(text, x0, top, size, bold)


def full_height_rules(xs):
    return [ed.Rule(x, 0, 780) for x in xs]


def test_words_are_placed_in_columns_by_the_page_rules():
    rule_xs = [43.6, 44.2, 77.8, 166, 227.5, 228, 298.6, 407, 515, 554]   # some rules drawn twice
    page = ed.Page(9, [word("1", 58, 321), word("ID_VIV", 169, 321), word("Alfanumérico", 231, 321.5),
                       word("10", 529, 321)], full_height_rules(rule_xs), "")
    [line] = ed.page_lines(page)
    assert line.cells == {COL_NUM: "1", COL_VARIABLE: "ID_VIV", COL_TYPE: "Alfanumérico", COL_LENGTH: "10"}
    assert not line.merged


def test_a_line_the_inner_rules_dont_cross_is_one_merged_cell():
    """A question spans columns 2-7: the PDF draws only the outer rules beside it, so its
    words must not be split into the columns they happen to sit over."""
    outer = [ed.Rule(x, 0, 780) for x in (44, 78, 554)]
    inner = [ed.Rule(x, 300, 780) for x in (166, 228, 299, 407, 515)]   # start below the question
    page = ed.Page(11, [word("1.1", 81, 107), word("IDENTIFIQUE", 94, 107), word("VIVIENDA", 200, 107),
                        word("11", 55, 323), word("AP1_1", 168, 323), word("Numérico", 231, 323)],
                   outer + inner, "")
    question, variable_row = ed.page_lines(page)
    assert question.merged and question.cells == {COL_QUESTION: "1.1 IDENTIFIQUE VIVIENDA"}
    assert not variable_row.merged and variable_row.cells[COL_VARIABLE] == "AP1_1"


def test_margin_text_footer_and_page_breaks_are_left_out():
    page = ed.Page(9, [
        word("E", 586, 300, size=6.0),                  # vertical margin text
        word("INEGI.", 47, 756, size=9.0),              # footer
        word("Continúa", 521, 729),                     # page-break marker
        word("Tabla", 43, 228, size=11.0, bold=True), word("TVivienda", 73, 228, size=11.0, bold=True),
        word("Cons.", 49, 277, bold=True), word("Pregunta", 104, 277, bold=True),
    ], full_height_rules(BORDERS), "")
    lines = ed.page_lines(page)
    assert [line.title for line in lines] == ["Tabla TVivienda", ""]
    assert lines[1].header and lines[1].cells == {}


def test_a_page_without_the_seven_columns_is_refused():
    page = ed.Page(9, [word("1", 58, 321)], full_height_rules([44, 78, 166]), "")
    with pytest.raises(SystemExit):
        ed.page_lines(page)


# --------------------------------------------------------------------------- #
# Checks
# --------------------------------------------------------------------------- #

def variables_of(*names, table="TPrueba"):
    return [ed.Variable(table, "", num, name, 1) for num, name in enumerate(names, start=1)]


def test_stated_counts_are_read_from_chapter_2():
    text = "TVivienda\nContenido Características\nNúmero de variables 21\nTHogar\nNúmero de variables 19"
    assert ed.stated_counts([text]) == {"TVivienda": 21, "THogar": 19}


def test_a_dictionary_that_agrees_with_the_pdf_and_the_data_passes():
    variables = variables_of("A", "B")
    assert ed.check(variables, {"TPrueba": 2}, {"TPrueba": ["A", "B"]}) == []


def test_a_count_different_from_the_pdfs_is_a_problem():
    problems = ed.check(variables_of("A", "B"), {"TPrueba": 3}, {"TPrueba": ["A", "B"]})
    assert any("PDF says 3" in p for p in problems)


def test_a_gap_in_the_numbering_is_a_problem():
    variables = variables_of("A", "B")
    variables[1].num = 3
    problems = ed.check(variables, {"TPrueba": 2}, {"TPrueba": ["A", "B"]})
    assert any("numbered" in p for p in problems)


def test_variables_missing_on_either_side_of_the_data_are_problems():
    problems = ed.check(variables_of("A", "B"), {"TPrueba": 2}, {"TPrueba": ["A", "C"]})
    assert any("'B'" in p and "not in the data" in p for p in problems)
    assert any("'C'" in p and "not in the dictionary" in p for p in problems)


def test_a_table_without_data_is_a_problem_not_a_pass():
    problems = ed.check(variables_of("A"), {"TPrueba": 1}, {})
    assert any("no data CSV" in p for p in problems)


def test_a_table_the_pdf_lists_but_was_not_read_is_a_problem():
    problems = ed.check(variables_of("A"), {"TPrueba": 1, "TOtra": 5}, {"TPrueba": ["A"]})
    assert any("TOtra" in p for p in problems)


def test_repeated_and_unlabelled_codes_are_problems():
    [variable] = variables_of("A")
    variable.codes = [ed.Code("1", "Sí"), ed.Code("1", "No"), ed.Code("2", "")]
    problems = ed.check([variable], {"TPrueba": 1}, {"TPrueba": ["A"]})
    assert any("repeated codes ['1']" in p for p in problems)
    assert any("without a label ['2']" in p for p in problems)


# --------------------------------------------------------------------------- #
# The rows written
# --------------------------------------------------------------------------- #

def test_pregunta_joins_number_question_sub_question_and_item_in_reading_order():
    found = parse([
        stem(30, "5.8 ¿Por qué identifica a la (AUTORIDAD)?"),
        stem(45, "Porque vivió personalmente situaciones."),
        row(60, 1, "AP5_8_01_1", code="1", label="Sí", question="Policía de Tránsito"),
        stem(80, "Clave del municipio"),
        row(95, 2, "CVE_MUN", code="001,…,570"),
        row(110, 3, "GRA", code="0,…,6"),
    ])
    assert found["AP5_8_01_1"].row()["pregunta"] == (
        "5.8 ¿Por qué identifica a la (AUTORIDAD)? Porque vivió personalmente situaciones. Policía de Tránsito")
    assert found["AP5_8_01_1"].row()["inciso"] == "Policía de Tránsito"
    assert found["CVE_MUN"].row()["pregunta"] == "Clave del municipio"
    assert found["GRA"].row()["pregunta"] == ""


def test_n_codigos_says_how_many_rows_the_codes_file_has_for_the_variable():
    found = parse([
        row(30, 1, "SEXO", code="1", label="Hombre"),
        cells(45, code="2", label="Mujer"),
        row(60, 2, "CVE_MUN", code="001,…,570", label="Clave del municipio"),
    ])
    codes = ed.code_rows(found.values())
    for name, variable in found.items():
        assert variable.row()["n_codigos"] == sum(1 for c in codes if c["mnemonico"] == name)
    assert found["CVE_MUN"].row()["n_codigos"] == 0


def test_rows_carry_exactly_the_columns_written_to_the_csvs():
    """The CSV writer fails on a key it doesn't expect, and leaves a column blank if a key is missing."""
    [variable] = parse([row(30, 1, "SEXO", code="1", label="Hombre")]).values()
    assert list(variable.row()) == ed.VARIABLE_FIELDS
    assert list(ed.code_rows([variable])[0]) == ed.CODE_FIELDS


def test_a_code_goes_under_codigos_validos_and_its_label_under_concepto_as_in_the_pdf():
    [variable] = parse([row(30, 1, "SEXO", code="1", label="Hombre")]).values()
    assert ed.code_rows([variable]) == [
        {"tabla": "TPrueba", "mnemonico": "SEXO", "codigos_validos": "1", "concepto": "Hombre"}]


# --------------------------------------------------------------------------- #
# Files
# --------------------------------------------------------------------------- #

def test_the_year_comes_from_the_file_name_and_must_be_in_the_text():
    assert ed.year_of(Path("fd_envipe2026.pdf"), ["… Seguridad Pública 2026. ENVIPE"]) == "2026"
    with pytest.raises(SystemExit):
        ed.year_of(Path("fd_envipe2027.pdf"), ["… Seguridad Pública 2026. ENVIPE"])
    with pytest.raises(SystemExit):
        ed.year_of(Path("descriptor.pdf"), ["… Seguridad Pública 2026. ENVIPE"])


def test_the_pdf_is_the_only_descriptor_in_the_editions_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(ed.paths, "envipe_year_dir", lambda year: tmp_path)
    (tmp_path / "fd_envipe2026.pdf").write_bytes(b"")
    (tmp_path / "otro_documento.pdf").write_bytes(b"")
    assert ed.find_pdf(2026) == tmp_path / "fd_envipe2026.pdf"

    (tmp_path / "fd_envipe2026_copia.pdf").write_bytes(b"")
    with pytest.raises(SystemExit):
        ed.find_pdf(2026)


def test_a_pdf_from_another_edition_than_asked_for_is_refused():
    ed.check_requested_year("2026", 2026)
    ed.check_requested_year("2026", None)   # --pdf without --anio: nothing to compare
    with pytest.raises(SystemExit):
        ed.check_requested_year("2026", 2027)


def test_the_data_folder_is_found_by_year_only_when_there_is_one(tmp_path):
    """The fixture's folder name doesn't follow INEGI's usual pattern on purpose: the
    folder is found by what it holds, not by rebuilding its name."""
    data = tmp_path / "datos de 2026 descargados"
    data.mkdir()
    (data / "TPrueba.csv").write_text('"A","B"\n', encoding="utf-8-sig")
    assert ed.find_data_folder(tmp_path, "2026") == data
    assert ed.data_columns(data, ["TPrueba", "TFalta"]) == {"TPrueba": ["A", "B"]}

    other = tmp_path / "copia 2026"
    other.mkdir()
    (other / "TPrueba.csv").write_text('"A"\n', encoding="utf-8")
    assert ed.find_data_folder(tmp_path, "2026") is None
