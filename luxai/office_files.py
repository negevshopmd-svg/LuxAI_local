"""Bounded creation and reviewable edits for standard Office files.

All entry points work on in-memory snapshots. No Office app, macro, linked
file, formula evaluation or network access is needed to write a proposal.
"""
from __future__ import annotations

from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from difflib import SequenceMatcher
from io import BytesIO
from itertools import accumulate, islice
import json
import math
from pathlib import PurePosixPath
import re
import stat
import zipfile


_MAX_BYTES = 10 * 1024 * 1024
_MAX_XML_BYTES = 8 * 1024 * 1024
_MAX_EXPANSION = 40 * 1024 * 1024
_MAX_ROWS, _MAX_COLS = 1000, 64
_MAX_SHEETS, _MAX_SLIDES = 12, 40
_MAX_EDITS = 150
_MAIN_PART = {"xlsx": "xl/workbook.xml", "pptx": "ppt/presentation.xml"}
_XML_DECLARATION = re.compile(br"<!\s*(?:DOCTYPE|ENTITY)\b", re.I)
_CELL = re.compile(r"\$?[A-Z]{1,3}\$?[1-9][0-9]{0,6}")
_FUNCTIONS = frozenset("""
SUM AVERAGE MIN MAX COUNT COUNTA ROUND IF AND OR ABS SUMIF SUMIFS COUNTIF COUNTIFS
AVERAGEIF AVERAGEIFS IFERROR NOT ROUNDUP ROUNDDOWN INT MOD MEDIAN SMALL LARGE
VLOOKUP HLOOKUP INDEX MATCH LEFT RIGHT MID LEN TRIM UPPER LOWER CONCATENATE
DATE DAY MONTH YEAR TODAY COUNTBLANK PRODUCT
""".split())


@dataclass(frozen=True)
class OfficeDraft:
    kind: str
    title: str
    preview: str
    content: bytes


def _fields(record, required):
    if not isinstance(record, dict) or set(record) != set(required.split()):
        raise ValueError("Unexpected fields in the Office proposal.")


def _items(value, maximum, *, empty=False):
    if not isinstance(value, list) or not (0 if empty else 1) <= len(value) <= maximum:
        raise ValueError("The Office proposal has too few or too many items.")
    return value


def _text(value, limit=1500, *, empty=False):
    if (not isinstance(value, str) or len(value) > limit or (not empty and not value.strip())
            or any((ord(char) < 32 and char not in "\t\n\r") or 0xD800 <= ord(char) <= 0xDFFF
                   or ord(char) in (0xFFFE, 0xFFFF) for char in value)):
        raise ValueError("The Office proposal contains missing, oversized or invalid text.")
    return value


def _check_package(data, kind):
    """Reject encrypted, unsafe and oversized packages before the readers unpack them."""
    if not isinstance(data, bytes) or not 0 < len(data) <= _MAX_BYTES or kind not in _MAIN_PART:
        raise ValueError("Select a supported Office file under 10 MB.")
    try:
        with zipfile.ZipFile(BytesIO(data)) as package:
            entries = package.infolist()
            if len(entries) > 2000 or sum(entry.file_size for entry in entries) > _MAX_EXPANSION:
                raise ValueError("The Office archive is too large to process safely.")
            seen = set()
            for entry in entries:
                name = entry.orig_filename
                path = PurePosixPath(name)
                key = name.casefold()
                if (entry.filename != name or not path.parts or path.is_absolute() or ".." in path.parts
                        or "\\" in name or ":" in name or any(ord(char) < 32 for char in name)
                        or key in seen or stat.S_ISLNK(entry.external_attr >> 16) or entry.flag_bits & 1):
                    raise ValueError("The Office archive has encrypted or unsafe entries.")
                if key.endswith("vbaproject.bin"):
                    raise ValueError("Office files with macros are not supported.")
                if entry.file_size > 300 * max(1, entry.compress_size):
                    raise ValueError("The Office archive exceeds the safe compression ratio.")
                if key.endswith((".xml", ".rels")):
                    if entry.file_size > _MAX_XML_BYTES or _XML_DECLARATION.search(package.read(entry).replace(b"\0", b"")):
                        raise ValueError("The Office archive contains oversized or unsafe XML.")
                seen.add(key)
            if not {_MAIN_PART[kind], "[Content_Types].xml"} <= set(package.namelist()):
                raise ValueError("The Office package does not match the file extension.")
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError, OSError) as exc:
        raise ValueError("The Office archive is damaged or uses unsupported compression.") from exc


