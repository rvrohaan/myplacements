"""Read a CO-PO mapping matrix from the files MyOBE exports.

MyOBE's "CO-PO Mapping" module exports the same table three ways (TXT, DOCX,
PDF); the TXT and DOCX ones are read here, plus a plain CSV/XLSX grid for
colleges that keep the matrix in a spreadsheet. Every format is the same shape:

    CO \\ PO | PO1 | PO2 | ... | PSO1
    CO1     |  3  |  2  | ... |  -
    CO2     |  -  |  3  | ... |  1

with strengths 0-3 and a dash (or blank) for "not mapped". Deterministic
parsing, no model: a mapping that is read wrong silently skews every PO figure
built on it, so an unreadable file is an error the user sees, never a guess.

The DOCX is read with the standard library (a .docx is a zip of XML), so this
needs no extra dependency.
"""

import csv
import io
import re
import zipfile
from xml.etree import ElementTree

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_CO = re.compile(r"^CO\s*0*(\d+)$", re.IGNORECASE)
_PO = re.compile(r"^(PO|PSO)\s*0*(\d+)$", re.IGNORECASE)
_COURSE = re.compile(r"Course:\s*(?P<code>[^\s—–-]+)\s*[—–-]\s*(?P<title>.+)", re.IGNORECASE)


def _norm_co(text: str):
    m = _CO.match(text.strip())
    return f"CO{int(m.group(1))}" if m else None


def _norm_po(text: str):
    m = _PO.match(text.strip())
    return f"{m.group(1).upper()}{int(m.group(2))}" if m else None


def _strength(text) -> int:
    t = str(text if text is not None else "").strip()
    if t in ("", "-", "–", "—"):
        return 0
    try:
        v = int(round(float(t)))
    except ValueError:
        raise ValueError(f"'{t}' is not a mapping strength. Use 0-3, or a dash for none.")
    if not 0 <= v <= 3:
        raise ValueError(f"Mapping strength {v} is out of range. Use 0, 1, 2 or 3.")
    return v


def _from_grid(rows: list[list]) -> dict:
    """Find the header row (first cell starts with "CO", the rest are POs) and
    read the CO rows beneath it."""
    for i, row in enumerate(rows):
        cells = [str(c).strip() if c is not None else "" for c in row]
        if not cells or not cells[0].upper().startswith("CO"):
            continue
        pos = [_norm_po(c) for c in cells[1:]]
        if not any(pos):
            continue
        mapping = {}
        for r in rows[i + 1:]:
            rc = [str(c).strip() if c is not None else "" for c in r]
            if not rc or not rc[0]:
                continue
            co = _norm_co(rc[0])
            if not co:
                break  # end of the table
            mapping[co] = {
                po: _strength(rc[j + 1] if j + 1 < len(rc) else "")
                for j, po in enumerate(pos) if po
            }
        if mapping:
            return {"pos": [p for p in pos if p], "mapping": mapping}
    raise ValueError("Couldn't find a CO-PO table. The first column header should be 'CO \\ PO' with PO1, PO2... across the top.")


def _txt_rows(text: str) -> list[list]:
    rows = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("|") and line.endswith("|"):
            rows.append([c.strip() for c in line.strip("|").split("|")])
    return rows


def _docx_tables(data: bytes) -> tuple[list[list[list]], str]:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        xml = z.read("word/document.xml")
    root = ElementTree.fromstring(xml)
    text = " ".join(t.text or "" for t in root.iter(f"{_W}t"))
    tables = []
    for tbl in root.iter(f"{_W}tbl"):
        rows = []
        for tr in tbl.iter(f"{_W}tr"):
            rows.append(["".join(t.text or "" for t in tc.iter(f"{_W}t")) for tc in tr.iter(f"{_W}tc")])
        tables.append(rows)
    return tables, text


def parse(filename: str, data: bytes) -> dict:
    """``{"pos": [...], "mapping": {co: {po: 0-3}}, "course_code", "course_title"}``."""
    name = (filename or "").lower()
    course_text = ""
    if name.endswith(".docx"):
        try:
            tables, course_text = _docx_tables(data)
        except (zipfile.BadZipFile, KeyError, ElementTree.ParseError):
            raise ValueError("That .docx could not be opened. Re-export the mapping from MyOBE and try again.")
        result = None
        for t in tables:
            try:
                result = _from_grid(t)
                break
            except ValueError:
                continue
        if result is None:
            raise ValueError("No CO-PO table found in the document.")
    elif name.endswith(".txt"):
        course_text = data.decode("utf-8", errors="replace")
        result = _from_grid(_txt_rows(course_text))
    elif name.endswith(".csv"):
        text = data.decode("utf-8-sig", errors="replace")
        result = _from_grid(list(csv.reader(io.StringIO(text))))
    elif name.endswith(".xlsx"):
        from openpyxl import load_workbook

        wb = load_workbook(io.BytesIO(data), data_only=True, read_only=True)
        result = None
        for ws in wb.worksheets:
            try:
                result = _from_grid([list(r) for r in ws.iter_rows(values_only=True)])
                break
            except ValueError:
                continue
        if result is None:
            raise ValueError("No CO-PO table found in the workbook.")
    elif name.endswith(".pdf"):
        raise ValueError("PDF can't be read reliably. Export the mapping from MyOBE as TXT or DOCX instead.")
    else:
        raise ValueError("Upload the mapping as TXT or DOCX (as MyOBE exports it), or CSV/XLSX.")

    m = _COURSE.search(course_text or "")
    result["course_code"] = m.group("code").strip() if m else None
    result["course_title"] = m.group("title").strip().splitlines()[0][:200] if m else None
    if not any(v for row in result["mapping"].values() for v in row.values()):
        raise ValueError("Every cell in the mapping is empty. Nothing maps a CO to a PO.")
    return result