def _bounded_preview(lines, max_chars, truncated):
    text = "\n".join(lines)
    return text[:max_chars], bool(truncated or len(text) > max_chars)


def _cell_display(value):
    if value is None:
        return ""
    return json.dumps(value, default=str, ensure_ascii=False)


def _sheet_preview(data, max_chars):
    from openpyxl import load_workbook
    from openpyxl.utils.cell import get_column_letter

    workbook = load_workbook(BytesIO(data), read_only=True, data_only=False, keep_links=False)
    lines, budget = [], max_chars
    truncated = len(workbook.worksheets) > _MAX_SHEETS or bool(workbook.chartsheets)
    try:
        for sheet in workbook.worksheets[:_MAX_SHEETS]:
            if sheet.max_row is None or sheet.max_column is None:
                truncated = True
            if (sheet.max_row or 0) > _MAX_ROWS or (sheet.max_column or 0) > _MAX_COLS:
                truncated = True
            lines.append("Sheet " + json.dumps(sheet.title, ensure_ascii=False))
            for row_no, row in enumerate(sheet.iter_rows(max_row=min(sheet.max_row or _MAX_ROWS, _MAX_ROWS),
                                                        max_col=min(sheet.max_column or _MAX_COLS, _MAX_COLS),
                                                        values_only=True), 1):
                for index, value in enumerate(row, 1):
                    if value is None:
                        continue
                    line = f"{get_column_letter(index)}{row_no}: {_cell_display(value)}"
                    lines.append(line)
                    budget -= len(line) + 1
                    if budget <= 0:
                        return _bounded_preview(lines, max_chars, True)
    finally:
        workbook.close()
    return _bounded_preview(lines, max_chars, truncated)


def _slide_preview(data, max_chars):
    from pptx import Presentation

    presentation = Presentation(BytesIO(data))
    truncated = len(presentation.slides) > _MAX_SLIDES
    lines, budget = [], max_chars
    for number, slide in enumerate(presentation.slides, 1):
        if number > _MAX_SLIDES:
            break
        lines.append(f"Slide {number}")
        for shape_no, shape in enumerate(slide.shapes, 1):
            if shape_no > 80:
                truncated = True
                break
            if shape.has_table:
                table = shape.table
                truncated |= len(table.rows) > _MAX_ROWS or len(table.columns) > _MAX_COLS
                entries = (
                    (f"shape {shape_no} row {row_no} column {column_no} paragraph {i}", para.text)
                    for row_no, row in enumerate(islice(table.rows, _MAX_ROWS), 1)
                    for column_no, cell in enumerate(islice(row.cells, _MAX_COLS), 1)
                    if not cell.is_spanned
                    for i, para in enumerate(cell.text_frame.paragraphs, 1)
                )
            elif shape.has_text_frame:
                entries = ((f"shape {shape_no} paragraph {i}", p.text)
                           for i, p in enumerate(shape.text_frame.paragraphs, 1))
            else:
                continue
            for label, content in entries:
                if not content.strip():
                    continue
                line = f"{label}: {content}"
                lines.append(line)
                budget -= len(line) + 1
                if budget <= 0:
                    return _bounded_preview(lines, max_chars, True)
    return _bounded_preview(lines, max_chars, truncated)


def extract_office(data, kind, *, max_chars):
    _check_package(data, kind)
    try:
        return (_sheet_preview if kind == "xlsx" else _slide_preview)(data, max_chars)
    except Exception as exc:
        raise ValueError("The Office file could not be read.") from exc


def _address(value):
    from openpyxl.utils.cell import coordinate_to_tuple

    if not isinstance(value, str) or not _CELL.fullmatch(value):
        raise ValueError("Choose a valid A1 cell address.")
    row, col = coordinate_to_tuple(value.replace("$", ""))
    if row > 10_000 or col > 256:
        raise ValueError("The cell is outside the supported Office edit area.")
    return row, col


_LITERAL = re.compile(r'"(?:[^"\\]|\\.)*"|«[^»]*»|„[^”"]*[”"]|“[^”]*”|‘[^’]*’|(?<!\w)\'(?:[^\']|\'\')*\'(?!\w)')
_REFERENCE = re.compile(r"(?<![\w$])(\$?[A-Za-z]{1,3}\$?[1-9]\d{0,4})"
                        r"(?:\s*:\s*(\$?[A-Za-z]{1,3}\$?[1-9]\d{0,4}))?(?!\w)")


def has_cell_reference(request):
    return bool(_REFERENCE.search(request[:12000]))


def requested_cells(data, request):
    """A small, explicit A1 selection can be reviewed even when the whole workbook cannot."""
    from openpyxl import load_workbook
    from openpyxl.utils.cell import get_column_letter

    selection = _LITERAL.sub(" ", request[:12000])
    if re.search(r"""["«»„“”‘’]|(?<!\w)'""", selection):
        return None  # An unterminated literal cannot confer edit rights.
    references = _REFERENCE.findall(selection)
    if not references or len(references) > 50:
        return None
    cells = set()
    for a, b in references:
        top, left = _address(a.upper())
        bottom, right = _address((b or a).upper())
        if bottom < top or right < left or (bottom-top+1)*(right-left+1) > 150:
            return None
        cells.update((row, col) for row in range(top, bottom+1) for col in range(left, right+1))
        if len(cells) > 150:
            return None
    _check_package(data, "xlsx")
    book = load_workbook(BytesIO(data), read_only=True, data_only=False, keep_links=False)
    try:
        sheets = [sheet for sheet in book.worksheets if sheet.sheet_state == "visible"]
        if len(book.worksheets) != 1:
            sheets = [sheet for sheet in sheets if re.search(r"(?<!\w)" + re.escape(sheet.title) + r"(?!\w)", selection, re.I)]
        if len(sheets) != 1:
            return None
        sheet = sheets[0]
        rows, cols = zip(*cells)
        values = {}
        for row_no, row in enumerate(sheet.iter_rows(min_row=min(rows), max_row=max(rows),
                                      min_col=min(cols), max_col=max(cols), values_only=True), min(rows)):
            for col, value in enumerate(row, min(cols)):
                if (row_no, col) in cells:
                    values[row_no, col] = value
        lines = ["Only the following cells may be edited. Sheet " + json.dumps(sheet.title, ensure_ascii=False)]
        for row, col in sorted(cells):
            value = values.get((row, col))
            if value is not None and len(str(value)) > 500:
                return None
            lines.append(f"{get_column_letter(col)}{row}: {_cell_display(value)}")
        return "\n".join(lines), frozenset((sheet.title, r, c) for r, c in cells)
    finally:
        book.close()


def _check_range(value, sheets):
    if "!" in value:
        sheet, value = value.rsplit("!", 1)
        if sheet.startswith("'") and sheet.endswith("'"):
            sheet = sheet[1:-1].replace("''", "'")
        if sheet not in sheets or re.search(r"[\[\]:\\/!]", sheet):
            raise ValueError("Only worksheets in this workbook are supported.")
    cells = value.split(":")
    if len(cells) > 2:
        raise ValueError("Use a same-sheet range in the Excel formula.")
    for address in cells:
        _address(address.upper())


def _check_arity(name, count):
    exact = {"TODAY": 0, "ROUND": 2, "ROUNDUP": 2, "ROUNDDOWN": 2, "MOD": 2, "IFERROR": 2,
             "SMALL": 2, "LARGE": 2, "COUNTIF": 2, "MID": 3, "DATE": 3}
    if name in {"ABS", "INT", "LEN", "TRIM", "UPPER", "LOWER", "DAY", "MONTH", "YEAR", "NOT", "COUNTBLANK"}:
        valid = count == 1
    elif name in exact:
        valid = count == exact[name]
    elif name in {"IF", "MATCH", "SUMIF", "AVERAGEIF"}:
        valid = count in (2, 3)
    elif name in {"LEFT", "RIGHT"}:
        valid = count in (1, 2)
    elif name in {"VLOOKUP", "HLOOKUP"}:
        valid = count in (3, 4)
    elif name == "INDEX":
        valid = 2 <= count <= 4
    elif name == "COUNTIFS":
        valid = count >= 2 and count % 2 == 0
    elif name in {"SUMIFS", "AVERAGEIFS"}:
        valid = count >= 3 and count % 2 == 1
    else:
        valid = count > 0
    if not valid:
        raise ValueError("Incorrect number of Excel function arguments.")


def _formula(expression, sheets=()):
    from openpyxl.formula import Tokenizer
    from openpyxl.formula.tokenizer import Token, TokenizerError

    _text(expression, 480)
    if not expression.startswith("="):
        raise ValueError("A formula starts with an equals sign.")
    try:
        tokens = [t for t in Tokenizer(expression).items if t.type != Token.WSPACE]
    except (TokenizerError, ValueError, IndexError) as exc:
        raise ValueError("Malformed Excel formula.") from exc
    if not tokens or len(tokens) > 80:
        raise ValueError("Excel formula is missing or too complex.")
    stack = []
    previous = None
    need_value = True
    for token in tokens:
        kind, subtype, value = token.type, token.subtype, token.value
        if kind in (Token.FUNC, Token.PAREN) and subtype == Token.OPEN and need_value:
            name = value[:-1].upper() if kind == Token.FUNC else ""
            if kind == Token.FUNC and name not in _FUNCTIONS:
                raise ValueError("The proposal contains a non-local or unsupported Excel function.")
            stack.append((kind, name, 0))
        elif kind in (Token.FUNC, Token.PAREN) and subtype == Token.CLOSE:
            if not stack or stack[-1][0] != kind:
                raise ValueError("Unmatched closing parenthesis.")
            _, name, separators = stack.pop()
            if need_value and (name != "TODAY" or separators or previous is None or previous.subtype != Token.OPEN):
                raise ValueError("Missing operand.")
            if name:
                _check_arity(name, 0 if need_value else separators + 1)
            need_value = False
        elif kind == Token.SEP and value == "," and not need_value and stack and stack[-1][0] == Token.FUNC:
            group, name, count = stack[-1]
            stack[-1] = (group, name, count + 1)
            need_value = True
        elif kind == Token.OPERAND and need_value and subtype in {"RANGE", "NUMBER", "LOGICAL", "TEXT"}:
            if subtype == "RANGE":
                _check_range(value, sheets)
            if subtype == "NUMBER" and not math.isfinite(float(value)):
                raise ValueError("Invalid numeric operand.")
            need_value = False
        elif (kind == Token.OP_IN and not need_value
              and value in {"+", "-", "*", "/", "^", "&", "=", "<>", ">", "<", ">=", "<="}):
            need_value = True
        elif not ((kind == Token.OP_PRE and need_value) or (kind == Token.OP_POST and not need_value)):
            raise ValueError("Unsupported or misplaced Excel formula token.")
        previous = token
    if stack or need_value:
        raise ValueError("Incomplete Excel formula.")
    return expression


def _set_cell(cell, value):
    if isinstance(value, dict):
        _fields(value, "formula")
        cell.value = _formula(value["formula"], cell.parent.parent.sheetnames)
    elif isinstance(value, str):
        cell.value = _text(value, 2000, empty=True)
        cell.data_type = "s"  # A leading equals sign here is ordinary text.
    elif value is None or type(value) is bool:
        cell.value = value
    elif type(value) in {int, float} and abs(value) <= 1e100 and math.isfinite(value):
        # Excel numbers have 15 significant digits. Show preserved identifiers
        # as quoted text in the preview, and store exactly that text.
        exact = str(value)
        if (type(value) is int and abs(value) >= 10**15) or float(format(value, ".15g")) != value:
            cell.value = exact
            cell.data_type = "s"
            cell.number_format = "@"
        else:
            cell.value = value
    else:
        raise ValueError("Use text, a finite number, true/false, null or a validated formula.")


def _save(package):
    output = BytesIO()
    package.save(output)
    data = output.getvalue()
    if len(data) > _MAX_BYTES:
        raise ValueError("The generated Office file exceeds the 10 MB limit.")
    return data


def _edit_workbook(data, edits):
    from openpyxl import load_workbook
    from openpyxl.cell.cell import MergedCell

    workbook = load_workbook(BytesIO(data), rich_text=True, keep_links=True)
    changes, seen = [], set()
    expected = {}
    try:
        for edit in edits:
            _fields(edit, "sheet cell value")
            sheet = _text(edit["sheet"], 31)
            if sheet not in workbook.sheetnames:
                raise ValueError("The proposal refers to a worksheet that is missing.")
            if not isinstance(edit["cell"], str):
                raise ValueError("Choose a valid A1 cell address.")
            row, col = _address(edit["cell"].upper())
            if (sheet, row, col) in seen:
                raise ValueError("The same cell is listed more than once.")
            seen.add((sheet, row, col))
            cell = workbook[sheet].cell(row, col)
            if isinstance(cell, MergedCell):
                raise ValueError("Choose the first cell of the merged region.")
            before = _cell_display(cell.value)
            _set_cell(cell, edit["value"])
            expected[sheet, cell.coordinate] = None if cell.value == "" else cell.value
            changes.append((f"{sheet} · {cell.coordinate}", before, _cell_display(expected[sheet, cell.coordinate])))
        result = _save(workbook)
        check = load_workbook(BytesIO(result), data_only=False, keep_links=False)
        try:
            for (sheet, address), intended in expected.items():
                if check[sheet][address].value != intended:
                    raise ValueError("The saved cell differs from its preview. Use text to keep the exact value.")
        finally:
            check.close()
        return result, changes
    finally:
        workbook.close()


def _position(sequence, number):
    if type(number) is not int or not 1 <= number <= len(sequence):
        raise ValueError("The proposal refers to an unknown slide, shape or paragraph.")
    return sequence[number - 1]


def _replace_paragraph_text(paragraph, before, after):
    """Keep changes in the existing formatting runs, including mixed formatting."""
    if before == after:
        return
    runs = paragraph.runs
    if not runs:
        paragraph.add_run().text = after
        return
    if len(before) > 1500:
        raise ValueError("Choose a PowerPoint paragraph of at most 1500 characters.")
    ends = list(accumulate(len(run.text) for run in runs))
    parts = [[] for _ in runs]
    for tag, old_start, old_end, new_start, new_end in SequenceMatcher(None, before, after, autojunk=False).get_opcodes():
        if tag == "delete":
            continue
        if tag == "insert":
            index = max(0, bisect_left(ends, old_start))
            parts[index].append(after[new_start:new_end])
            continue
        old_size = old_end - old_start
        new_size = new_end - new_start
        first = bisect_right(ends, old_start)
        last = bisect_left(ends, old_end)
        offset = new_start
        for index in range(first, last + 1):
            boundary = new_start + (min(ends[index], old_end) - old_start) * new_size // old_size
            parts[index].append(after[offset:boundary])
            offset = boundary
    for run, chunks in zip(runs, parts):
        run.text = "".join(chunks)


def _edit_presentation(data, edits):
    from pptx import Presentation

    presentation = Presentation(BytesIO(data))
    changes, seen = [], set()
    for edit in edits:
        if isinstance(edit, dict) and "append" in edit:
            _fields(edit, "append")
            title, bullets = _slide_content(edit["append"])
            _add_slide(presentation, title, bullets)
            changes.append((f"Slide {len(presentation.slides)}", "", "\n".join([title, *bullets])))
            continue
        table_cell = isinstance(edit, dict) and ("row" in edit or "column" in edit)
        _fields(edit, "slide shape row column paragraph text" if table_cell else "slide shape paragraph text")
        slide = _position(presentation.slides, edit["slide"])
        shape = _position(slide.shapes, edit["shape"])
        location = (edit["slide"], edit["shape"], edit["paragraph"])
        label = f"Slide {edit['slide']} · shape {edit['shape']}"
        if table_cell:
            if not shape.has_table:
                raise ValueError("Choose a slide table.")
            row = _position(shape.table.rows, edit["row"])
            cell = _position(row.cells, edit["column"])
            if cell.is_spanned:
                raise ValueError("Choose the first cell of the merged region.")
            frame = cell.text_frame
            label += f" · row {edit['row']} · column {edit['column']}"
            location += (edit["row"], edit["column"])
        elif shape.has_text_frame:
            frame = shape.text_frame
        else:
            raise ValueError("Choose a slide text box or a table cell.")
        paragraph = _position(frame.paragraphs, edit["paragraph"])
        if location in seen:
            raise ValueError("The same slide paragraph is listed more than once.")
        seen.add(location)
        before, after = paragraph.text, _text(edit["text"], empty=True)
        runs = paragraph.runs
        if len(paragraph._p) - int(paragraph._p.pPr is not None) - int(paragraph._p.endParaRPr is not None) != len(runs):
            raise ValueError("The selected paragraph contains fields or special line breaks.")
        _replace_paragraph_text(paragraph, before, after)
        changes.append((f"{label} · paragraph {edit['paragraph']}", before, after))
    return _save(presentation), changes


def revise_office(data, kind, operations):
    _check_package(data, kind)
    operations = _items(operations, _MAX_EDITS if kind == "xlsx" else _MAX_SLIDES)
    try:
        return (_edit_workbook if kind == "xlsx" else _edit_presentation)(data, operations)
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("The revised Office copy could not be prepared.") from exc


def _make_document(title, draft):
    from docx import Document

    _fields(draft, "title sections")
    doc = Document()
    doc.core_properties.title = title
    doc.add_heading(title, 0)
    preview = [title]
    for section in _items(draft["sections"], 20):
        _fields(section, "heading paragraphs")
        heading = _text(section["heading"], 160, empty=True)
        if heading:
            doc.add_heading(heading, level=1)
            preview.append(heading)
        for value in _items(section["paragraphs"], 30):
            text = _text(value, 3200)
            doc.add_paragraph(text)
            preview.append(text)
    return _save(doc), "\n\n".join(preview)


def _make_workbook(title, draft):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils.cell import get_column_letter

    _fields(draft, "title sheets")
    workbook = Workbook()
    workbook.properties.title = title
    workbook.remove(workbook.active)
    preview = [title]
    for data in _items(draft["sheets"], _MAX_SHEETS):
        _fields(data, "name rows")
        name = _text(data["name"], 31)
        if name.lower() in {sheet.lower() for sheet in workbook.sheetnames} or re.search(r"[\\/*?:\[\]]", name):
            raise ValueError("Excel worksheet names must be unique and valid.")
        sheet = workbook.create_sheet(name)
        sheet.freeze_panes = "A2"
        preview.append(f"[{sheet.title}]")
        for row_no, row in enumerate(_items(data["rows"], _MAX_ROWS), 1):
            rendered = []
            for col, value in enumerate(_items(row, _MAX_COLS), 1):
                cell = sheet.cell(row_no, col)
                _set_cell(cell, value)
                if row_no == 1:
                    cell.font = Font(bold=True, color="FFFFFF")
                    cell.fill = PatternFill("solid", fgColor="243D59")
                rendered.append(_cell_display(cell.value))
            preview.append(" | ".join(rendered))
        for col in range(1, sheet.max_column + 1):
            sheet.column_dimensions[get_column_letter(col)].width = 21
    return _save(workbook), "\n".join(preview)


def _slide_content(value):
    _fields(value, "title bullets")
    return _text(value["title"], 140), [_text(text, 220) for text in _items(value["bullets"], 6, empty=True)]


def _add_slide(presentation, title, bullets):
    from pptx.dml.color import RGBColor
    from pptx.util import Inches, Pt

    slide = presentation.slides.add_slide(min(presentation.slide_layouts, key=lambda layout: len(layout.placeholders)))
    width, height = presentation.slide_width, presentation.slide_height
    title_box = slide.shapes.add_textbox(Inches(.6), Inches(.45), width - Inches(1.2), Inches(1))
    title_box.text_frame.word_wrap = True
    run = title_box.text_frame.paragraphs[0].add_run()
    run.text, run.font.size, run.font.bold = title, Pt(29), True
    run.font.color.rgb = RGBColor.from_string("243D59")
    body = slide.shapes.add_textbox(Inches(.7), Inches(1.7), width - Inches(1.4), height - Inches(2))
    body.text_frame.word_wrap = True
    for i, text in enumerate(bullets):
        paragraph = body.text_frame.add_paragraph() if i else body.text_frame.paragraphs[0]
        paragraph.text = "•  " + text
        paragraph.font.size = Pt(19)
        paragraph.space_after = Pt(8)


def _make_presentation(title, draft):
    from pptx import Presentation
    from pptx.util import Inches

    _fields(draft, "title slides")
    presentation = Presentation()
    presentation.slide_width, presentation.slide_height = Inches(13.333), Inches(7.5)
    presentation.core_properties.title = title
    preview = [title]
    for number, value in enumerate(_items(draft["slides"], _MAX_SLIDES), 1):
        slide_title, bullets = _slide_content(value)
        _add_slide(presentation, slide_title, bullets)
        preview.append(f"{number}. {slide_title}")
        preview.extend(f"• {text}" for text in bullets)
    return _save(presentation), "\n".join(preview)


_WRITERS = {"docx": _make_document, "xlsx": _make_workbook, "pptx": _make_presentation}


def prepare_draft(kind, draft):
    if kind not in _WRITERS or not isinstance(draft, dict):
        raise ValueError("The model did not provide a valid Office draft.")
    title = _text(draft.get("title"), 120)
    if len(json.dumps(draft, ensure_ascii=False)) > 48_000:
        raise ValueError("The Office draft exceeds the review limit.")
    content, preview = _WRITERS[kind](title, draft)
    return OfficeDraft(kind, title.strip(), preview, content)
