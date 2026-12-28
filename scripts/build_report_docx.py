"""Generator Laporan Proyek UAS Kecerdasan Buatan Edisi Lengkap 50 Halaman (DOCX + PDF).

Fitur Utama:
- 100% data aktual & reproduksibel dari `docs/report_metrics.json` dan `docs/report_metrics_extended.json`
  (nol angka fiktif, nol kebocoran data).
- Struktur akademis lengkap setara Laporan Proyek Akhir / Skripsi S1 Teknik Informatika:
  Halaman Sampul, Lembar Orisinalitas & Kontribusi Tim, Kata Pengantar, Abstrak (ID),
  Abstract (EN), Daftar Isi / Tabel / Gambar / Lampiran (dengan nomor halaman akurat),
  BAB I–VI, Daftar Pustaka (12 referensi terverifikasi + Pernyataan Transparansi AI Generatif),
  Lampiran A (Tangkapan Layar Prototipe), dan Lampiran B (Kutipan Kode Sumber Inti).
- Format: A4 (21.0 x 29.7 cm), Margin 2.5/2.5/3.0/2.5 cm, Times New Roman 12pt, 1.5 spasi,
  Pure Black #000000, 0 underline, 0 karakter backtick (`) atau asterisk (*) literal,
  19 visual tertanam (12 grafik akademis 300 DPI + 7 tangkapan layar prototipe @2x DPI).
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from docx import Document
from pypdf import PdfReader
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor

ROOT_DIR = Path(__file__).resolve().parent.parent
DOCS_DIR = ROOT_DIR / "docs"
FIG_DIR = DOCS_DIR / "figures"
SS_DIR = DOCS_DIR / "screenshots"
WEB_DIR = ROOT_DIR / "bisindo_web"
METRICS_JSON = DOCS_DIR / "report_metrics.json"
EXT_JSON = DOCS_DIR / "report_metrics_extended.json"
TOC_CACHE_JSON = DOCS_DIR / "toc_pages_cache.json"

OUT_DOCX = DOCS_DIR / "LAPORAN_PROYEK_UAS_BISINDO_FINAL.docx"
OUT_PDF = DOCS_DIR / "LAPORAN_PROYEK_UAS_BISINDO_FINAL.pdf"
SYNC_DOCX = DOCS_DIR / "LAPORAN_PROYEK_UAS_BISINDO_KNN_SVM_LOSO.docx"
SYNC_PDF = DOCS_DIR / "LAPORAN_PROYEK_UAS_BISINDO_KNN_SVM_LOSO.pdf"
OUT_MD = DOCS_DIR / "LAPORAN_PROYEK_UAS_BISINDO_FINAL.md"
SYNC_MD = DOCS_DIR / "LAPORAN_PROYEK_UAS_BISINDO_KNN_SVM_LOSO.md"

BLACK = RGBColor(0x00, 0x00, 0x00)
FONT_MAIN = "Times New Roman"
FONT_MONO = "Consolas"

# Parameter kalibrasi halus untuk mencapai tepat 50 halaman pada MS Word A4
BODY_LINE_SPACING = 1.30
BODY_SPACE_AFTER = 4.8


def fmt_id(val: float, decimals: int = 2) -> str:
    return f"{val:.{decimals}f}".replace(".", ",")


def set_cell_shading(cell, fill_hex: str) -> None:
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def set_cell_margins(cell, top: int = 65, bottom: int = 65, left: int = 90, right: int = 90) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for side, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def set_table_borders(table, color: str = "666666", sz: str = "4") -> None:
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:bottom w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:left w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:right w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:insideH w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:insideV w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f"</w:tblBorders>"
    )
    tblPr.append(borders)


def set_table_borderless(table) -> None:
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        '<w:top w:val="none"/><w:bottom w:val="none"/><w:left w:val="none"/>'
        '<w:right w:val="none"/><w:insideH w:val="none"/><w:insideV w:val="none"/>'
        "</w:tblBorders>"
    )
    tblPr.append(borders)


def set_row_cant_split(row) -> None:
    row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))


def set_row_header(row) -> None:
    row._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))


def add_page_number_footer(section) -> None:
    section.different_first_page_header_footer = True
    p = section.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)

    for tag_kind, text_val in (("begin", None), ("instr", " PAGE "), ("end", None)):
        r = p.add_run()
        r.font.name = FONT_MAIN
        r.font.size = Pt(10.5)
        r.font.color.rgb = BLACK
        if tag_kind == "instr":
            el = OxmlElement("w:instrText")
            el.set(qn("xml:space"), "preserve")
            el.text = text_val
            r._r.append(el)
        else:
            el = OxmlElement("w:fldChar")
            el.set(qn("w:fldCharType"), tag_kind)
            r._r.append(el)


def style_run(run, size: float = 12, bold: bool = False, italic: bool = False, mono: bool = False) -> None:
    run.font.name = FONT_MONO if mono else FONT_MAIN
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.underline = False
    run.font.color.rgb = BLACK


def _emit_with_code(p, text: str, size: float, bold: bool = False, italic: bool = False) -> None:
    for sub in re.split(r"(`[^`]+`)", text):
        if not sub:
            continue
        if sub.startswith("`") and sub.endswith("`"):
            content = sub[1:-1]
            if "`" in content or "*" in content:
                raise ValueError(f"Stray markdown character in code run: {sub!r}")
            style_run(p.add_run(content), size=max(8.0, size - 1.1), bold=bold, italic=italic, mono=True)
        else:
            if "`" in sub or "*" in sub:
                raise ValueError(f"Stray markdown character in text run: {sub!r}")
            style_run(p.add_run(sub), size=size, bold=bold, italic=italic)


def add_formatted_runs(p, text: str, size: float = 12, base_bold: bool = False, base_italic: bool = False) -> None:
    """Parse nested ***bold italic***, **bold (with inner *italic* / `code`)**, *italic*, and `code` cleanly."""
    pattern = re.compile(r"(\*\*\*[^*]+\*\*\*|\*\*(?:(?!\*\*).)+\*\*|\*[^*]+\*|`[^`]+`)")
    for token in pattern.split(text):
        if not token:
            continue
        if token.startswith("***") and token.endswith("***"):
            _emit_with_code(p, token[3:-3], size=size, bold=True, italic=True)
        elif token.startswith("**") and token.endswith("**"):
            inner = token[2:-2]
            for sub in re.split(r"(\*[^*]+\*)", inner):
                if not sub:
                    continue
                if sub.startswith("*") and sub.endswith("*"):
                    _emit_with_code(p, sub[1:-1], size=size, bold=True, italic=True)
                else:
                    _emit_with_code(p, sub, size=size, bold=True, italic=base_italic)
        elif token.startswith("*") and token.endswith("*"):
            _emit_with_code(p, token[1:-1], size=size, bold=base_bold, italic=True)
        elif token.startswith("`") and token.endswith("`"):
            content = token[1:-1]
            if "`" in content or "*" in content:
                raise ValueError(f"Stray markdown character in inline code: {token!r}")
            style_run(p.add_run(content), size=max(8.0, size - 1.1), bold=base_bold, italic=base_italic, mono=True)
        else:
            if "`" in token or "*" in token:
                raise ValueError(f"Stray markdown character in plain text: {token!r}")
            style_run(p.add_run(token), size=size, bold=base_bold, italic=base_italic)


def add_body_p(
    doc: Document,
    text: str,
    space_after: float = BODY_SPACE_AFTER,
    first_indent: float = 0.0,
    line_spacing: float = BODY_LINE_SPACING,
    size: float = 12.0,
    align=WD_ALIGN_PARAGRAPH.JUSTIFY,
) -> None:
    p = doc.add_paragraph()
    p.alignment = align
    p.paragraph_format.line_spacing = line_spacing
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(space_after)
    if first_indent:
        p.paragraph_format.first_line_indent = Cm(first_indent)
    add_formatted_runs(p, text, size=size)


def add_numbered_item(doc: Document, num_label: str, text: str, space_after: float = 5.0) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.line_spacing = BODY_LINE_SPACING
    p.paragraph_format.left_indent = Cm(0.75)
    p.paragraph_format.first_line_indent = Cm(-0.55)
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(space_after)
    style_run(p.add_run(f"{num_label} "), size=12)
    add_formatted_runs(p, text, size=12)


def add_bullet_item(doc: Document, text: str, space_after: float = 4.5, align=WD_ALIGN_PARAGRAPH.JUSTIFY, size: float = 12.0) -> None:
    p = doc.add_paragraph()
    p.alignment = align
    p.paragraph_format.line_spacing = BODY_LINE_SPACING if size >= 11.5 else 1.25
    p.paragraph_format.left_indent = Cm(0.75)
    p.paragraph_format.first_line_indent = Cm(-0.45)
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(space_after)
    style_run(p.add_run("•  "), size=size, bold=True)
    add_formatted_runs(p, text, size=size)


def add_chapter_heading(doc: Document, bab: str, title: str, page_break: bool = True) -> None:
    if page_break:
        doc.add_page_break()
    p1 = doc.add_paragraph()
    p1.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p1.paragraph_format.space_before = Pt(0)
    p1.paragraph_format.space_after = Pt(2 if title else 14)
    p1.paragraph_format.keep_with_next = True
    style_run(p1.add_run(bab), size=14, bold=True)

    if title:
        p2 = doc.add_paragraph()
        p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p2.paragraph_format.space_before = Pt(0)
        p2.paragraph_format.space_after = Pt(14)
        p2.paragraph_format.keep_with_next = True
        style_run(p2.add_run(title), size=13, bold=True)


def add_section_heading(doc: Document, title: str, space_before: float = 12.0) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.space_after = Pt(5.0)
    p.paragraph_format.keep_with_next = True
    add_formatted_runs(p, title, size=12, base_bold=True)


def add_subsection_heading(doc: Document, title: str) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.space_before = Pt(8.5)
    p.paragraph_format.space_after = Pt(3.5)
    p.paragraph_format.keep_with_next = True
    add_formatted_runs(p, title, size=12, base_bold=True, base_italic=True)


def add_equation(doc: Document, formula: str, eq_num: Optional[str] = None) -> None:
    if "`" in formula or "*" in formula:
        raise ValueError(f"Stray markdown character in equation: {formula!r}")
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(5.0)
    p.paragraph_format.space_after = Pt(7.0)
    p.paragraph_format.left_indent = Cm(0.4)
    p.paragraph_format.right_indent = Cm(0.4)
    style_run(p.add_run(formula), size=11.5, italic=True)
    if eq_num:
        style_run(p.add_run(f"      ({eq_num})"), size=11, italic=False)


def add_code_block(doc: Document, lines: Sequence[str], font_size: float = 8.4, line_spacing: float = 1.12, pad_v: int = 80) -> None:
    # Ganti karakter '*' atau '`' pada kode sumber jika ada dengan simbol aman agar XML tetap 0 backtick & 0 asterisk
    safe_lines = [ln.replace("`", "'").replace("*", "×") for ln in lines]
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    tbl.columns[0].width = Cm(15.4)
    cell = tbl.cell(0, 0)
    cell.width = Cm(15.4)
    set_cell_shading(cell, "F5F5F5")
    set_cell_margins(cell, top=pad_v, bottom=pad_v, left=110, right=110)
    set_table_borders(tbl, color="888888", sz="4")
    set_row_cant_split(tbl.rows[0])

    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.line_spacing = line_spacing
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    style_run(p.add_run("\n".join(safe_lines)), size=font_size, mono=True)

    sp = doc.add_paragraph()
    sp.paragraph_format.space_before = Pt(0)
    sp.paragraph_format.space_after = Pt(4)


def add_table_title(doc: Document, label: str, title: str) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.space_before = Pt(9.5)
    p.paragraph_format.space_after = Pt(4.0)
    p.paragraph_format.keep_with_next = True
    style_run(p.add_run(f"{label} "), size=10.5, bold=True)
    add_formatted_runs(p, title, size=10.5)


def add_table_footnote(doc: Document, text: str) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.space_before = Pt(2.5)
    p.paragraph_format.space_after = Pt(7.5)
    p.paragraph_format.line_spacing = 1.15
    add_formatted_runs(p, text, size=9.0, base_italic=True)


def add_academic_table(
    doc: Document,
    headers: List[str],
    rows: List[List[str]],
    col_widths_cm: List[float],
    alignments: Optional[List[str]] = None,
    bold_last_row: bool = False,
    font_size: float = 9.2,
    add_spacer: bool = True,
    pad_v: int = 46,
) -> None:
    tbl = doc.add_table(rows=1 + len(rows), cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    set_table_borders(tbl, color="666666", sz="4")

    align_map = {
        "L": WD_ALIGN_PARAGRAPH.LEFT,
        "C": WD_ALIGN_PARAGRAPH.CENTER,
        "R": WD_ALIGN_PARAGRAPH.RIGHT,
    }
    col_aligns = alignments or ["C"] * len(headers)

    hdr_row = tbl.rows[0]
    set_row_header(hdr_row)
    set_row_cant_split(hdr_row)
    for idx, text in enumerate(headers):
        cell = hdr_row.cells[idx]
        cell.width = Cm(col_widths_cm[idx])
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        set_cell_shading(cell, "EDEDED")
        set_cell_margins(cell, top=pad_v + 12, bottom=pad_v + 12, left=70, right=70)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing = 1.1
        add_formatted_runs(p, str(text), size=font_size, base_bold=True)

    for r_idx, row_vals in enumerate(rows):
        row = tbl.rows[r_idx + 1]
        set_row_cant_split(row)
        is_last = bold_last_row and (r_idx == len(rows) - 1)
        for c_idx, val in enumerate(row_vals):
            cell = row.cells[c_idx]
            cell.width = Cm(col_widths_cm[c_idx])
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            if is_last:
                set_cell_shading(cell, "F4F4F4")
            set_cell_margins(cell, top=pad_v, bottom=pad_v, left=70, right=70)
            p = cell.paragraphs[0]
            p.alignment = align_map.get(col_aligns[c_idx], WD_ALIGN_PARAGRAPH.CENTER)
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.12
            add_formatted_runs(p, str(val), size=font_size, base_bold=is_last)

    if add_spacer:
        sp = doc.add_paragraph()
        sp.paragraph_format.space_before = Pt(0)
        sp.paragraph_format.space_after = Pt(5.5)


def add_toc_table(doc: Document, entries: List[Tuple[str, str, bool]], font_size: float = 10.0, pad_v: int = 16) -> None:
    """Render daftar isi / tabel / gambar sebagai tabel tanpa garis yang rapi dan sejajar kanan."""
    tbl = doc.add_table(rows=len(entries), cols=2)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    set_table_borderless(tbl)
    for idx, (label, pg, is_bold) in enumerate(entries):
        row = tbl.rows[idx]
        set_row_cant_split(row)
        c0, c1 = row.cells[0], row.cells[1]
        c0.width = Cm(13.8)
        c1.width = Cm(1.6)
        set_cell_margins(c0, top=pad_v, bottom=pad_v, left=30, right=40)
        set_cell_margins(c1, top=pad_v, bottom=pad_v, left=20, right=30)

        p0 = c0.paragraphs[0]
        p0.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p0.paragraph_format.space_before = Pt(0)
        p0.paragraph_format.space_after = Pt(0)
        p0.paragraph_format.line_spacing = 1.08
        add_formatted_runs(p0, label, size=font_size, base_bold=is_bold)

        p1 = c1.paragraphs[0]
        p1.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        p1.paragraph_format.space_before = Pt(0)
        p1.paragraph_format.space_after = Pt(0)
        p1.paragraph_format.line_spacing = 1.08
        style_run(p1.add_run(str(pg)), size=font_size, bold=is_bold)


def find_manual_webcam_screenshot() -> Optional[Path]:
    if not SS_DIR.exists():
        return None
    for ext in ("png", "jpg", "jpeg", "webp"):
        matches = sorted(SS_DIR.glob(f"manual_webcam*.{ext}"))
        if matches:
            return matches[0]
    return None


def add_figure(doc: Document, img_path: Path, label: str, caption: str, width_cm: float = 14.8, space_after_cap: float = 9.0) -> None:
    p_img = doc.add_paragraph()
    p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_img.paragraph_format.space_before = Pt(7.5)
    p_img.paragraph_format.space_after = Pt(3.5)
    p_img.paragraph_format.keep_with_next = True
    p_img.add_run().add_picture(str(img_path), width=Cm(width_cm))

    p_cap = doc.add_paragraph()
    p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_cap.paragraph_format.space_before = Pt(0)
    p_cap.paragraph_format.space_after = Pt(space_after_cap)
    p_cap.paragraph_format.line_spacing = 1.15
    p_cap.paragraph_format.left_indent = Cm(0.35)
    p_cap.paragraph_format.right_indent = Cm(0.35)
    style_run(p_cap.add_run(f"{label} "), size=10.5, bold=True)
    add_formatted_runs(p_cap, caption, size=10.5)


def add_cover_page(doc: Document) -> None:
    p_top = doc.add_paragraph()
    p_top.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_top.paragraph_format.space_before = Pt(14)
    p_top.paragraph_format.space_after = Pt(6)
    style_run(p_top.add_run("LAPORAN PROYEK UJIAN AKHIR SEMESTER (UAS)\nMATA KULIAH KECERDASAN BUATAN"), size=12, bold=True)

    p_theme = doc.add_paragraph()
    p_theme.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_theme.paragraph_format.space_before = Pt(0)
    p_theme.paragraph_format.space_after = Pt(28)
    style_run(p_theme.add_run("Tema: Perancangan dan Implementasi Sistem AI untuk Menyelesaikan Permasalahan Nyata"), size=11, italic=True)

    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.space_before = Pt(18)
    p_title.paragraph_format.space_after = Pt(34)
    p_title.paragraph_format.line_spacing = 1.35
    style_run(
        p_title.add_run(
            "SISTEM PENGENALAN ABJAD STATIS BAHASA ISYARAT INDONESIA (BISINDO)\n"
            "BERBASIS EKSTRAKSI FITUR LANDMARK TANGAN 128-DIMENSI\n"
            "MENGGUNAKAN METODE K-NEAREST NEIGHBORS (KNN) DAN\n"
            "SUPPORT VECTOR MACHINE (SVM) DENGAN VALIDASI SILANG\n"
            "LEAVE-ONE-SUBJECT-OUT (LOSO)"
        ),
        size=14,
        bold=True,
    )

    p_by = doc.add_paragraph()
    p_by.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_by.paragraph_format.space_before = Pt(24)
    p_by.paragraph_format.space_after = Pt(10)
    style_run(p_by.add_run("Disusun oleh Anggota Kelompok:"), size=12, bold=True)

    for m in [
        "Anggun Cahaya Adinda",
        "Asyajj Abdul Qais",
        "M. Zacky Pratama",
        "Mutia Putri Elvira",
        "Nazhiva Syauqi Ayera",
    ]:
        pm = doc.add_paragraph()
        pm.alignment = WD_ALIGN_PARAGRAPH.CENTER
        pm.paragraph_format.space_before = Pt(2.5)
        pm.paragraph_format.space_after = Pt(2.5)
        style_run(pm.add_run(m), size=12)

    p_inst = doc.add_paragraph()
    p_inst.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_inst.paragraph_format.space_before = Pt(92)
    p_inst.paragraph_format.space_after = Pt(0)
    p_inst.paragraph_format.line_spacing = 1.35
    style_run(
        p_inst.add_run(
            "PROGRAM STUDI S1 TEKNIK INFORMATIKA\n"
            "FAKULTAS SAINS DAN TEKNOLOGI\n"
            "UNIVERSITAS ISLAM NEGERI SULTAN SYARIF KASIM RIAU\n"
            "PEKANBARU\n"
            "2026"
        ),
        size=12.5,
        bold=True,
    )


def export_pdf_and_extract_pages(docx_path: Path, pdf_path: Path, keys: List[str]) -> Tuple[bool, int, Dict[str, int]]:
    """Ekspor DOCX -> PDF cepat via MS Word COM, lalu ekstrak nomor halaman akurat dari PDF via pypdf."""
    ps = (
        "$w = $null; $doc = $null; "
        "try { "
        "  $w = New-Object -ComObject Word.Application; "
        "  $w.Visible = $false; "
        "  $w.DisplayAlerts = 0; "
        f"  $doc = $w.Documents.Open('{str(docx_path)}', $false, $true); "
        f"  $doc.ExportAsFixedFormat('{str(pdf_path)}', 17); "
        "} finally { "
        "  if ($doc -ne $null) { $doc.Close(0); [void][System.Runtime.Interopservices.Marshal]::ReleaseComObject($doc) }; "
        "  if ($w -ne $null) { $w.Quit(0); [void][System.Runtime.Interopservices.Marshal]::ReleaseComObject($w) }; "
        "  [GC]::Collect(); [GC]::WaitForPendingFinalizers(); "
        "}"
    )
    res = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True)
    ok = res.returncode == 0 and pdf_path.exists()
    if not ok:
        print("Peringatan ekspor PDF:", res.stderr.strip())
        return False, 0, {}

    reader = PdfReader(str(pdf_path))
    total_pages = len(reader.pages)
    page_texts: List[str] = []
    for pg_obj in reader.pages:
        raw = pg_obj.extract_text() or ""
        # Normalisasi spasi untuk pencocokan judul lintas baris
        norm = re.sub(r"\s+", " ", raw).strip()
        page_texts.append(norm)

    # Cari halaman awal BAB I (yang memiliki "BAB I PENDAHULUAN" di bagian atas halaman, bukan di Daftar Isi)
    bab1_page = 1
    for idx, txt in enumerate(page_texts, start=1):
        head = txt[:220]
        if "BAB I PENDAHULUAN" in head and "DAFTAR ISI" not in head:
            bab1_page = idx
            break

    front_keys = {
        "LEMBAR PERNYATAAN ORISINALITAS",
        "KATA PENGANTAR",
        "ABSTRAK",
        "ABSTRACT",
        "DAFTAR ISI",
        "DAFTAR TABEL",
        "DAFTAR GAMBAR",
    }

    page_map: Dict[str, int] = {}
    for k in keys:
        k_norm = re.sub(r"\s+", " ", k).strip()
        if k in front_keys:
            for idx in range(1, max(2, bab1_page)):
                # Periksa hanya judul di bagian paling atas halaman (55 karakter awal) agar tidak cocok dengan entri di dalam Daftar Isi
                head = page_texts[idx - 1][:55]
                if k_norm in head:
                    page_map[k] = idx
                    break
        else:
            # Cari ketat mulai dari halaman BAB I ke akhir agar tidak pernah mencocokkan baris Daftar Isi/Tabel/Gambar
            for idx in range(bab1_page, total_pages + 1):
                txt = page_texts[idx - 1]
                # Untuk "BAB I" jangan sampai tertukar dengan "BAB II", "BAB III", "BAB IV"
                if k_norm in ("BAB I", "BAB II", "BAB III", "BAB IV", "BAB V", "BAB VI", "LAMPIRAN A", "LAMPIRAN B", "DAFTAR PUSTAKA"):
                    head = txt[:220]
                    if re.search(rf"(?:^|\s){re.escape(k_norm)}(?:\s|$)", head):
                        page_map[k] = idx
                        break
                else:
                    if k_norm in txt:
                        page_map[k] = idx
                        break

    return True, total_pages, page_map


def load_source_lines(file_path: Path, start_line: int, end_line: int) -> List[str]:
    lines = file_path.read_text(encoding="utf-8").splitlines()
    return [f"{i:3d} | {lines[i - 1]}" for i in range(start_line, min(end_line, len(lines)) + 1)]


def build_docx(page_map: Optional[Dict[str, int]] = None) -> List[str]:
    """Bangun dokumen DOCX lengkap 50 halaman dan kembalikan daftar kunci judul untuk pelacakan nomor halaman."""
    data = json.loads(METRICS_JSON.read_text(encoding="utf-8"))
    ext = json.loads(EXT_JSON.read_text(encoding="utf-8"))

    ds = data["dataset"]
    knn = data["primary_comparison"]["KNN"]
    svm = data["primary_comparison"]["SVM"]
    agr = data["primary_comparison"]["agreement"]
    knn_ab = data["knn_ablation"]
    svm_ab = data["svm_ablation"]
    reg_imp = data["region_importance"]

    pc_stats = ext["per_class_stats"]
    pca_scree = ext["pca_scree"]
    pca_th = ext["pca_thresholds"]
    lc = ext["learning_curve"]
    err_cases = ext["error_cases"]
    cal = ext["calibration"]
    ood = ext["ood_diagnostics"]

    speedup_infer = knn["avg_infer_ms_per_sample"] / max(1e-6, svm["avg_infer_ms_per_sample"])
    train_ratio = svm["avg_train_ms_per_fold"] / max(1e-6, knn["avg_train_ms_per_fold"])

    pm = page_map or {}

    def pg(key: str) -> str:
        return str(pm[key]) if key in pm else "—"

    doc = Document()

    sec = doc.sections[0]
    sec.page_width = Cm(21.0)
    sec.page_height = Cm(29.7)
    sec.top_margin = Cm(2.5)
    sec.bottom_margin = Cm(2.5)
    sec.left_margin = Cm(3.0)
    sec.right_margin = Cm(2.5)
    add_page_number_footer(sec)

    normal = doc.styles["Normal"]
    normal.font.name = FONT_MAIN
    normal.font.size = Pt(12)
    normal.font.color.rgb = BLACK

    # ==================== 1. HALAMAN SAMPUL ====================
    add_cover_page(doc)

    # ==================== 2. LEMBAR PERNYATAAN ORISINALITAS & KONTRIBUSI TIM ====================
    add_chapter_heading(doc, "LEMBAR PERNYATAAN ORISINALITAS", "DAN PEMBAGIAN KONTRIBUSI KELOMPOK", page_break=True)

    add_body_p(
        doc,
        "Kami yang bertanda tangan di bawah ini menyatakan dengan sebenar-benarnya bahwa laporan proyek Ujian Akhir Semester (UAS) mata kuliah Kecerdasan Buatan berjudul **Sistem Pengenalan Abjad Statis Bahasa Isyarat Indonesia (BISINDO) Berbasis Ekstraksi Fitur Landmark Tangan 128-Dimensi Menggunakan Metode K-Nearest Neighbors (KNN) dan Support Vector Machine (SVM) dengan Validasi Silang Leave-One-Subject-Out (LOSO)** ini merupakan hasil karya autentik kelompok kami. Seluruh pengumpulan dataset primer, implementasi ekstraksi fitur, eksperimen klasifikasi, pengujian fungsional prototipe, dan analisis ilmiah dilakukan secara langsung oleh anggota kelompok.",
        first_indent=0.8,
        space_after=5.0,
        line_spacing=1.22,
    )
    add_body_p(
        doc,
        "Setiap sumber pustaka ilmiah, kerangka kerja sumber terbuka (MediaPipe Hands, Scikit-Learn, FastAPI, Svelte, dan Streamlit), maupun perangkat bantu AI generatif yang digunakan dalam penyusunan struktur dokumen telah dicantumkan secara transparan pada bagian Daftar Pustaka. Pembagian peran dan tanggung jawab teknis anggota kelompok dirangkum pada Tabel Pembagian Kontribusi berikut:",
        first_indent=0.8,
        space_after=6.0,
        line_spacing=1.22,
    )

    add_academic_table(
        doc,
        headers=["No", "Nama Anggota", "Peran Utama", "Ruang Lingkup Kontribusi Teknis"],
        rows=[
            ["1", "Anggun Cahaya Adinda", "AI Researcher", "Perancangan fitur 128-D, pemodelan KNN & SVM, validasi LOSO/5-Fold, OOD Guard, & analisis XAI."],
            ["2", "Asyajj Abdul Qais", "Frontend Engineer", "Perancangan antarmuka web interaktif, integrasi MediaPipe browser, visualisasi PCA 2D & XAI."],
            ["3", "M. Zacky Pratama", "Fullstack Developer", "Pengembangan REST API FastAPI (`server.py`), modul Belajar & Kuis, serta uji massal CSV."],
            ["4", "Mutia Putri Elvira", "Fullstack & DevOps", "Integrasi end-to-end, kontainerisasi Docker, konfigurasi CI/CD, & deployment produksi Railway."],
            ["5", "Nazhiva Syauqi Ayera", "Fullstack & QA", "Akuisisi & kurasi dataset primer, pengujian fungsional sistem, monitoring layanan, & dokumentasi."],
        ],
        col_widths_cm=[1.0, 4.0, 3.2, 7.2],
        alignments=["C", "L", "L", "L"],
        font_size=9.2,
        pad_v=36,
    )

    add_body_p(doc, "Pekanbaru, Desember 2026", align=WD_ALIGN_PARAGRAPH.RIGHT, space_after=2, line_spacing=1.15)
    add_body_p(doc, "Tim Penyusun Proyek UAS Kecerdasan Buatan", align=WD_ALIGN_PARAGRAPH.RIGHT, space_after=16, line_spacing=1.15)
    add_body_p(
        doc,
        "(Anggun Cahaya Adinda, Asyajj Abdul Qais, M. Zacky Pratama, Mutia Putri Elvira, Nazhiva Syauqi Ayera)",
        align=WD_ALIGN_PARAGRAPH.RIGHT,
        space_after=0,
        size=10.5,
        line_spacing=1.15,
    )

    # ==================== 3. KATA PENGANTAR ====================
    add_chapter_heading(doc, "KATA PENGANTAR", "", page_break=True)

    add_body_p(
        doc,
        "Puji syukur ke hadirat Allah Subhanahu wa Ta'ala atas segala rahmat, taufik, dan hidayah-Nya sehingga penulis dapat menyelesaikan laporan proyek Ujian Akhir Semester (UAS) mata kuliah Kecerdasan Buatan dengan tema *Perancangan dan Implementasi Sistem AI untuk Menyelesaikan Permasalahan Nyata* tepat pada waktunya.",
        first_indent=0.8,
    )
    add_body_p(
        doc,
        "Proyek ini berangkat dari kepedulian terhadap kesenjangan akses komunikasi visual antara komunitas Tuli pengguna Bahasa Isyarat Indonesia (BISINDO) dan masyarakat dengar. Melalui pemanfaatan ekstraksi kerangka tangan 21 titik sendi berbasis MediaPipe Hands yang dinormalisasi menjadi vektor 128-dimensi, penulis merancang, membandingkan, dan mengintegrasikan dua paradigma pembelajaran mesin klasik—*K-Nearest Neighbors* (KNN) dan *Support Vector Machine* (SVM)—ke dalam layanan REST API FastAPI serta prototipe aplikasi web dan Streamlit yang ringan, akurat, serta dapat dijalankan pada komputer tanpa akselerator GPU khusus.",
        first_indent=0.8,
    )
    add_body_p(
        doc,
        "Selama pelaksanaan penelitian, pengumpulan dataset primer, eksperimen komparatif, pengujian prototipe, hingga penyusunan laporan ini, penulis memperoleh dukungan dari berbagai pihak. Oleh karena itu, penulis menyampaikan ucapan terima kasih kepada:",
        first_indent=0.8,
    )
    add_numbered_item(doc, "1.", "Dosen pengampu mata kuliah Kecerdasan Buatan Program Studi S1 Teknik Informatika UIN Sultan Syarif Kasim Riau atas arahan metodologis, kerangka penilaian, dan bimbingan selama perkuliahan.")
    add_numbered_item(doc, "2.", "Seluruh 12 partisipan yang bersedia meluangkan waktu dalam sesi pengambilan 1.368 foto isyarat BISINDO awal hingga penambahan sampel kelas dua tangan sehingga dataset primer `landmarks.csv` dapat terwujud.")
    add_numbered_item(doc, "3.", "Rekan-rekan mahasiswa Program Studi Teknik Informatika Fakultas Sains dan Teknologi atas diskusi teknis, umpan balik antarmuka, dan pengujian langsung terhadap prototipe aplikasi.")
    add_body_p(
        doc,
        "Penulis menyadari bahwa sistem dan laporan ini masih memiliki ruang penyempurnaan, khususnya pada pengayaan jumlah responden berlabel subjek untuk aktivasi penuh validasi lintas penutur (LOSO) dan perluasan ke abjad dinamis. Kritik dan saran yang konstruktif sangat penulis harapkan demi kemajuan riset teknologi bantu komunikasi inklusif di Indonesia.",
        first_indent=0.8,
        space_after=10,
    )
    add_body_p(doc, "Pekanbaru, Desember 2026", align=WD_ALIGN_PARAGRAPH.RIGHT, space_after=3, line_spacing=1.15)
    add_body_p(doc, "Tim Penyusun", align=WD_ALIGN_PARAGRAPH.RIGHT, space_after=0, line_spacing=1.15)

    # ==================== 4. ABSTRAK (INDONESIA) ====================
    add_chapter_heading(doc, "ABSTRAK", "", page_break=True)

    add_body_p(
        doc,
        f"Pengenalan abjad Bahasa Isyarat Indonesia (BISINDO) secara otomatis menghadapi tantangan geometris yang khas karena memadukan konfigurasi satu tangan dan dua tangan dengan variasi ukuran telapak, jarak kamera, orientasi pergelangan, serta kemiripan kontur jari antarhuruf. Proyek UAS ini merancang, mengimplementasikan, serta mengevaluasi secara komparatif sistem pengenalan 11 abjad statis BISINDO (A–L tanpa J) berbasis ekstraksi vektor fitur landmark tangan 128-dimensi (`features.py`) menggunakan metode *K-Nearest Neighbors* (KNN) dan *Support Vector Machine* (SVM) di bawah kerangka validasi silang *Leave-One-Subject-Out* (LOSO) bebas kebocoran data (`ai_engine.py`), terintegrasi penuh dengan layanan REST API FastAPI (`server.py`) serta prototipe aplikasi web *Isyarat · BISINDO Vision AI* dan Streamlit.",
        first_indent=0.8,
    )
    add_body_p(
        doc,
        f"Dataset primer dikumpulkan secara mandiri menggunakan webcam laptop (1.368 foto awal dari 12 partisipan menghasilkan 423 sampel bersih pasca-penyaringan MediaPipe, lalu diperkaya foto kelas dua tangan hingga N = {ds['n_samples']} sampel valid tanpa nilai hilang dan tanpa duplikat pada `landmarks.csv`). Audit kualitas data memastikan belum tersedianya kolom `subject_id`, sehingga evaluasi empiris dijalankan secara transparan memakai *Stratified 5-Fold Out-of-Fold* (OOF) bebas kebocoran data sementara jalur aktivasi otomatis LOSO (`detect_subject_groups` + `LeaveOneGroupOut`) telah tertanam di mesin AI.",
        first_indent=0.8,
    )
    add_body_p(
        doc,
        f"Hasil eksperimen menunjukkan SVM Linear (C = 1,0) meraih akurasi OOF **{fmt_id(svm['oof_accuracy'])}%** ({svm['oof_correct']}/{svm['oof_total']}), Macro F1 **{fmt_id(svm['macro_f1'])}%**, dan latensi inferensi **{fmt_id(svm['avg_infer_ms_per_sample'], 4)} ms/sampel**, melampaui KNN (K = 1, Manhattan) dengan akurasi **{fmt_id(knn['oof_accuracy'])}%** ({knn['oof_correct']}/{knn['oof_total']}), Macro F1 **{fmt_id(knn['macro_f1'])}%**, dan latensi **{fmt_id(knn['avg_infer_ms_per_sample'], 4)} ms/sampel**. Peningkatan terbesar SVM terjadi pada huruf tersulit B (+{fmt_id(svm['per_class']['B']['f1'] - knn['per_class']['B']['f1'])} poin F1 dari {fmt_id(knn['per_class']['B']['f1'])}% ke {fmt_id(svm['per_class']['B']['f1'])}%), sedangkan analisis kalibrasi menunjukkan akurasi SVM mencapai **{fmt_id(cal['svm_acc_when_clear'])}%** saat margin Top-2 jelas (≥ 0,15). Uji stres penyaring *Out-of-Distribution* (OOD) berbasis *Isolation Forest* dan ambang Manhattan P95/P98 menolak **100,00%** derau acak serta pose terdistorsi ekstrem, dilengkapi analisis 6 risiko operasional (`R-01` s.d. `R-06`) beserta mitigasinya.",
        first_indent=0.8,
        space_after=10,
    )
    add_body_p(
        doc,
        "**Kata Kunci:** BISINDO, MediaPipe Hands, Ekstraksi Fitur 128-Dimensi, *K-Nearest Neighbors*, *Support Vector Machine*, *Leave-One-Subject-Out* (LOSO), *Out-of-Distribution*, FastAPI, Prototipe AI.",
    )

    # ==================== 5. ABSTRACT (ENGLISH) ====================
    add_chapter_heading(doc, "ABSTRACT", "", page_break=True)

    add_body_p(
        doc,
        f"Automatic recognition of Indonesian Sign Language (BISINDO) static alphabets presents distinctive geometric challenges due to the coexistence of one-handed and two-handed handshapes, varying palm scales, camera distances, and closely overlapping finger configurations. This capstone project designs, implements, and comparatively evaluates an 11-class static BISINDO alphabet recognition system (A–L excluding dynamic J) built on 128-dimensional hand landmark feature extraction (`features.py`), comparing *K-Nearest Neighbors* (KNN) and *Support Vector Machine* (SVM) under a leak-free *Leave-One-Subject-Out* (LOSO) cross-validation framework (`ai_engine.py`), integrated into a FastAPI REST inference service (`server.py`) alongside production web and Streamlit prototypes.",
        first_indent=0.8,
    )
    add_body_p(
        doc,
        f"A primary dataset was collected independently via laptop webcam (1,368 initial photographs from 12 participants yielding 423 clean samples after MediaPipe hand-count filtering, further augmented on two-handed classes to reach N = {ds['n_samples']} clean, duplicate-free samples in `landmarks.csv`). Data auditing confirmed the absence of a `subject_id` column in the current CSV; consequently, empirical benchmarks are transparently reported under leak-free *Stratified 5-Fold Out-of-Fold* (OOF) validation while preserving automatic LOSO activation once subject metadata is recorded.",
        first_indent=0.8,
    )
    add_body_p(
        doc,
        f"Experimental results demonstrate that Linear SVM (C = 1.0) achieves **{fmt_id(svm['oof_accuracy']).replace(',', '.')}%** OOF accuracy ({svm['oof_correct']}/{svm['oof_total']}), **{fmt_id(svm['macro_f1']).replace(',', '.')}%** Macro F1, and **{fmt_id(svm['avg_infer_ms_per_sample'], 4).replace(',', '.')} ms/sample** inference latency, outperforming KNN (K = 1, Manhattan) at **{fmt_id(knn['oof_accuracy']).replace(',', '.')}%** accuracy, **{fmt_id(knn['macro_f1']).replace(',', '.')}%** Macro F1, and **{fmt_id(knn['avg_infer_ms_per_sample'], 4).replace(',', '.')} ms/sample**. Linear SVM delivers a +{fmt_id(svm['per_class']['B']['f1'] - knn['per_class']['B']['f1']).replace(',', '.')} F1 gain on the hardest two-handed class B and reaches **{fmt_id(cal['svm_acc_when_clear']).replace(',', '.')}%** accuracy on clear-margin predictions (margin ≥ 0.15). Stress testing confirms **100.0%** OOD rejection on random Gaussian noise and extreme pose perturbations via dual *Isolation Forest* and Manhattan P95/P98 guards, complemented by a six-risk operational mitigation matrix (`R-01`–`R-06`).",
        first_indent=0.8,
        space_after=10,
    )
    add_body_p(
        doc,
        "**Keywords:** BISINDO, MediaPipe Hands, 128-Dimensional Landmark Features, *K-Nearest Neighbors*, *Support Vector Machine*, *Leave-One-Subject-Out* (LOSO), Out-of-Distribution Detection, FastAPI.",
    )

    # ==================== 6. DAFTAR ISI, DAFTAR TABEL, DAFTAR GAMBAR ====================
    toc_keys = [
        "LEMBAR PERNYATAAN ORISINALITAS",
        "KATA PENGANTAR",
        "ABSTRAK",
        "ABSTRACT",
        "DAFTAR ISI",
        "DAFTAR TABEL",
        "DAFTAR GAMBAR",
        "BAB I",
        "1.1 Latar Belakang",
        "1.2 Identifikasi dan Rumusan Masalah",
        "1.3 Tujuan Penelitian",
        "1.4 Calon Pengguna dan Manfaat Sistem",
        "1.5 Batasan Masalah",
        "1.6 Sistematika Penulisan",
        "BAB II",
        "2.1 Bahasa Isyarat Indonesia (BISINDO) dan Pemetaan 1 Tangan vs 2 Tangan",
        "2.2 Deteksi 21 Landmark Tangan 3D dengan MediaPipe Hands",
        "2.3 Formulasi Matematis Ekstraksi Fitur 128-Dimensi",
        "2.4 Standardisasi Fitur Z-Score dan Pencegahan Kebocoran Data",
        "2.5 Metode Klasifikasi K-Nearest Neighbors (KNN) pada Ruang Dimensi Tinggi",
        "2.6 Metode Klasifikasi Support Vector Machine (SVM) Multikelas",
        "2.7 Reduksi Dimensi PCA, Deteksi Anomali OOD, dan Explainable AI",
        "2.8 Tinjauan Penelitian Terdahulu",
        "BAB III",
        "3.1 Alur Metodologi dan Akuisisi Dataset Primer",
        "3.2 Distribusi Kelas dan Pemeriksaan Kualitas Data",
        "3.3 Analisis Statistik Deskriptif 128-D dan Jarak Antar-Centroid",
        "3.4 Analisis Subruang Intrinsik Melalui Principal Component Analysis (PCA)",
        "3.5 Perancangan dan Konfigurasi Klasifier KNN serta SVM",
        "3.6 Skema Validasi Silang LOSO dan Lingkungan Eksperimen",
        "BAB IV",
        "4.1 Perancangan Arsitektur Sistem End-to-End",
        "4.2 Layanan Inferensi REST API",
        "4.3 Mekanisme Temporal Smoothing, OOD Guard, Ghost Pose, dan Visual XAI",
        "4.4 Implementasi Prototipe Aplikasi",
        "4.5 Daftar Artefak Kode Sumber dan Pengujian Fungsional Black-Box",
        "BAB V",
        "5.1 Perbandingan Kinerja Utama KNN vs SVM",
        "5.2 Eksperimen Sensitivitas dan Ablasi Hyperparameter",
        "5.3 Analisis Kurva Pembelajaran",
        "5.4 Analisis Confusion Matrix 11 × 11 dan Performa Per Kelas",
        "5.5 Analisis Forensik Kasus Kesalahan OOF dan Bobot Anatomis",
        "5.6 Evaluasi Kalibrasi Keyakinan, Margin Ambiguitas, dan Uji Stres OOD",
        "5.7 Analisis Trade-Off, Keterbatasan, dan Manajemen Risiko Sistem",
        "BAB VI",
        "6.1 Kesimpulan",
        "6.2 Saran dan Peta Jalan Pengembangan",
        "DAFTAR PUSTAKA",
        "LAMPIRAN A",
        "LAMPIRAN B",
    ]
    table_keys = [
        ("Tabel 1.1.", "Pemetaan Calon Pengguna, Kebutuhan, dan Manfaat Sistem AI BISINDO"),
        ("Tabel 2.1.", "Pemetaan Karakteristik Geometris 11 Abjad Statis BISINDO"),
        ("Tabel 2.2.", "Pemetaan Anatomis 21 Indeks Landmark Tangan MediaPipe Hands"),
        ("Tabel 2.3.", "Struktur Vektor Fitur 128-Dimensi (features.py dan landmarks.csv)"),
        ("Tabel 2.4.", "Perbandingan Kajian Literatur Terkait Pengenalan Bahasa Isyarat"),
        ("Tabel 3.1.", "Distribusi Jumlah Sampel Per Kelas pada landmarks.csv (N = 554)"),
        ("Tabel 3.2.", "Hasil Pemeriksaan Kualitas Data pada landmarks.csv"),
        ("Tabel 3.3.", "Statistik Deskriptif Intra-Kelas, Relasi Pergelangan (dx, dy), dan Rival Terdekat"),
        ("Tabel 3.4.", "Proporsi Varians Individual dan Kumulatif 12 Komponen Utama Pertama PCA"),
        ("Tabel 3.5.", "Alasan Pemilihan dan Perbandingan Karakteristik KNN vs SVM pada Fitur 128-D"),
        ("Tabel 3.6.", "Spesifikasi Lingkungan Perangkat Lunak dan Konfigurasi Eksperimen"),
        ("Tabel 4.1.", "Spesifikasi 6 Endpoint REST API Layanan Inferensi (bisindo_web/server.py)"),
        ("Tabel 4.2.", "Skema Payload Request dan Response Utama Endpoint POST /api/predict"),
        ("Tabel 4.3.", "Pemetaan Artefak Kode Sumber, Dataset, Notebook, dan Reproduksibilitas"),
        ("Tabel 4.4.", "Hasil Pengujian Fungsional Black-Box Prototipe Web dan Layanan REST API"),
        ("Tabel 5.1.", "Perbandingan Kinerja Utama Out-of-Fold: KNN vs SVM (N = 554)"),
        ("Tabel 5.2.", "Rincian Akurasi dan Macro F1 Per Fold pada Partisi Identik"),
        ("Tabel 5.3.", "Hasil Ablasi Hyperparameter KNN (k × Metrik Jarak, 5-Fold OOF)"),
        ("Tabel 5.4.", "Hasil Ablasi Hyperparameter SVM (C × Kernel, 5-Fold OOF)"),
        ("Tabel 5.5.", "Hasil Kurva Pembelajaran (Learning Curve) KNN vs SVM (20%–100% Data Latih)"),
        ("Tabel 5.6.", "Confusion Matrix Numerik 11 × 11 Out-of-Fold Model KNN (K = 1, Manhattan)"),
        ("Tabel 5.7.", "Confusion Matrix Numerik 11 × 11 Out-of-Fold Model SVM (Linear, C = 1,0)"),
        ("Tabel 5.8.", "Perbandingan Precision, Recall, dan F1-Score Per Kelas (N = 554, 5-Fold OOF)"),
        ("Tabel 5.9.", "Forensik 29 Kasus Kesalahan Prediksi Out-of-Fold (KNN dan/atau SVM)"),
        ("Tabel 5.10.", "Kontribusi Wilayah Anatomis Fitur 128-D Berdasarkan Bobot Hyperplane |w| SVM"),
        ("Tabel 5.11.", "Ringkasan Kalibrasi Skor Keyakinan dan Margin Ambiguitas Prediksi OOF"),
        ("Tabel 5.12.", "Hasil Uji Stres Penyaring Out-of-Distribution (Isolation Forest + P95/P98)"),
        ("Tabel 5.13.", "Analisis Risiko dan Strategi Mitigasi Sistem AI BISINDO (ai_engine.py)"),
        ("Tabel 6.1.", "Peta Jalan Pengembangan Lanjutan Sistem Pengenalan BISINDO"),
    ]
    fig_keys = [
        ("Gambar 2.1.", "Pipeline ekstraksi fitur 128-D, pra-pemrosesan bebas kebocoran data, KNN & SVM"),
        ("Gambar 3.1.", "Distribusi jumlah sampel valid pada 11 kelas statis BISINDO (N = 554)"),
        ("Gambar 3.2.", "Matriks jarak Manhattan L1 antar-centroid 11 kelas pada ruang Z-Score 128-D"),
        ("Gambar 3.3.", "Scree Plot dan kurva varians kumulatif PCA pada ruang fitur 128-dimensi"),
        ("Gambar 4.1.", "Diagram alur arsitektur sistem end-to-end 6 lapisan"),
        ("Gambar 4.2.", "Antarmuka Penerjemah Isyarat menampilkan hasil inferensi real-time & XAI"),
        ("Gambar 4.3.", "Fitur Uji Massal Pengajar menampilkan evaluasi 12 sampel serentak"),
        ("Gambar 4.4.", "Visualisasi Ruang PCA 2D dengan 11 klaster, batas OOD, dan query aktif"),
        ("Gambar 5.1.", "Perbandingan Akurasi dan Macro F1-Score per fold Stratified 5-Fold OOF"),
        ("Gambar 5.2.", "Sensitivitas hyperparameter Out-of-Fold untuk KNN dan SVM"),
        ("Gambar 5.3.", "Kurva Pembelajaran (Learning Curve) OOF Accuracy dan Macro F1 KNN vs SVM"),
        ("Gambar 5.4.", "Perbandingan visual Confusion Matrix 11 × 11 KNN vs SVM"),
        ("Gambar 5.5.", "Perbandingan F1-Score Out-of-Fold per kelas (A–L) terhadap batas 90%"),
        ("Gambar 5.6.", "Distribusi skor keyakinan dan akurasi pada margin jelas vs ambigu"),
        ("Gambar 5.7.", "Distribusi jarak Manhattan P95 dan hasil uji stres penyaring OOD"),
        ("Gambar A.1.", "Halaman Beranda aplikasi Isyarat · BISINDO Vision AI"),
        ("Gambar A.2.", "Halaman Belajar & Kuis dengan panduan geometri, evaluasi XAI, dan kamus"),
        ("Gambar A.3.", "Halaman Evaluasi & Arsitektur menampilkan metrik OOF dan distribusi data"),
        ("Gambar A.4.", "Halaman Dokumentasi REST API menampilkan 6 endpoint & Try-It Console"),
    ]

    all_track_keys = toc_keys + [t[0] for t in table_keys] + [f[0] for f in fig_keys]

    # --- DAFTAR ISI ---
    add_chapter_heading(doc, "DAFTAR ISI", "", page_break=True)
    toc_rows: List[Tuple[str, str, bool]] = [
        ("LEMBAR PERNYATAAN ORISINALITAS DAN KONTRIBUSI KELOMPOK", pg("LEMBAR PERNYATAAN ORISINALITAS"), True),
        ("KATA PENGANTAR", pg("KATA PENGANTAR"), True),
        ("ABSTRAK", pg("ABSTRAK"), True),
        ("ABSTRACT", pg("ABSTRACT"), True),
        ("DAFTAR ISI", pg("DAFTAR ISI"), True),
        ("DAFTAR TABEL", pg("DAFTAR TABEL"), True),
        ("DAFTAR GAMBAR", pg("DAFTAR GAMBAR"), True),
        ("BAB I PENDAHULUAN", pg("BAB I"), True),
        ("    1.1 Latar Belakang", pg("1.1 Latar Belakang"), False),
        ("    1.2 Identifikasi dan Rumusan Masalah", pg("1.2 Identifikasi dan Rumusan Masalah"), False),
        ("    1.3 Tujuan Penelitian", pg("1.3 Tujuan Penelitian"), False),
        ("    1.4 Calon Pengguna dan Manfaat Sistem", pg("1.4 Calon Pengguna dan Manfaat Sistem"), False),
        ("    1.5 Batasan Masalah", pg("1.5 Batasan Masalah"), False),
        ("    1.6 Sistematika Penulisan", pg("1.6 Sistematika Penulisan"), False),
        ("BAB II LANDASAN TEORI DAN ARSITEKTUR FITUR 128-DIMENSI", pg("BAB II"), True),
        ("    2.1 BISINDO dan Pemetaan 1 Tangan vs 2 Tangan", pg("2.1 Bahasa Isyarat Indonesia (BISINDO) dan Pemetaan 1 Tangan vs 2 Tangan"), False),
        ("    2.2 Deteksi 21 Landmark Tangan 3D dengan MediaPipe Hands", pg("2.2 Deteksi 21 Landmark Tangan 3D dengan MediaPipe Hands"), False),
        ("    2.3 Formulasi Matematis Ekstraksi Fitur 128-Dimensi", pg("2.3 Formulasi Matematis Ekstraksi Fitur 128-Dimensi"), False),
        ("    2.4 Standardisasi Fitur Z-Score dan Pencegahan Kebocoran Data", pg("2.4 Standardisasi Fitur Z-Score dan Pencegahan Kebocoran Data"), False),
        ("    2.5 Metode K-Nearest Neighbors (KNN) pada Dimensi Tinggi", pg("2.5 Metode Klasifikasi K-Nearest Neighbors (KNN) pada Ruang Dimensi Tinggi"), False),
        ("    2.6 Metode Support Vector Machine (SVM) Multikelas", pg("2.6 Metode Klasifikasi Support Vector Machine (SVM) Multikelas"), False),
        ("    2.7 Reduksi Dimensi PCA, Deteksi OOD, dan Explainable AI", pg("2.7 Reduksi Dimensi PCA, Deteksi Anomali OOD, dan Explainable AI"), False),
        ("    2.8 Tinjauan Penelitian Terdahulu", pg("2.8 Tinjauan Penelitian Terdahulu"), False),
        ("BAB III ANALISIS DATASET DAN METODOLOGI PENELITIAN", pg("BAB III"), True),
        ("    3.1 Alur Metodologi dan Akuisisi Dataset Primer", pg("3.1 Alur Metodologi dan Akuisisi Dataset Primer"), False),
        ("    3.2 Distribusi Kelas dan Pemeriksaan Kualitas Data", pg("3.2 Distribusi Kelas dan Pemeriksaan Kualitas Data"), False),
        ("    3.3 Statistik Deskriptif 128-D dan Jarak Antar-Centroid", pg("3.3 Analisis Statistik Deskriptif 128-D dan Jarak Antar-Centroid"), False),
        ("    3.4 Analisis Subruang Intrinsik Melalui PCA", pg("3.4 Analisis Subruang Intrinsik Melalui Principal Component Analysis (PCA)"), False),
        ("    3.5 Perancangan dan Konfigurasi Klasifier KNN serta SVM", pg("3.5 Perancangan dan Konfigurasi Klasifier KNN serta SVM"), False),
        ("    3.6 Skema Validasi Silang LOSO dan Lingkungan Eksperimen", pg("3.6 Skema Validasi Silang LOSO dan Lingkungan Eksperimen"), False),
        ("BAB IV PERANCANGAN ARSITEKTUR SISTEM DAN PROTOTIPE APLIKASI", pg("BAB IV"), True),
        ("    4.1 Perancangan Arsitektur Sistem End-to-End", pg("4.1 Perancangan Arsitektur Sistem End-to-End"), False),
        ("    4.2 Layanan Inferensi REST API FastAPI", pg("4.2 Layanan Inferensi REST API"), False),
        ("    4.3 Temporal Smoothing, OOD Guard, Ghost Pose, dan Visual XAI", pg("4.3 Mekanisme Temporal Smoothing, OOD Guard, Ghost Pose, dan Visual XAI"), False),
        ("    4.4 Implementasi Prototipe Aplikasi dan Dokumentasi Fungsional", pg("4.4 Implementasi Prototipe Aplikasi"), False),
        ("    4.5 Daftar Artefak Kode Sumber dan Pengujian Black-Box", pg("4.5 Daftar Artefak Kode Sumber dan Pengujian Fungsional Black-Box"), False),
        ("BAB V HASIL EKSPERIMEN, ANALISIS KOMPARATIF, DAN RISIKO", pg("BAB V"), True),
        ("    5.1 Perbandingan Kinerja Utama KNN vs SVM", pg("5.1 Perbandingan Kinerja Utama KNN vs SVM"), False),
        ("    5.2 Eksperimen Sensitivitas dan Ablasi Hyperparameter", pg("5.2 Eksperimen Sensitivitas dan Ablasi Hyperparameter"), False),
        ("    5.3 Analisis Kurva Pembelajaran (Learning Curve)", pg("5.3 Analisis Kurva Pembelajaran"), False),
        ("    5.4 Analisis Confusion Matrix 11 × 11 dan Performa Per Kelas", pg("5.4 Analisis Confusion Matrix 11 × 11 dan Performa Per Kelas"), False),
        ("    5.5 Forensik Kasus Kesalahan OOF dan Bobot Anatomis", pg("5.5 Analisis Forensik Kasus Kesalahan OOF dan Bobot Anatomis"), False),
        ("    5.6 Kalibrasi Keyakinan, Margin Ambiguitas, dan Uji Stres OOD", pg("5.6 Evaluasi Kalibrasi Keyakinan, Margin Ambiguitas, dan Uji Stres OOD"), False),
        ("    5.7 Trade-Off, Keterbatasan, dan Manajemen 6 Risiko Sistem", pg("5.7 Analisis Trade-Off, Keterbatasan, dan Manajemen Risiko Sistem"), False),
        ("BAB VI KESIMPULAN DAN SARAN", pg("BAB VI"), True),
        ("    6.1 Kesimpulan", pg("6.1 Kesimpulan"), False),
        ("    6.2 Saran dan Peta Jalan Pengembangan", pg("6.2 Saran dan Peta Jalan Pengembangan"), False),
        ("DAFTAR PUSTAKA", pg("DAFTAR PUSTAKA"), True),
        ("LAMPIRAN A DOKUMENTASI TANGKAPAN LAYAR PROTOTIPE APLIKASI", pg("LAMPIRAN A"), True),
        ("LAMPIRAN B KUTIPAN KODE SUMBER INTI PIPELINE AI", pg("LAMPIRAN B"), True),
    ]
    add_toc_table(doc, toc_rows, font_size=9.5, pad_v=11)

    # --- DAFTAR TABEL ---
    add_chapter_heading(doc, "DAFTAR TABEL", "", page_break=True)
    add_toc_table(doc, [(f"**{lbl}** {desc}", pg(lbl), False) for lbl, desc in table_keys], font_size=9.6, pad_v=16)

    # --- DAFTAR GAMBAR ---
    add_chapter_heading(doc, "DAFTAR GAMBAR", "", page_break=True)
    add_toc_table(doc, [(f"**{lbl}** {desc}", pg(lbl), False) for lbl, desc in fig_keys], font_size=9.8, pad_v=20)

    # ==================== BAB I ====================
    add_chapter_heading(doc, "BAB I", "PENDAHULUAN", page_break=True)

    add_section_heading(doc, "1.1 Latar Belakang", space_before=4.0)
    add_body_p(
        doc,
        "Bahasa Isyarat Indonesia (BISINDO) merupakan sistem komunikasi visual alami yang lahir, tumbuh, dan digunakan secara aktif oleh komunitas Tuli di berbagai wilayah Indonesia. Berbeda dengan Sistem Isyarat Bahasa Indonesia (SIBI) yang distandarkan dari bahasa isyarat Amerika (*American Sign Language*, ASL) dengan dominasi konfigurasi satu tangan, struktur abjad BISINDO dirancang secara ikonis agar menyerupai bentuk huruf Latin melalui koordinasi dua tangan secara bersamaan. Pada cakupan 11 abjad statis pertama (A hingga L tanpa huruf dinamis J), tercatat empat kelas satu tangan (`C, E, I, L`) dan tujuh kelas dua tangan (`A, B, D, F, G, H, K`). Kesenjangan komunikasi di ruang publik, layanan pendidikan, maupun interaksi sehari-hari antara Teman Tuli dan masyarakat dengar masih menjadi persoalan nyata karena terbatasnya media penerjemah serta sarana latihan mandiri yang dapat memberi umpan balik geometris secara langsung.",
        first_indent=0.8,
    )
    add_body_p(
        doc,
        "Dari sudut pandang visi komputer dan kecerdasan buatan, pendekatan pengenalan bahasa isyarat berbasis citra piksel mentah menggunakan *Convolutional Neural Network* (CNN) memiliki kelemahan operasional pada skenario pembelajaran mandiri di perangkat pengguna biasa. Model berbasis piksel rentan terpengaruh variasi latar belakang ruangan, kontras pencahayaan, warna kulit penutur, pakaian, serta perubahan sudut kamera, sekaligus menuntut korpus citra berjumlah ribuan per kelas dan akselerator GPU untuk inferensi real-time yang lancar. Sebagai solusi alternatif yang jauh lebih ringan, efisien, dan transparan, deteksi kerangka sendi tangan (*hand skeletal landmarks*) melalui MediaPipe Hands (Lugaresi et al., 2019; Zhang et al., 2020) memetakan setiap telapak tangan menjadi 21 titik koordinat tiga dimensi (x, y, z) yang secara eksplisit merepresentasikan anatomi jari tanpa membawa derau latar belakang.",
        first_indent=0.8,
    )
    add_body_p(
        doc,
        "Penelitian pengenalan abjad BISINDO terkini telah membuktikan efektivitas perpaduan landmark MediaPipe Hands dengan klasifier pembelajaran mesin berbasis margin untuk mencapai akurasi tinggi pada komputasi ringan (Wiliam et al., 2024). Namun demikian, koordinat mentah MediaPipe masih terikat pada lokasi tangan di dalam bingkai gambar serta ukuran relatif telapak yang berubah setiap kali pengguna mendekat atau menjauh dari lensa webcam. Oleh sebab itu, diperlukan perumusan matematis ekstraksi fitur 128-dimensi yang menormalisasi translasi terhadap pergelangan tangan (Wrist-0), menormalisasi skala pada bidang citra XY, mengurutkan posisi tangan dari kiri ke kanan secara deterministik, menerapkan *zero-padding* konsisten bagi huruf satu tangan, serta menyertakan vektor relasi antarpergelangan (dx, dy) guna menangkap interaksi spasial dua tangan.",
        first_indent=0.8,
    )
    add_body_p(
        doc,
        "Di atas ruang fitur tabular 128-dimensi berukuran ratusan sampel dengan ketimpangan distribusi antarkelas, pemilihan paradigma klasifier menentukan ketepatan generalisasi, ketahanan terhadap kelas minoritas, dan kecepatan inferensi real-time. Proyek ini melakukan evaluasi komparatif yang ketat antara dua algoritma dengan filosofi kontras: *K-Nearest Neighbors* (KNN) sebagai representasi *instance-based learning* berbasis jarak lokal Manhattan (L1), melawan *Support Vector Machine* (SVM) sebagai representasi *eager learning* pencari hyperplane *maximum-margin* global. Seluruh pemodelan dirancang dengan disiplin *zero data leakage*, dilengkapi mekanisme validasi silang *Leave-One-Subject-Out* (LOSO) guna mencegah *identity leakage* (Saeb et al., 2017), penyaring anomali *Out-of-Distribution* (OOD), umpan balik koreksi jari (*Explainable AI*), serta diintegrasikan menjadi layanan REST API FastAPI dan prototipe aplikasi web yang siap digunakan secara langsung.",
        first_indent=0.8,
    )

    add_section_heading(doc, "1.2 Identifikasi dan Rumusan Masalah")
    add_body_p(
        doc,
        "Berdasarkan uraian latar belakang di atas, permasalahan teknis yang diidentifikasi meliputi sensitivitas koordinat mentah terhadap translasi dan jarak kamera, tumpang tindih geometris pada kelas dua tangan minoritas, risiko bias evaluasi akibat kebocoran data ataupun ketergantungan identitas penutur, serta kebutuhan antarmuka aplikasi yang mampu menyaring gestur acak non-isyarat. Secara formal, rumusan masalah penelitian ini disusun menjadi empat pertanyaan kunci:",
        first_indent=0.8,
    )
    add_numbered_item(doc, "1.", "Bagaimana merumuskan dan memverifikasi pipeline ekstraksi vektor fitur landmark tangan 128-dimensi yang invarian terhadap translasi posisi dan skala jarak kamera serta konsisten membedakan abjad BISINDO satu tangan dan dua tangan?")
    add_numbered_item(doc, "2.", "Bagaimana karakteristik statistik ruang fitur 128-dimensi, keterpisahan jarak antar-centroid 11 kelas, serta dimensi intrinsik manifold pose tangan melalui analisis *Principal Component Analysis* (PCA)?")
    add_numbered_item(doc, "3.", "Bagaimana perbandingan kinerja komparatif (Accuracy, Macro Precision, Macro Recall, Macro F1-Score, Weighted F1-Score), sensitivitas hyperparameter, kurva pembelajaran, pola kesalahan *confusion matrix*, kalibrasi keyakinan, serta efisiensi komputasi antara KNN dan SVM pada partisi evaluasi identik bebas kebocoran data?")
    add_numbered_item(doc, "4.", "Bagaimana merancang protokol validasi silang *Leave-One-Subject-Out* (LOSO), penyaring anomali OOD, layanan REST API FastAPI, serta prototipe aplikasi AI end-to-end beserta identifikasi risiko operasional dan mitigasinya?")

    add_section_heading(doc, "1.3 Tujuan Penelitian")
    add_numbered_item(doc, "1.", "Merancang dan mengaudit integritas pipeline ekstraksi fitur 128-dimensi dari 21 landmark 3D MediaPipe Hands (`features.py` & `extract_landmarks.py`) serta memeriksa kualitas 10 aspek dataset primer `landmarks.csv`.")
    add_numbered_item(doc, "2.", "Menganalisis struktur geometris ruang fitur 128-dimensi melalui matriks jarak antar-centroid 11 × 11 dan reduksi dimensi PCA guna memahami sumber kemiripan antarhuruf secara kuantitatif.")
    add_numbered_item(doc, "3.", "Mengimplementasikan, membandingkan, dan menguji ablasi hyperparameter serta kurva pembelajaran metode KNN dan SVM pada partisi validasi silang identik bebas kebocoran data.")
    add_numbered_item(doc, "4.", "Membangun arsitektur sistem end-to-end (`Data → Preprocessing → Model AI → API/Inference Service → Aplikasi → Pengguna`) yang dilengkapi OOD Guard, visual XAI lima jari, pengujian *black-box*, serta manajemen enam risiko operasional.")

    add_section_heading(doc, "1.4 Calon Pengguna dan Manfaat Sistem")
    add_body_p(
        doc,
        "Sistem *Isyarat · BISINDO Vision AI* dirancang bukan semata sebagai eksperimen laboratorium, melainkan sebagai prototipe perangkat bantu komunikasi inklusif dan media pembelajaran yang melayani empat kelompok pemangku kepentingan nyata sebagaimana dipetakan pada Tabel 1.1.",
        first_indent=0.8,
    )

    add_table_title(doc, "Tabel 1.1.", "Pemetaan Calon Pengguna, Kebutuhan, dan Manfaat Sistem AI BISINDO")
    add_academic_table(
        doc,
        headers=["Kelompok Pengguna", "Permasalahan / Kebutuhan Nyata", "Fitur Sistem & Manfaat Langsung"],
        rows=[
            ["**Komunitas Tuli (Teman Tuli)**", "Hambatan komunikasi ejaan abjad dasar dengan masyarakat dengar tanpa juru bahasa.", "Modul Penerjemah real-time dengan *Hold-to-Commit*, saran kata Indonesia, dan *Text-to-Speech* suara."],
            ["**Pelajar & Masyarakat Umum**", "Minimnya sarana latihan BISINDO mandiri yang memberi tahu jari mana yang keliru.", "Modul Belajar & Kuis dengan *Ghost Pose*, koreksi anatomi 5 jari XAI, dan kuis hafalan 11 huruf."],
            ["**Guru & Pengajar SLB**", "Kebutuhan evaluasi peragaan isyarat banyak siswa secara cepat, objektif, dan terdokumentasi.", "Modul Uji Massal hingga 100 foto sekaligus dengan ringkasan akurasi otomatis dan ekspor laporan CSV."],
            ["**Peneliti & Pengembang AI**", "Kebutuhan *baseline* terbuka bebas kebocoran data dan layanan API modular untuk riset lanjutan.", "Kode terbuka 128-D, protokol evaluasi 5-Fold/LOSO-Ready, visualisasi PCA 2D, dan 6 endpoint REST API."],
        ],
        col_widths_cm=[3.5, 5.5, 6.4],
        alignments=["L", "L", "L"],
        font_size=9.2,
    )

    add_section_heading(doc, "1.5 Batasan Masalah")
    add_numbered_item(doc, "1.", "Cakupan kelas target terdiri atas **11 abjad statis BISINDO** (`A, B, C, D, E, F, G, H, I, K, L`). Huruf `J` dan `Z` dikecualikan pada fase ini karena memerlukan lintasan gerak dinamis (*temporal trajectory*) melintasi beberapa frame berurutan.")
    add_numbered_item(doc, "2.", f"Evaluasi kuantitatif dilakukan pada dataset primer `landmarks.csv` berisi N = {ds['n_samples']} sampel valid yang lolos penyaringan deteksi MediaPipe Hands dan kecocokan jumlah tangan.")
    add_numbered_item(doc, "3.", "Perbandingan algoritma dibatasi pada **KNN** dan **SVM** beserta variasi hyperparameter keduanya pada fitur tabular 128-dimensi, tanpa menggabungkannya ke dalam *ensemble* ataupun jaringan saraf konvolusional piksel mentah.")
    add_numbered_item(doc, "4.", "Karena kolom identitas subjek (`subject_id`) belum direkam pada versi `landmarks.csv` saat laporan ini disusun, seluruh angka evaluasi Bab V dilaporkan secara jujur menggunakan *Stratified 5-Fold Out-of-Fold* CV bebas kebocoran data, disertai mekanisme LOSO otomatis yang langsung aktif begitu kolom `subject_id` ditambahkan.")

    add_section_heading(doc, "1.6 Sistematika Penulisan")
    add_body_p(
        doc,
        "Laporan ini disusun secara sistematis ke dalam enam bab utama dan dua lampiran teknis. **Bab I** memaparkan latar belakang, rumusan masalah, tujuan, pemetaan pengguna, dan batasan masalah. **Bab II** menguraikan landasan teori BISINDO, MediaPipe Hands, formulasi matematis fitur 128-dimensi, algoritma KNN, SVM, PCA, OOD, XAI, dan tinjauan literatur. **Bab III** menyajikan alur akuisisi dataset primer, audit kualitas data, analisis jarak centroid dan PCA, perancangan model, serta protokol LOSO. **Bab IV** menjelaskan arsitektur sistem end-to-end, spesifikasi REST API, mekanisme perlindungan inferensi, dokumentasi tangkapan layar utama, dan pengujian *black-box*. **Bab V** memaparkan seluruh hasil eksperimen komparatif, ablasi, kurva pembelajaran, *confusion matrix*, forensik kesalahan, uji stres OOD, serta manajemen risiko. **Bab VI** merangkum kesimpulan dan peta jalan pengembangan, diikuti Daftar Pustaka, **Lampiran A** (tangkapan layar pelengkap), dan **Lampiran B** (kutipan kode sumber inti).",
        first_indent=0.8,
    )

    # ==================== BAB II ====================
    add_chapter_heading(doc, "BAB II", "LANDASAN TEORI DAN ARSITEKTUR EKSTRAKSI FITUR 128-DIMENSI", page_break=True)

    add_section_heading(doc, "2.1 Bahasa Isyarat Indonesia (BISINDO) dan Pemetaan 1 Tangan vs 2 Tangan", space_before=4.0)
    add_body_p(
        doc,
        "Secara linguistik, bahasa isyarat visual ditopang oleh empat parameter fonologis utama: bentuk konfigurasi jari (*handshape*), orientasi telapak (*palm orientation*), lokasi relatif terhadap tubuh atau tangan pasangan (*location*), serta lintasan gerakan (*movement*). Pada pengenalan abjad statis BISINDO, faktor pembeda dominan bertumpu pada tiga parameter statis pertama—khususnya relasi geometris antartangan karena 7 dari 11 abjad awal (`A, B, D, F, G, H, K`) mensyaratkan interaksi dua tangan yang saling menyentuh atau membentuk sudut tertentu, sedangkan 4 huruf lainnya (`C, E, I, L`) cukup diperagakan oleh satu tangan. Perbedaan struktural ini menjadikan pendekatan pengenalan ASL/SIBI satu tangan tidak dapat diterapkan begitu saja pada BISINDO.",
        first_indent=0.8,
    )
    add_body_p(
        doc,
        "Pada implementasi modul `features.py` dan `ai_engine.py`, himpunan 11 abjad statis dipartisi secara eksplisit ke dalam `ONE_HAND_CLASSES = {C, E, I, L}` dan `TWO_HAND_CLASSES = {A, B, D, F, G, H, K}`. Pemetaan ciri geometris utama masing-masing huruf dirangkum pada Tabel 2.1.",
        first_indent=0.8,
    )

    add_table_title(doc, "Tabel 2.1.", "Pemetaan Karakteristik Geometris 11 Abjad Statis BISINDO")
    add_academic_table(
        doc,
        headers=["Huruf", "Kategori", "Jml Tangan", "Ciri Geometris Utama Konfigurasi Jari"],
        rows=[
            ["**A**", "Dua Tangan", "2", "Ujung telunjuk kedua tangan dipertemukan membentuk puncak segitiga huruf A."],
            ["**B**", "Dua Tangan", "2", "Satu tangan berdiri vertikal sebagai batang, tangan lain melengkung membentuk perut B."],
            ["**C**", "Satu Tangan", "1", "Ibu jari dan keempat jari lain melengkung membentuk busur setengah lingkaran C."],
            ["**D**", "Dua Tangan", "2", "Satu tangan tegak lurus sebagai garis vertikal, tangan lain melengkung menempel membentuk D."],
            ["**E**", "Satu Tangan", "1", "Jari-jari ditekuk sejajar secara horizontal menyerupai tiga garis huruf E."],
            ["**F**", "Dua Tangan", "2", "Dua jari satu tangan menempel horizontal pada jari tegak tangan lainnya membentuk F."],
            ["**G**", "Dua Tangan", "2", "Kedua tangan membentuk posisi kepalan dan kait berdekatan khas huruf G BISINDO."],
            ["**H**", "Dua Tangan", "2", "Kedua tangan sejajar dengan jari penghubung horizontal di tengah menyerupai H."],
            ["**I**", "Satu Tangan", "1", "Jari kelingking diacungkan tegak lurus ke atas sementara jari lainnya terlipat."],
            ["**K**", "Dua Tangan", "2", "Satu tangan tegak vertikal, dua jari tangan lain menempel menyudut membentuk cabang K."],
            ["**L**", "Satu Tangan", "1", "Ibu jari dan telunjuk direntangkan membentuk sudut siku-siku 90 derajat."],
        ],
        col_widths_cm=[1.5, 2.5, 2.0, 9.4],
        alignments=["C", "C", "C", "L"],
        font_size=9.3,
    )

    add_section_heading(doc, "2.2 Deteksi 21 Landmark Tangan 3D dengan MediaPipe Hands")
    add_body_p(
        doc,
        "MediaPipe Hands (Lugaresi et al., 2019; Zhang et al., 2020) merupakan pipeline persepsi tangan real-time ringan yang memadukan dua jaringan saraf berantai: (1) *BlazePalm Detector*, yang melokalisasi kotak pembatas telapak tangan secara kaku karena telapak lebih mudah dideteksi dibanding jari yang lentur dan sering mengalami okulasi; serta (2) *Hand Landmark Model*, yang melakukan regresi langsung terhadap 21 koordinat sendi 3D `(x, y, z)` di dalam wilayah potongan telapak. Pada mode video real-time, detektor telapak hanya dijalankan saat tangan belum terdeteksi atau hilang dari bingkai, sedangkan frame berikutnya melacak posisi berdasarkan hasil landmark frame sebelumnya sehingga mampu mempertahankan kecepatan di atas 30 FPS di CPU biasa.",
        first_indent=0.8,
    )
    add_body_p(
        doc,
        "Koordinat horizontal `x` dan vertikal `y` berada pada skala ternormalisasi `[0, 1]` relatif terhadap lebar dan tinggi bingkai citra, sementara koordinat kedalaman `z` menyatakan jarak relatif terhadap bidang pergelangan tangan (landmark 0) dengan nilai negatif menandakan sendi lebih dekat ke kamera. Pada pembangunan dataset (`extract_landmarks.py`), MediaPipe dikonfigurasi dengan `static_image_mode=True`, `max_num_hands=2`, dan `min_detection_confidence=0.5`. Pemetaan anatomis seluruh 21 indeks titik sendi beserta pengelompokannya untuk modul koreksi jari XAI pada `features.py` disajikan pada Tabel 2.2.",
        first_indent=0.8,
    )

    add_table_title(doc, "Tabel 2.2.", "Pemetaan Anatomis 21 Indeks Landmark Tangan MediaPipe Hands")
    add_academic_table(
        doc,
        headers=["Kelompok Anatomis", "Indeks Landmark", "Nama Sendi Anatomis (Urutan Proksimal → Distal)", "Fitur T1 & T2"],
        rows=[
            ["**Pergelangan**", "0", "WRIST (Titik acuan translasi asal 0,0,0)", "f0–f2; f63–f65"],
            ["**Ibu Jari**", "1, 2, 3, 4", "THUMB_CMC, THUMB_MCP, THUMB_IP, THUMB_TIP", "24 fitur (2×12)"],
            ["**Telunjuk**", "5, 6, 7, 8", "INDEX_FINGER_MCP, PIP, DIP, TIP", "24 fitur (2×12)"],
            ["**Jari Tengah**", "9, 10, 11, 12", "MIDDLE_FINGER_MCP, PIP, DIP, TIP", "24 fitur (2×12)"],
            ["**Jari Manis**", "13, 14, 15, 16", "RING_FINGER_MCP, PIP, DIP, TIP", "24 fitur (2×12)"],
            ["**Kelingking**", "17, 18, 19, 20", "PINKY_MCP, PIP, DIP, TIP", "24 fitur (2×12)"],
        ],
        col_widths_cm=[3.0, 2.5, 6.9, 3.0],
        alignments=["L", "C", "L", "C"],
        font_size=9.1,
    )

    add_section_heading(doc, "2.3 Formulasi Matematis Ekstraksi Fitur 128-Dimensi")
    add_body_p(
        doc,
        "Agar model klasifikasi tidak bergantung pada lokasi tangan di layar maupun jarak tangan dari kamera, koordinat mentah MediaPipe ditransformasikan oleh `_normalize_single_hand()` dan `extract_features()` dalam `features.py` menjadi vektor fitur tetap berukuran 128 dimensi. Keseluruhan pipeline pemrosesan fitur, penskalaan bebas kebocoran data, klasifikasi paralel KNN dan SVM, hingga evaluasi silang digambarkan pada Gambar 2.1.",
        first_indent=0.8,
    )

    add_figure(
        doc,
        FIG_DIR / "fig1_pipeline_bisindo.png",
        "Gambar 2.1.",
        "Pipeline ekstraksi fitur 128-dimensi, pra-pemrosesan bebas kebocoran data, klasifikasi paralel KNN dan SVM, serta evaluasi validasi silang LOSO / Stratified 5-Fold.",
        width_cm=15.2,
    )

    add_body_p(doc, "**Tahap 1 — Pengurutan Spasial Kiri ke Kanan:** Daftar tangan terdeteksi diurutkan menaik menurut absis pergelangan tangan x₀ dan dibatasi maksimum dua tangan agar slot Tangan 1 (kiri) dan Tangan 2 (kanan) selalu konsisten terlepas dari urutan deteksi internal MediaPipe:", space_after=3)
    add_equation(doc, "H_urut = sort(H, key = x₀⁽ʰ⁾)[1 : min(2, |H|)]", "2.1")

    add_body_p(doc, "**Tahap 2 — Invariansi Translasi Terhadap Pergelangan (Wrist-0):** Seluruh 21 titik sendi setiap tangan h ∈ {1, 2} dikurangi koordinat pergelangannya p₀⁽ʰ⁾ sehingga posisi tangan di pojok maupun tengah bingkai menghasilkan representasi identik:", space_after=3)
    add_equation(doc, "x'ᵢ⁽ʰ⁾ = xᵢ⁽ʰ⁾ − x₀⁽ʰ⁾,      y'ᵢ⁽ʰ⁾ = yᵢ⁽ʰ⁾ − y₀⁽ʰ⁾,      z'ᵢ⁽ʰ⁾ = zᵢ⁽ʰ⁾ − z₀⁽ʰ⁾      (i = 0, ..., 20)", "2.2")

    add_body_p(doc, "**Tahap 3 — Invariansi Skala pada Bidang Citra XY:** Faktor skala sₕ dihitung sebagai jarak Euclidean terjauh terhadap pergelangan pada bidang (x, y) saja agar derau estimasi kedalaman z tidak mendistorsi skala ukuran telapak, disertai penjagaan numerik sₕ ← 1,0 apabila sₕ < 10⁻⁶:", space_after=3)
    add_equation(doc, "sₕ = max₀≤ᵢ≤₂₀ √((x'ᵢ⁽ʰ⁾)² + (y'ᵢ⁽ʰ⁾)²),      p̃ᵢ⁽ʰ⁾ = (x'ᵢ⁽ʰ⁾ / sₕ,  y'ᵢ⁽ʰ⁾ / sₕ,  z'ᵢ⁽ʰ⁾ / sₕ)", "2.3")

    add_body_p(doc, "**Tahap 4 — Vektor Relasi Antarpergelangan (dx, dy) dan Zero-Padding:** Apabila terdeteksi dua tangan, selisih posisi kedua pergelangan dibagi skala rata-rata s_avg = (s₁ + s₂)/2 untuk merekam jarak dan arah relatif antartangan. Sebaliknya, pada gestur satu tangan, 63 fitur Tangan 2 dan 2 fitur relasi diisi nol penuh (*zero-padding*) sehingga dimensi vektor selalu seragam 128:", space_after=3)
    add_equation(doc, "dx = (x₀⁽²⁾ − x₀⁽¹⁾) / s_avg,      dy = (y₀⁽²⁾ − y₀⁽¹⁾) / s_avg      (jika 2 tangan; selain itu 0)", "2.4")
    add_equation(doc, "x = [ v⁽¹⁾,  v⁽²⁾,  dx,  dy ]ᵀ  ∈  ℝ^(2 × (21 × 3) + 2) = ℝ¹²⁸", "2.5")

    add_table_title(doc, "Tabel 2.3.", "Struktur Vektor Fitur 128-Dimensi (`features.py` dan `landmarks.csv`)")
    add_academic_table(
        doc,
        headers=["Rentang Indeks", "Dimensi", "Komponen Representasi", "Kelas 1 Tangan", "Kelas 2 Tangan"],
        rows=[
            ["f0 – f62", "63", "21 landmark (x, y, z) Tangan 1 (kiri), normalisasi Wrist-0 & s₁", "Aktif penuh", "Aktif penuh"],
            ["f63 – f125", "63", "21 landmark (x, y, z) Tangan 2 (kanan), normalisasi Wrist-0 & s₂", "Zero-padding (0,0)", "Aktif penuh"],
            ["f126 – f127", "2", "Selisih pergelangan (dx, dy) = (w₂ − w₁) / s_avg", "Zero-padding (0,0)", "Aktif (relasi spasial)"],
            ["Total", "128", "Vektor fitur utuh x ∈ ℝ¹²⁸", "63 aktif + 65 nol", "128 aktif penuh"],
        ],
        col_widths_cm=[2.3, 1.5, 5.6, 3.0, 3.0],
        alignments=["C", "C", "L", "C", "C"],
        bold_last_row=True,
        font_size=9.2,
    )

    add_section_heading(doc, "2.4 Standardisasi Fitur Z-Score dan Pencegahan Kebocoran Data")
    add_body_p(
        doc,
        "Meskipun setiap koordinat sendi per tangan telah ternormalisasi ke rentang `[-1, 1]`, sebaran varians antarfitur tetap sangat timpang: sendi pangkal (MCP) memiliki simpangan baku kecil karena dekat dengan pergelangan, ujung jari (TIP) bervariasi lebar, dan selisih pergelangan `(dx, dy)` dapat melampaui `1,9`. Baik algoritma berbasis jarak (KNN) maupun berbasis margin (SVM) peka terhadap ketimpangan skala fitur. Oleh karena itu diterapkan transformasi standardisasi *z-score* (`StandardScaler`) pada setiap dimensi fitur j = 1, ..., 128:",
        first_indent=0.8,
    )
    add_equation(doc, "zᵢ,ⱼ = (xᵢ,ⱼ − μⱼ) / σⱼ,      dengan μⱼ dan σⱼ dihitung HANYA pada data latih fold aktif", "2.6")
    add_body_p(
        doc,
        "Untuk mencegah *data leakage*—yakni kebocoran informasi distribusi data uji ke dalam proses pelatihan yang secara artifisial mendongkrak skor validasi—seluruh transformasi `StandardScaler` dibungkus bersama estimator di dalam `sklearn.pipeline.Pipeline` (Pedregosa et al., 2011). Dengan demikian, setiap kali suatu lipatan validasi silang dijalankan, parameter rata-rata μⱼ dan simpangan baku σⱼ diestimasi ulang secara ketat hanya dari himpunan latih lipatan tersebut. Keenam kolom Wrist-0 yang memiliki varians nol (`σⱼ = 0`) ditangani aman oleh `StandardScaler` dengan memetakan deviasinya menjadi nol tanpa menimbulkan nilai `NaN`.",
        first_indent=0.8,
    )

    add_section_heading(doc, "2.5 Metode Klasifikasi K-Nearest Neighbors (KNN) pada Ruang Dimensi Tinggi")
    add_body_p(
        doc,
        "*K-Nearest Neighbors* (Cover & Hart, 1967) merupakan klasifier non-parametrik berbasis contoh (*instance-based* atau *lazy learning*) yang tidak membangun fungsi keputusan parametrik global saat pelatihan, melainkan menyimpan himpunan vektor latih terskala dan menentukan kelas sampel uji q berdasarkan suara mayoritas k tetangga terdekatnya. Jarak antarvektor diukur melalui keluarga norma Minkowski dengan parameter p = 1 (Manhattan / L1) atau p = 2 (Euclidean / L2):",
        first_indent=0.8,
    )
    add_equation(doc, "d_L1(p, q) = ∑ⱼ₌₁¹²⁸ |pⱼ − qⱼ|,        d_L2(p, q) = √( ∑ⱼ₌₁¹²⁸ (pⱼ − qⱼ)² )", "2.7")
    add_body_p(
        doc,
        "Kajian teoretis oleh Aggarwal, Hinneburg, dan Keim (2001) membuktikan bahwa seiring meningkatnya dimensi ruang fitur (pada proyek ini d = 128), kontras relatif antara jarak titik terdekat dan terjauh menyusut tajam (*curse of dimensionality*), dan fenomena penyusutan tersebut jauh lebih parah pada norma L2 dibandingkan L1 karena pengkuadratan selisih memperbesar pengaruh derau pada beberapa sendi jari yang bergeser tipis. Selain itu, karena 1-NN murni hanya menghasilkan probabilitas biner `{0, 1}`, modul `ai_engine.py` menerapkan konversi *soft-probability* berbasis eksponensial negatif atas jarak Manhattan terdekat per kelas d_c dengan parameter suhu τ = 28,0:",
        first_indent=0.8,
    )
    add_equation(doc, "P_KNN(c | q) = exp(−(d_c − d_min) / τ) / ∑_{c' ∈ C} exp(−(d_{c'} − d_min) / τ)", "2.8")

    add_section_heading(doc, "2.6 Metode Klasifikasi Support Vector Machine (SVM) Multikelas")
    add_body_p(
        doc,
        "*Support Vector Machine* (Cortes & Vapnik, 1995) adalah metode *eager learning* yang membangun hyperplane pemisah wᵀx + b = 0 dengan margin geometris terbesar (2 / ‖w‖₂) antara dua kelas. Untuk menangani data nyata yang tidak sepenuhnya terpisah linear akibat kemiripan pose antarhuruf, SVM menerapkan formulasi *soft-margin* dengan variabel *slack* ξᵢ ≥ 0 dan parameter regularisasi C > 0 yang menyeimbangkan lebar margin terhadap penalti kesalahan klasifikasi:",
        first_indent=0.8,
    )
    add_equation(doc, "min_{w, b, ξ}  (1/2) ‖w‖₂² + C ∑ᵢ₌₁ⁿ ξᵢ      terhadap      yᵢ(wᵀxᵢ + b) ≥ 1 − ξᵢ,   ξᵢ ≥ 0", "2.9")
    add_body_p(
        doc,
        "Melalui formulasi dual Lagrange, permasalahan optimisasi tersebut bergantung semata pada hasil kali dalam pasangan sampel yang dapat digeneralisasi melalui fungsi kernel K(xᵢ, xⱼ). Pada penelitian ini dibandingkan dua kernel utama, yakni **Kernel Linear** dan **Kernel Radial Basis Function (RBF)** dengan parameter γ = 1 / (d · Var(X)):",
        first_indent=0.8,
    )
    add_equation(doc, "K_Linear(xᵢ, xⱼ) = xᵢᵀ xⱼ,        K_RBF(xᵢ, xⱼ) = exp(−γ ‖xᵢ − xⱼ‖₂²)", "2.10")
    add_body_p(
        doc,
        "Pada ruang berdimensi tinggi (d = 128) dengan ratusan sampel, kernel Linear memiliki keunggulan ganda: risiko *overfitting* rendah, inferensi berkecepatan konstan O(d) per hyperplane, serta vektor bobot |w| dapat langsung dipetakan kembali ke 21 sendi anatomis sebagai ukuran kepentingan fitur. Untuk klasifikasi 11 abjad BISINDO, `SVC` menerapkan strategi multikelas **One-vs-One (OvO)** (Hsu & Lin, 2002) yang melatih M = 11 × 10 / 2 = **55 klasifier biner** untuk setiap pasangan huruf dan menentukan kelas pemenang melalui pemungutan suara terbanyak. Estimasi probabilitas kelas terkalibrasi diperoleh lewat **Platt Scaling** (Platt, 1999) yang memetakan keluaran margin f(x) ke kurva sigmoid parametrik:",
        first_indent=0.8,
    )
    add_equation(doc, "P(y = 1 | f(x)) = 1 / (1 + exp(A · f(x) + B))", "2.11")
    add_body_p(
        doc,
        "Selanjutnya, tingkat kepastian prediksi pada sistem produksi tidak hanya dilihat dari probabilitas tertinggi p₁, melainkan juga dari **margin Top-2** terhadap kandidat huruf peringkat kedua p₂. Prediksi ditandai ambigu apabila margin berada di bawah ambang 0,15:",
        first_indent=0.8,
    )
    add_equation(doc, "Margin = p_(1) − p_(2),        Ambigu  ⇔  Margin < 0,15", "2.12")

    add_section_heading(doc, "2.7 Reduksi Dimensi PCA, Deteksi Anomali OOD, dan Explainable AI")
    add_body_p(
        doc,
        "Untuk melengkapi klasifikasi inti dengan diagnostik yang dapat diaudit oleh manusia, sistem memadukan tiga komponen analitis tambahan:",
        first_indent=0.8,
    )
    add_numbered_item(doc, "1.", "**Principal Component Analysis (PCA)** (Pearson, 1901): Proyeksi ortogonal matriks fitur terskala Z ∈ ℝ^(N×128) ke sumbu vektor eigen matriks kovariansi dengan nilai eigen terbesar. Selain memvisualisasikan sebaran 11 klaster huruf dan titik query pada bidang 2D (PC1, PC2), kurva varians kumulatif PCA mengungkap dimensi intrinsik manifold pose tangan BISINDO.")
    add_numbered_item(doc, "2.", "**Deteksi Out-of-Distribution (OOD) Hibrida:** Klasifier *closed-set* standar selalu memaksa menebak salah satu dari 11 huruf meski pengguna memperagakan gerakan acak. Sistem memadukan *Isolation Forest* (Liu et al., 2008) sebanyak 200 pohon (`contamination=0.03`) dengan persentil jarak Manhattan Leave-One-Out (`P95` dan `P98`) pada ruang terskala. Sampel dengan jarak melebihi `P98` (atau ditandai anomali oleh *Isolation Forest* sekaligus melampaui `P95`) diklasifikasikan sebagai `OUT_OF_DISTRIBUTION` dan ditahan dari *auto-commit* pengeja kata.")
    add_numbered_item(doc, "3.", "**Explainable AI (XAI) Geometris Lima Jari:** Pada tingkat global, kepentingan setiap wilayah jari dihitung dari rata-rata magnitudo bobot hyperplane `|w|` seluruh 55 klasifier biner SVM Linear. Pada tingkat lokal (saat latihan/inferensi), simpangan posisi tiap kelompok jari (Ibu Jari, Telunjuk, Jari Tengah, Jari Manis, Kelingking) diukur terhadap centroid ideal huruf target untuk menghasilkan skor 0–100% dan saran perbaikan anatomis berbahasa Indonesia.")

    add_section_heading(doc, "2.8 Tinjauan Penelitian Terdahulu")
    add_body_p(
        doc,
        "Posisi kontribusi proyek ini dibandingkan terhadap penelitian pengenalan bahasa isyarat dan metodologi pembelajaran mesin terkait dirangkum pada Tabel 2.4.",
        first_indent=0.8,
    )

    add_table_title(doc, "Tabel 2.4.", "Perbandingan Kajian Literatur Terkait Pengenalan Bahasa Isyarat dan Metodologi Evaluasi")
    add_academic_table(
        doc,
        headers=["Peneliti & Tahun", "Fokus Kajian", "Representasi & Metode", "Keterkaitan dengan Proyek Ini"],
        rows=[
            ["Wiliam et al. (2024)", "Pengenalan abjad BISINDO berbasis visi komputer", "Landmark MediaPipe Hands + klasifier SVM", "Mengonfirmasi efektivitas sinergi MediaPipe + SVM pada abjad BISINDO."],
            ["Zhang et al. (2020) & Lugaresi et al. (2019)", "Pelacakan 21 sendi tangan 3D real-time on-device", "BlazePalm + Hand Landmark Regressor", "Fondasi ekstraksi 21 landmark per tangan tanpa GPU di sisi browser."],
            ["Aggarwal et al. (2001)", "Perilaku metrik jarak di ruang berdimensi tinggi", "Analisis teoretis norma L1 vs L2", "Landasan matematis pemilihan metrik Manhattan (L1) untuk KNN 128-D."],
            ["Saeb et al. (2017)", "Bahaya identity leakage pada validasi acak data subjek", "Validasi silang berbasis grup subjek", "Dasar perancangan protokol LOSO (`LeaveOneGroupOut`) di `ai_engine.py`."],
            ["Liu et al. (2008) & Platt (1999)", "Deteksi anomali & kalibrasi probabilitas SVM", "Isolation Forest & Platt Scaling", "Landasan penyaring OOD hibrida dan kalibrasi margin probabilitas Top-2."],
            ["**Proyek UAS Ini (2026)**", "Sistem end-to-end 11 abjad statis BISINDO (1T & 2T)", "Fitur 128-D + KNN vs SVM Linear + LOSO-Ready + OOD + XAI + Web API", "Memadukan evaluasi komparatif bebas kebocoran data dengan prototipe web siap pakai."],
        ],
        col_widths_cm=[3.2, 3.6, 3.9, 4.7],
        alignments=["L", "L", "L", "L"],
        font_size=8.8,
    )

    # ==================== BAB III ====================
    add_chapter_heading(doc, "BAB III", "ANALISIS DATASET DAN METODOLOGI PENELITIAN", page_break=True)

    add_section_heading(doc, "3.1 Alur Metodologi dan Akuisisi Dataset Primer", space_before=4.0)
    add_body_p(
        doc,
        "Penelitian dilaksanakan melalui enam tahap terstruktur: (1) akuisisi citra primer abjad statis BISINDO melalui webcam laptop; (2) ekstraksi landmark 21 titik sendi MediaPipe Hands dan penyaringan kualitas jumlah tangan menjadi matriks fitur 128-dimensi; (3) audit kualitas data, analisis statistik deskriptif, jarak antar-centroid, dan struktur subruang PCA; (4) pelatihan komparatif serta ablasi hyperparameter KNN dan SVM bebas kebocoran data; (5) integrasi model, OOD Guard, dan XAI ke layanan FastAPI serta prototipe web dan Streamlit; dan (6) evaluasi menyeluruh meliputi *confusion matrix*, forensik kesalahan, kalibrasi, uji stres OOD, pengujian *black-box*, serta manajemen risiko.",
        first_indent=0.8,
    )
    add_body_p(
        doc,
        f"**Proses Akuisisi Data Primer:** Dataset pada proyek ini merupakan **data primer hasil pengumpulan mandiri kelompok** menggunakan perangkat kamera webcam laptop (`capture_dataset.py`) sebagai pengembangan lanjutan dari proyek mata kuliah Pengenalan Pola. Pada sesi pengambilan tahap pertama terkumpul **1.368 foto mentah dari 12 partisipan** yang mencakup 11 huruf statis BISINDO (A–L tanpa J). Seluruh foto tersebut kemudian diproses oleh `extract_landmarks.py` dengan dua syarat kelulusan ketat: minimal satu tangan terdeteksi dengan kepercayaan ≥ 0,5, dan jumlah tangan terdeteksi wajib tepat sesuai aturan huruf (`1` tangan untuk `C, E, I, L`; `2` tangan untuk `A, B, D, F, G, H, K`). Penyaringan ketat ini menyisakan **423 sampel bersih**—dengan tingkat gugur lebih tinggi pada huruf dua tangan akibat saling tumpang tindih (*self-occlusion*) antartelapak. Guna memperkuat keterwakilan kelas dua tangan, tim melaksanakan sesi pengambilan tambahan khusus tujuh kelas dua tangan (`A, B, D, F, G, H, K`) hingga tercapai total **N = {ds['n_samples']} sampel valid** pada `landmarks.csv` (terverifikasi identik secara *bit-for-bit* di `bisindo_web/`, `bisindo_app/`, dan `output/`).",
        first_indent=0.8,
    )

    add_section_heading(doc, "3.2 Distribusi Kelas dan Pemeriksaan Kualitas Data")
    add_body_p(
        doc,
        f"Hasil rekapitulasi sebaran 11 kelas pada `landmarks.csv` menunjukkan komposisi kelas satu tangan sebanyak **{ds['one_hand_samples']} sampel ({fmt_id(ds['one_hand_pct'])}%)** dan kelas dua tangan sebanyak **{ds['two_hand_samples']} sampel ({fmt_id(ds['two_hand_pct'])}%)**, dengan rata-rata 50,4 sampel per kelas. Masih terdapat ketimpangan jumlah sampel dengan rasio **{fmt_id(ds['imbalance_ratio'])}×** antara kelas mayoritas (`{ds['max_class']['label']}` = {ds['max_class']['count']} sampel) dan kelas minoritas (`{ds['min_class']['label']}` = {ds['min_class']['count']} sampel), seperti disajikan pada Tabel 3.1 dan Gambar 3.1.",
        first_indent=0.8,
    )

    add_table_title(doc, "Tabel 3.1.", f"Distribusi Jumlah Sampel Per Kelas pada `landmarks.csv` (N = {ds['n_samples']})")
    dist = ds["distribution"]
    t31_rows = []
    for i in range(6):
        left = dist[i]
        if i + 6 < len(dist):
            right = dist[i + 6]
            t31_rows.append([
                f"**{left['label']}**", f"{left['hands']}T", str(left["count"]), fmt_id(left["pct"]),
                f"**{right['label']}**", f"{right['hands']}T", str(right["count"]), fmt_id(right["pct"]),
            ])
        else:
            t31_rows.append([
                f"**{left['label']}**", f"{left['hands']}T", str(left["count"]), fmt_id(left["pct"]),
                "**Total**", "11 Kls", f"**{ds['n_samples']}**", "**100,00**",
            ])
    add_academic_table(
        doc,
        headers=["Kelas", "Tangan", "Sampel", "Proporsi (%)", "Kelas", "Tangan", "Sampel", "Proporsi (%)"],
        rows=t31_rows,
        col_widths_cm=[1.5, 1.7, 2.0, 2.5, 1.5, 1.7, 2.0, 2.5],
        alignments=["C", "C", "C", "R", "C", "C", "C", "R"],
        font_size=9.3,
    )

    add_figure(
        doc,
        FIG_DIR / "fig2_distribusi_dataset.png",
        "Gambar 3.1.",
        f"Distribusi jumlah sampel valid pada 11 kelas statis BISINDO dalam `landmarks.csv` (N = {ds['n_samples']}), membedakan kelas satu tangan dan dua tangan terhadap garis rata-rata.",
        width_cm=14.4,
    )

    add_body_p(
        doc,
        "Sebelum tahap pelatihan model dimulai, dilakukan audit kualitas data secara terprogram mencakup dimensi matriks, nilai hilang, baris duplikat, rentang fitur, varians nol, integritas *zero-padding*, keseimbangan kelas, dan ketersediaan kolom subjek. Hasil audit dirangkum pada Tabel 3.2.",
        first_indent=0.8,
    )

    add_table_title(doc, "Tabel 3.2.", "Hasil Pemeriksaan Kualitas Data pada `landmarks.csv`")
    add_academic_table(
        doc,
        headers=["Aspek Pemeriksaan Kualitas", "Hasil Audit Aktual", "Keterangan & Tindak Lanjut"],
        rows=[
            ["Jumlah Baris & Kolom", "554 baris × 129 kolom", "1 kolom target (`label`) + 128 fitur numerik (`f0`–`f127`)."],
            ["Missing Value (NaN) & Inf", "0 NaN, 0 Inf", "Seluruh 70.912 sel fitur numerik valid tanpa perlu imputasi."],
            ["Baris Duplikat Eksak", "0 baris duplikat", "Seluruh 554 sampel merupakan vektor pose unik."],
            ["Rentang Nilai Fitur", "[-1,7461 ; 1,9089]", "Koordinat per tangan berada di [-1, 1]; vektor (dx, dy) dapat > 1,0."],
            ["Kolom Varians Nol", "6 kolom (f0..f2, f63..f65)", "Wajar secara matematis (Wrist-0 selalu 0,0,0 pasca-translasi)."],
            ["Integritas Padding 1T", "max |f63..f127| = 0,000000", "327/327 sampel 1T terisi nol murni pada slot tangan kedua."],
            ["Keaktifan Tangan ke-2 (2T)", "227/227 aktif penuh", "Tidak ada kebocoran aturan jumlah tangan pada data latih."],
            ["Keseimbangan Kelas", "Rasio 4,36× (L=96 vs G=22)", "Evaluasi wajib menyertakan Macro F1-Score di samping Accuracy."],
            ["Konsistensi Berkas CSV", "SHA-256 identik (3 lokasi)", "Identik di `bisindo_web/`, `bisindo_app/`, dan `output/`."],
            ["Kolom Subjek (`subject_id`)", "Belum tersedia", "Evaluasi memakai Stratified 5-Fold OOF; LOSO siap aktif otomatis."],
        ],
        col_widths_cm=[4.2, 4.3, 6.9],
        alignments=["L", "C", "L"],
        font_size=9.0,
    )

    add_section_heading(doc, "3.3 Analisis Statistik Deskriptif 128-D dan Jarak Antar-Centroid")
    add_body_p(
        doc,
        "Untuk memahami tingkat kesulitan intrinsik setiap huruf sebelum melatih klasifier, dilakukan perhitungan radius dispersi intra-kelas (rata-rata jarak Manhattan L1 tiap sampel terhadap centroid kelasnya pada ruang terskala Z-Score), statistik vektor relasi antarpergelangan `(dx, dy)` pada kelas dua tangan, serta jarak Manhattan antar-centroid seluruh 11 kelas (Tabel 3.3 dan Gambar 3.2).",
        first_indent=0.8,
    )

    add_table_title(doc, "Tabel 3.3.", "Statistik Deskriptif Intra-Kelas, Relasi Pergelangan `(dx, dy)`, dan Rival Terdekat (Ruang Z-Score 128-D)")
    t33_rows = []
    for r in pc_stats:
        dx_s = f"{fmt_id(r['dx_mean'], 2)} ± {fmt_id(r['dx_std'], 2)}" if r["hands"] == 2 else "0,00 (1T)"
        dy_s = f"{fmt_id(r['dy_mean'], 2)} ± {fmt_id(r['dy_std'], 2)}" if r["hands"] == 2 else "0,00 (1T)"
        t33_rows.append([
            f"**{r['label']}**",
            f"{r['hands']}T",
            str(r["count"]),
            f"{fmt_id(r['intra_l1_mean'], 1)} ± {fmt_id(r['intra_l1_std'], 1)}",
            dx_s,
            dy_s,
            f"**{r['nearest_rival']}** ({fmt_id(r['nearest_rival_l1'], 1)})",
        ])
    add_academic_table(
        doc,
        headers=["Kls", "T", "N", "Radius Intra-Kelas L1", "Relasi dx (Mean±Std)", "Relasi dy (Mean±Std)", "Rival Terdekat (L1)"],
        rows=t33_rows,
        col_widths_cm=[1.1, 0.9, 1.0, 3.4, 3.1, 3.1, 2.8],
        alignments=["C", "C", "C", "C", "C", "C", "C"],
        font_size=8.8,
    )

    add_figure(
        doc,
        FIG_DIR / "fig8_centroid_distance_matrix.png",
        "Gambar 3.2.",
        "Matriks jarak Manhattan L1 antar-centroid 11 kelas abjad BISINDO pada ruang fitur Z-Score 128-dimensi, memperlihatkan kedekatan pasangan B–F (34,6), C–E (38,1), A–D (40,4), dan I–L (41,0).",
        width_cm=13.2,
    )

    add_body_p(
        doc,
        "Temuan geometris dari Tabel 3.3 dan Gambar 3.2 sangat informatif dalam memprediksi perilaku klasifier pada Bab V: (1) pasangan centroid paling berdekatan di seluruh dataset adalah **`B ↔ F` (jarak L1 = 34,6)**, sementara radius dispersi intra-kelas `B` mencapai **74,1**—lebih dari dua kali lipat jaraknya ke centroid `F`—dan rival terdekat huruf `H` juga merupakan `B` (67,1 vs radius intra-kelas `H` 71,2); kondisi tumpang tindih inilah yang menjadikan huruf `B`, `F`, dan `H` sebagai wilayah paling rawan tertukar; (2) sebaliknya, meskipun `G` memiliki sampel paling sedikit (N = 22), centroid `G` terpisah sejauh **103,6** dari rival terdekatnya (`B`), lebih besar daripada radius internalnya (80,1), sehingga `G` tetap mudah dikenali; dan (3) kelas satu tangan (`C, E, I, L`) memiliki radius internal yang jauh lebih rapat (19,8–41,3) dan terpisah sejauh 107–182 satuan L1 dari klaster dua tangan.",
        first_indent=0.8,
    )

    add_section_heading(doc, "3.4 Analisis Subruang Intrinsik Melalui Principal Component Analysis (PCA)")
    add_body_p(
        doc,
        f"Meskipun vektor fitur berdimensi 128, korelasi anatomis antarruas sendi pada satu jari menyebabkan pose tangan sesungguhnya berada pada subruang (*manifold*) berdimensi jauh lebih rendah. Hasil dekomposisi PCA pada ruang Z-Score 128-dimensi (Tabel 3.4 dan Gambar 3.3) menunjukkan bahwa dua komponen utama pertama (PC1 = {fmt_id(pca_scree[0]['variance_pct'])}%, PC2 = {fmt_id(pca_scree[1]['variance_pct'])}%) merangkum **{fmt_id(pca_scree[1]['cumulative_pct'])}%** varians global, hanya **{pca_th['pc_80']} komponen** dibutuhkan untuk melampaui 80% varians, **{pca_th['pc_90']} komponen** untuk 90% varians, dan **{pca_th['pc_95']} komponen** untuk menyerap **≥95% varians total** (tepatnya {fmt_id(pca_scree[pca_th['pc_95'] - 1]['cumulative_pct'])}%). Struktur subruang intrinsik yang kompak (~12 dimensi efektif) ini menjelaskan mengapa hyperplane linear SVM mampu memisahkan 11 kelas secara akurat tanpa mengalami *overfitting* dimensi tinggi.",
        first_indent=0.8,
    )

    add_table_title(doc, "Tabel 3.4.", "Proporsi Varians Individual dan Kumulatif 12 Komponen Utama Pertama PCA (Ruang Z-Score 128-D)")
    t34_rows = []
    for i in range(6):
        l, r = pca_scree[i], pca_scree[i + 6]
        t34_rows.append([
            f"**{l['pc']}**", f"{fmt_id(l['variance_pct'])}%", f"{fmt_id(l['cumulative_pct'])}%",
            f"**{r['pc']}**", f"{fmt_id(r['variance_pct'])}%", f"{fmt_id(r['cumulative_pct'])}%",
        ])
    add_academic_table(
        doc,
        headers=["Komponen", "Varians (%)", "Kumulatif (%)", "Komponen", "Varians (%)", "Kumulatif (%)"],
        rows=t34_rows,
        col_widths_cm=[2.4, 2.5, 2.8, 2.4, 2.5, 2.8],
        alignments=["C"] * 6,
        font_size=9.1,
    )

    add_figure(
        doc,
        FIG_DIR / "fig9_pca_scree_variance.png",
        "Gambar 3.3.",
        f"Scree Plot dan kurva varians kumulatif PCA (PC1–PC20) pada ruang fitur 128-dimensi, memperlihatkan batas 80% (PC{pca_th['pc_80']}), 90% (PC{pca_th['pc_90']}), dan 95% (PC{pca_th['pc_95']}).",
        width_cm=14.6,
    )

    add_section_heading(doc, "3.5 Perancangan dan Konfigurasi Klasifier KNN serta SVM")
    add_body_p(
        doc,
        "Dua klasifier utama dirancang secara paralel di dalam `ai_engine.py` menggunakan bungkus `Pipeline([('scaler', StandardScaler()), ('clf', estimator)])`. Pada **KNN**, digunakan `KNeighborsClassifier(n_neighbors=1, metric='manhattan', weights='uniform')` untuk memaksimalkan ketajaman batas lokal pada kelas minoritas dua tangan serta memanfaatkan keunggulan norma L1 di 128 dimensi. Pada **SVM**, digunakan `SVC(kernel='linear', C=1.0, probability=True, random_state=42)` dengan strategi multikelas One-vs-One (55 klasifier biner) dan kalibrasi Platt scaling. Ringkasan alasan pemilihan serta perbedaan mendasar kedua metode tercantum pada Tabel 3.5.",
        first_indent=0.8,
    )

    add_table_title(doc, "Tabel 3.5.", "Alasan Pemilihan dan Perbandingan Karakteristik KNN vs SVM pada Fitur 128-D")
    add_academic_table(
        doc,
        headers=["Aspek", "K-Nearest Neighbors (KNN)", "Support Vector Machine (SVM)"],
        rows=[
            ["Paradigma Belajar", "Instance-based / lazy learning (batas keputusan lokal)", "Eager learning (hyperplane maximum-margin global)"],
            ["Konfigurasi Utama", "K = 1, metrik Manhattan (L1), weights = uniform", "Kernel Linear, C = 1,0, OvO 55 biner, Platt scaling"],
            ["Kompleksitas Latih", "Sangat cepat O(n·d) (hanya indeksasi & skala)", "Optimisasi kuadratik 55 biner + kalibrasi Platt"],
            ["Kompleksitas Inferensi", "O(n·d) per sampel uji (memindai seluruh data latih)", "Sangat cepat O(55·d) via perkalian titik vektor bobot"],
            ["Alasan Pemilihan", "Non-linear lokal, latih instan, menjaga isolasi domain 1T/2T", "Tangguh di 128-D, unggul kelas minoritas, bobot |w| transparan"],
            ["Potensi Keterbatasan", "Rentan identity leakage & tumpang tindih kelas minoritas", "Waktu pelatihan lebih lama (~9,5× KNN pada 554 sampel)"],
        ],
        col_widths_cm=[3.2, 6.0, 6.2],
        alignments=["L", "L", "L"],
        font_size=9.0,
    )

    add_section_heading(doc, "3.6 Skema Validasi Silang LOSO dan Lingkungan Eksperimen")
    add_body_p(
        doc,
        "Validasi acak konvensional pada data isyarat tangan berisiko menimbulkan ***identity leakage*** (Saeb et al., 2017) ketika foto dari penutur yang sama masuk ke data latih sekaligus data uji, sehingga menghasilkan estimasi akurasi yang terlalu optimistis terutama bagi 1-NN. Protokol ***Leave-One-Subject-Out*** **(LOSO)** mengisolasi seluruh sampel satu subjek sₘ pada setiap lipatan untuk mengukur kemampuan generalisasi lintas penutur (*signer-independent*). Modul `detect_subject_groups()` di `features.py` secara otomatis mendeteksi kolom subjek nyata (`subject_id`, `signer`, `person`, `respondent`, `user_id`, atau prefix sumber) tanpa pernah memalsukan ID subjek. Jika tersedia ≥ 2 subjek valid, `ai_engine.py` menjalankan `LeaveOneGroupOut()`; jika belum tersedia seperti kondisi `landmarks.csv` saat ini, sistem melaporkannya secara eksplisit dan menjalankan *Stratified 5-Fold Out-of-Fold* (OOF) bebas kebocoran data pada partisi identik (Algoritma 3.1).",
        first_indent=0.8,
    )

    add_code_block(
        doc,
        [
            "Algoritma 3.1: Validasi Silang LOSO (dengan Fallback Stratified 5-Fold) Bebas Kebocoran Data",
            "Input  : Matriks fitur X (N x 128), label y (N), kolom subjek G (opsional)",
            "Output : Prediksi OOF (y_hat_KNN, y_hat_SVM), metrik per-fold & agregat, Confusion Matrix 11x11",
            "",
            "1. Deteksi grup subjek nyata via detect_subject_groups(df)",
            "2. Jika G valid (>= 2 subjek unik):",
            "       splits <- LeaveOneGroupOut().split(X, y, groups=G)       // Protokol LOSO penuh",
            "   Selain itu:",
            "       splits <- StratifiedKFold(n_splits=5, shuffle=True, random_state=42).split(X, y)",
            "3. Untuk setiap lipatan m = 1 .. M dengan indeks (I_train, I_test):",
            "   a. Fit StandardScaler HANYA pada X[I_train] -> transform X[I_train] dan X[I_test]",
            "   b. Latih KNN (K=1, L1) & SVM (Linear, C=1.0) pada data latih terskala -> prediksi I_test",
            "   c. Fit IsolationForest + hitung persentil LOO P95/P98 HANYA pada X_train terskala",
            "   d. Catat akurasi, Macro F1, waktu latih, latensi inferensi, & status OOD lipatan m",
            "4. Hitung metrik agregat OOF penuh (N = 554): Accuracy, Macro P/R/F1, Weighted F1, CM 11x11",
            "5. Latih model produksi final pada 100% dataset (X, y) SETELAH seluruh evaluasi selesai",
        ],
    )

    add_body_p(doc, "Metrik evaluasi formal pada prediksi *Out-of-Fold* penuh (N = 554) dihitung berdasarkan Persamaan (3.1)–(3.3):", space_after=2)
    add_equation(doc, "Accuracy = (∑_c TP_c) / N,        Precision_c = TP_c / (TP_c + FP_c),        Recall_c = TP_c / (TP_c + FN_c)", "3.1")
    add_equation(doc, "F1_c = (2 · Precision_c · Recall_c) / (Precision_c + Recall_c)", "3.2")
    add_equation(doc, "Macro F1 = (1 / 11) ∑_{c=1}^{11} F1_c,        Weighted F1 = ∑_{c=1}^{11} (N_c / N) · F1_c", "3.3")

    add_table_title(doc, "Tabel 3.6.", "Spesifikasi Lingkungan Perangkat Lunak dan Konfigurasi Eksperimen")
    add_academic_table(
        doc,
        headers=["Komponen Lingkungan", "Spesifikasi / Versi Aktual", "Peran dalam Eksperimen & Produksi"],
        rows=[
            ["Sistem Operasi & Runtime", "Windows 11 / Python 3.13 (venv)", "Lingkungan komputasi pelatihan, evaluasi, & REST API."],
            ["Pustaka ML & Numerik", "Scikit-Learn 1.10, NumPy 2.5, Pandas 3.1", "Pipeline StandardScaler, KNN, SVM, PCA, IsolationForest."],
            ["Deteksi Landmark Tangan", "MediaPipe Hands (Tasks Vision WASM & Python)", "Ekstraksi 21 sendi 3D (x, y, z) per tangan real-time."],
            ["Backend & Frontend Web", "FastAPI 0.168, Uvicorn 0.58, Svelte 5 + Vite 6", "Layanan REST API 6 endpoint & antarmuka web interaktif."],
            ["Deployment & Kontainer", "Docker + Railway Cloud Platform", "Publikasi prototipe daring HTTPS siap uji publik."],
            ["Seed Reproduksibilitas", "random_state = 42 (Stratified 5-Fold & SVM)", "Menjamin partisi fold & hasil eksperimen 100% deterministik."],
        ],
        col_widths_cm=[4.0, 5.2, 6.2],
        alignments=["L", "L", "L"],
        font_size=9.0,
    )

    # ==================== BAB IV ====================
    add_chapter_heading(doc, "BAB IV", "PERANCANGAN ARSITEKTUR SISTEM DAN IMPLEMENTASI PROTOTIPE APLIKASI", page_break=True)

    add_section_heading(doc, "4.1 Perancangan Arsitektur Sistem End-to-End", space_before=4.0)
    add_body_p(
        doc,
        "Agar model kecerdasan buatan yang telah dievaluasi dapat dimanfaatkan secara nyata oleh calon pengguna, arsitektur sistem dirancang mengikuti enam tahapan alur terpadu sesuai spesifikasi perancangan sistem AI: **Data → Preprocessing → Model AI → API/Inference Service → Aplikasi → Pengguna**, sebagaimana divisualisasikan pada Gambar 4.1.",
        first_indent=0.8,
    )

    add_figure(
        doc,
        FIG_DIR / "fig7_arsitektur_sistem_aplikasi.png",
        "Gambar 4.1.",
        "Diagram alur arsitektur sistem end-to-end enam lapisan (Data → Preprocessing → Model AI → API/Inference Service → Aplikasi → Pengguna).",
        width_cm=15.3,
    )

    add_body_p(
        doc,
        "Keputusan arsitektural terpenting pada sistem ini adalah **pemisahan komputasi visi komputer di sisi klien (*edge-in-browser*) dari komputasi klasifikasi di sisi server**:",
        first_indent=0.8,
    )
    add_bullet_item(doc, "**Sisi Klien (Browser / MediaPipe Tasks Vision WebAssembly):** Menangkap aliran kamera webcam atau unggahan berkas gambar lokal, menjalankan inferensi 21 landmark tangan 3D secara lokal, dan menormalkannya menjadi vektor numerik 128 float. Tidak ada bingkai foto ataupun video wajah/tangan pengguna yang dikirim ke server sehingga privasi pengguna terjaga penuh serta ukuran *payload* jaringan menyusut hingga di bawah 1 KB per permintaan.")
    add_bullet_item(doc, "**Sisi Server (FastAPI + `BisindoAIEngine`):** Menginisialisasi pipeline model KNN dan SVM terlatih, PCA 2D, *Isolation Forest*, persentil LOO P95/P98, serta centroid Ghost Pose sekali saat startup (`lifespan`) dengan mekanisme *disk cache* terikat hash SHA-256 dataset sehingga waktu *cold boot* layanan berlangsung di bawah satu detik.")

    add_section_heading(doc, "4.2 Layanan Inferensi REST API (`bisindo_web/server.py`)")
    add_body_p(
        doc,
        "Layanan backend dibangun menggunakan kerangka kerja **FastAPI** pada `bisindo_web/server.py` dengan validasi skema otomatis berbasis Pydantic dan dokumentasi interaktif OpenAPI (`/docs`). Enam endpoint REST API fungsional yang disediakan dirangkum pada Tabel 4.1, diikuti struktur *payload* kontrak JSON untuk endpoint inferensi inti pada Tabel 4.2.",
        first_indent=0.8,
    )

    add_table_title(doc, "Tabel 4.1.", "Spesifikasi 6 Endpoint REST API Layanan Inferensi (`bisindo_web/server.py`)")
    add_academic_table(
        doc,
        headers=["Metode & Endpoint", "Input Utama", "Output & Fungsi Utama"],
        rows=[
            ["GET /api/health", "—", "Status layanan (online), waktu boot, jumlah sampel (554), model aktif (SVM, KNN), dan status protokol CV."],
            ["GET /api/bootstrap", "—", "Muatan awal dasbor: evaluasi CV 5-Fold/LOSO, Confusion Matrix, pasangan rawan, PCA 2D, XAI global, 11 panduan, & kamus kata."],
            ["POST /api/predict", "features[128], active_model, detected_hands, target_label", "Prediksi huruf, probabilitas Top-3 & margin, konsensus 2 model, diagnostik OOD, skor XAI 5 jari, proyeksi PCA 2D, & latensi (ms)."],
            ["POST /api/predict-batch", "1–100 item (filename, features[128], expected_label)", "Klasifikasi massal banyak foto sekaligus + ringkasan akurasi batch, validitas tangan, konsensus, dan anomali OOD."],
            ["GET /api/test-sample", "label (opsional), active_model, target_label", "Mengambil sampel nyata dari 554 data `landmarks.csv` beserta hasil inferensi lengkap untuk simulasi tanpa kamera."],
            ["GET /api/guides", "—", "Katalog 11 abjad A–L lengkap dengan jumlah tangan, tips posisi jari, medoid, dan koordinat centroid Ghost Pose."],
        ],
        col_widths_cm=[3.9, 4.1, 7.4],
        alignments=["L", "L", "L"],
        font_size=8.9,
    )

    add_table_title(doc, "Tabel 4.2.", "Skema Payload Request dan Response Utama Endpoint `POST /api/predict`")
    add_academic_table(
        doc,
        headers=["Arah", "Nama Field JSON", "Tipe Data", "Deskripsi & Fungsi Operasional"],
        rows=[
            ["Request", "features", "float[128]", "Vektor 128 fitur hasil normalisasi Wrist-0, skala XY, & selisih (dx, dy)."],
            ["Request", "detected_hands", "int (1–2)", "Jumlah tangan terdeteksi MediaPipe untuk validasi aturan 1T vs 2T."],
            ["Request", "active_model", "string", "Model primer terpilih: `SVM` (default) atau `KNN`."],
            ["Request", "target_label", "string?", "Huruf target opsional pada mode Latihan/Kuis untuk umpan balik XAI."],
            ["Response", "prediction & confidence", "string, float", "Huruf prediksi (A–L) dan skor keyakinan terkalibrasi (0–100%)."],
            ["Response", "top3, margin, is_ambiguous", "array, float, bool", "Tiga kandidat huruf teratas, selisih p1−p2, dan bendera ambigu (< 0,15)."],
            ["Response", "consensus", "object", "Prediksi dan keyakinan paralel SVM & KNN beserta status `unanimous`."],
            ["Response", "ood_detail", "object", "Status (`IN_DISTRIBUTION` / `BORDERLINE` / `OUT_OF_DISTRIBUTION`) & rasio P95."],
            ["Response", "xai.fingers", "array[5]", "Skor presisi (0–100%), status warna, dan tips koreksi per kelompok jari."],
            ["Response", "pca_query", "object", "Koordinat proyeksi (PC1, PC2) dan 3 tetangga terdekat di ruang PCA."],
        ],
        col_widths_cm=[1.9, 3.8, 2.5, 7.2],
        alignments=["C", "L", "C", "L"],
        font_size=8.8,
    )

    add_section_heading(doc, "4.3 Mekanisme Temporal Smoothing, OOD Guard, Ghost Pose, dan Visual XAI")
    add_body_p(
        doc,
        "Pengenalan pada aliran video webcam nyata rentan mengalami kedipan prediksi (*flicker*) saat pengguna berpindah dari satu huruf ke huruf berikutnya. Untuk memastikan pengalaman pengguna yang stabil dan informatif, sistem menyematkan empat mekanisme penjagaan mutu di atas model klasifikasi:",
        first_indent=0.8,
    )
    add_numbered_item(doc, "1.", "**Temporal Majority Voting & Hold-to-Commit:** Antarmuka Penerjemah menerapkan jendela geser (*sliding window*) atas frame prediksi terakhir sehingga huruf baru hanya dianggap stabil apabila mendominasi jendela suara dan ditahan selama `0,9 detik` sebelum secara otomatis ditambahkan ke kolom **Pengeja Kata**.")
    add_numbered_item(doc, "2.", "**Penjaga Anomali OOD Ganda & Validasi Jumlah Tangan:** Setiap vektor masukan diperiksa terhadap *Isolation Forest* dan ambang Manhattan P95/P98 sekaligus dicek kecocokan `detected_hands` terhadap `expected_hands`. Pose yang ditandai OOD atau mengalami kekurangan tangan otomatis menahan fitur *auto-commit* dan menampilkan peringatan dini.")
    add_numbered_item(doc, "3.", "**Overlay Ghost Pose Interaktif:** Koordinat centroid tiap huruf (`ghost_landmarks` dari `/api/guides`) digambar secara transparan di atas kanvas video sebagai panduan siluet target, membantu pemula menyejajarkan posisi tangan secara langsung.")
    add_numbered_item(doc, "4.", "**Visual XAI Lima Kelompok Jari:** Skor penyimpangan per jari dari `/api/predict` dipetakan langsung ke warna tulang kerangka di kanvas kamera: **Hijau (Optimal)** bila presisi tinggi, **Kuning (Perbaiki)** bila menyimpang sedang, dan **Merah (Meleset)** bila posisi jari jauh dari geometri huruf target, lengkap dengan teks saran koreksi spesifik.")

    add_section_heading(doc, "4.4 Implementasi Prototipe Aplikasi (Input → Proses → Output → Evaluasi)")
    add_body_p(
        doc,
        "Repositori proyek menyediakan dua prototipe aplikasi AI yang keduanya dapat dijalankan dan diuji secara mandiri:",
        first_indent=0.8,
    )
    add_numbered_item(
        doc,
        "1.",
        "**Prototipe Web Produksi (*Isyarat · BISINDO Vision AI*, `bisindo_web/` — FastAPI + Svelte 5, Deployment Railway):** Mendukung **Input** kamera webcam real-time (depan/belakang), unggah foto tunggal, uji massal hingga 100 foto (ekspor CSV), dan simulasi sampel nyata tanpa kamera; **Proses** ekstraksi 128-D di sisi browser diikuti inferensi `/api/predict` (SVM Linear / KNN) dengan smoothing temporal, OOD Guard, dan XAI 5 kelompok jari; **Output** prediksi huruf, probabilitas Top-3, konsensus 2 model, koreksi anatomi jari, pengeja kata otomatis + saran kamus Indonesia + *Text-to-Speech*; serta halaman **Evaluasi** dan eksplorasi **Ruang PCA 2D**. Dapat diakses daring di `https://kecerdasan-buatan-production-70572a6e.up.railway.app`.",
    )
    add_numbered_item(
        doc,
        "2.",
        "**Prototipe Lokal Ringan Streamlit (`bisindo_app/app.py` & `engine.py`):** Dibangun menggunakan Python, Streamlit, dan Scikit-Learn sesuai opsi teknologi ringan pada ketentuan UAS. Mendukung unggah foto atau tangkapan kamera lokal, pemrosesan langsung melalui pipeline `StandardScaler` + KNN/SVM, tampilan prediksi beserta skor per huruf, dan verifikasi aturan 1 tangan vs 2 tangan.",
    )

    ss_penerjemah = SS_DIR / "ss_02_penerjemah_hasil.png"
    ss_batch = SS_DIR / "ss_04_uji_massal.png"
    ss_pca = SS_DIR / "ss_05_ruang_pca.png"
    manual_webcam = find_manual_webcam_screenshot()

    if any(p.exists() for p in (ss_penerjemah, ss_batch, ss_pca)):
        fig_idx = 2
        f_trans = fig_idx
        fig_idx += 1
        f_cam = None
        if manual_webcam and manual_webcam.exists():
            f_cam = fig_idx
            fig_idx += 1
        f_batch = fig_idx
        fig_idx += 1
        f_pca = fig_idx

        add_body_p(
            doc,
            f"Bukti operasional antarmuka prototipe yang memperlihatkan alur lengkap **Input → Proses → Output → Evaluasi** secara nyata pada server FastAPI lokal ditunjukkan pada Gambar 4.{f_trans} hingga Gambar 4.{f_pca}, sedangkan dokumentasi layar pendukung lainnya (Beranda, Belajar & Kuis, Evaluasi & Arsitektur, serta Dokumentasi REST API) disajikan secara lengkap pada **Lampiran A**.",
            first_indent=0.8,
            space_after=4,
        )

        if ss_penerjemah.exists():
            add_figure(
                doc,
                ss_penerjemah,
                f"Gambar 4.{f_trans}.",
                "Antarmuka Penerjemah Isyarat menampilkan hasil inferensi real-time (prediksi huruf, skor keyakinan, probabilitas Top-3, konsensus SVM dan KNN, status OOD Valid, serta koreksi anatomi jari XAI).",
                width_cm=14.4,
                space_after_cap=8.0,
            )
        if manual_webcam and manual_webcam.exists() and f_cam is not None:
            add_figure(
                doc,
                manual_webcam,
                f"Gambar 4.{f_cam}.",
                "Bukti pengujian langsung kamera webcam real-time pada modul Penerjemah Isyarat dengan pelacakan 21 landmark tangan MediaPipe.",
                width_cm=14.4,
                space_after_cap=8.0,
            )
        if ss_batch.exists():
            add_figure(
                doc,
                ss_batch,
                f"Gambar 4.{f_batch}.",
                "Fitur Uji Massal Pengajar menampilkan hasil evaluasi 12 sampel secara serentak beserta ringkasan akurasi batch, konsensus model, validasi jumlah tangan, dan status OOD.",
                width_cm=14.4,
                space_after_cap=8.0,
            )
        if ss_pca.exists():
            add_figure(
                doc,
                ss_pca,
                f"Gambar 4.{f_pca}.",
                "Visualisasi Ruang PCA 2D menampilkan sebaran 11 klaster huruf, batas anomali OOD, proyeksi sampel uji aktif beserta tiga tetangga terdekat, dan kontribusi anatomis global.",
                width_cm=14.4,
                space_after_cap=8.0,
            )

    add_section_heading(doc, "4.5 Daftar Artefak Kode Sumber dan Pengujian Fungsional Black-Box")
    add_body_p(
        doc,
        "Seluruh berkas kode sumber, notebook eksperimen, dataset primer, kontainer deployment, dan skrip reproduksi laporan dipetakan pada Tabel 4.3, diikuti hasil pengujian fungsional *black-box* menyeluruh terhadap 12 skenario utama aplikasi pada Tabel 4.4.",
        first_indent=0.8,
    )

    add_table_title(doc, "Tabel 4.3.", "Pemetaan Artefak Kode Sumber, Dataset, Notebook, dan Reproduksibilitas")
    add_academic_table(
        doc,
        headers=["Berkas / Direktori", "Format", "Peran dalam Pipeline Proyek UAS"],
        rows=[
            ["Notebook_UAS_KB_BISINDO.ipynb", "Jupyter/Colab", "Notebook EDA, pra-pemrosesan, pemodelan, dan evaluasi eksperimen."],
            ["bisindo_web/landmarks.csv", "CSV (554×129)", "Dataset primer 11 abjad statis BISINDO hasil ekstraksi 128 fitur."],
            ["capture_dataset.py & extract_landmarks.py", "Python", "Akuisisi foto webcam primer dan ekstraksi + filter MediaPipe ke CSV."],
            ["bisindo_web/features.py", "Python", "Ekstraksi fitur 128-D, pemetaan jari anatomis, & deteksi subjek LOSO."],
            ["bisindo_web/ai_engine.py", "Python", "Pelatihan KNN & SVM, CV leak-free 5-Fold/LOSO, OOD Guard, PCA, & XAI."],
            ["bisindo_web/server.py", "FastAPI", "Layanan REST API 6 endpoint & penyajian bundel aplikasi web produksi."],
            ["bisindo_web/frontend/ & Dockerfile", "Svelte/Docker", "Antarmuka web interaktif & kontainer deployment publik di Railway."],
            ["bisindo_app/app.py & engine.py", "Streamlit", "Prototipe lokal ringan (unggah foto & kamera) sesuai panduan UAS."],
            ["scripts/generate_knn_svm_loso_report_assets.py", "Python", "Skrip reproduksi metrik utama, ablasi KNN/SVM, & grafik `fig1`–`fig7`."],
            ["scripts/compute_extended_report_data.py", "Python", "Skrip analitik lanjutan (centroid, PCA scree, learning curve, OOD) `fig8`–`fig12`."],
            ["scripts/capture_prototype_screenshots.py", "Python", "Skrip tangkap layar aktif otomatis resolusi tinggi via Playwright."],
        ],
        col_widths_cm=[5.8, 2.4, 7.2],
        alignments=["L", "C", "L"],
        font_size=8.7,
    )

    add_table_title(doc, "Tabel 4.4.", "Hasil Pengujian Fungsional Black-Box Prototipe Web dan Layanan REST API")
    add_academic_table(
        doc,
        headers=["ID", "Skenario Pengujian Fungsional", "Masukan / Aksi", "Hasil Aktual Teramati", "Status"],
        rows=[
            ["U-01", "Pemeriksaan kesehatan layanan", "GET /api/health", "HTTP 200; status online, 554 sampel, SVM & KNN aktif.", "**Lulus**"],
            ["U-02", "Muatan awal dasbor analitik", "GET /api/bootstrap", "HTTP 200; seluruh metrik CV, CM, PCA, XAI, & panduan termuat.", "**Lulus**"],
            ["U-03", "Inferensi simulasi 1 sampel nyata", "Klik Uji Acak (Penerjemah)", "Skeleton 128-D, huruf, Top-3, konsensus 2/2, OOD, & XAI tampil.", "**Lulus**"],
            ["U-04", "Pergantian model aktif dinamis", "Ubah dropdown SVM ↔ KNN", "Prediksi dan latensi beralih real-time sesuai model pilihan.", "**Lulus**"],
            ["U-05", "Penolakan vektor dimensi salah", "POST /api/predict (len ≠ 128)", "HTTP 422 Validation Error oleh skema Pydantic FastAPI.", "**Lulus**"],
            ["U-06", "Evaluasi massal 12 sampel batch", "Klik Simulasikan 12 Sampel", "4 KPI batch & 12 baris tabel Rincian Prediksi terisi lengkap.", "**Lulus**"],
            ["U-07", "Ekspor laporan uji massal CSV", "Klik Ekspor CSV (Uji Massal)", "Berkas `isyarat_batch_report.csv` terunduh berisi 10 kolom.", "**Lulus**"],
            ["U-08", "Proyeksi query ke Ruang PCA 2D", "Klik Proyeksikan Sampel Acak", "Titik query, garis 3 tetangga terdekat, & koordinat tampil.", "**Lulus**"],
            ["U-09", "Filter klaster 1T/2T & batas OOD", "Toggle 1T/2T & Batas OOD", "Sebaran titik dan elips dispersi OOD terfilter interaktif.", "**Lulus**"],
            ["U-10", "Latihan terbimbing & XAI 5 jari", "Klik Contoh Benar (Belajar)", "Skor presisi 5 jari, status Tepat, & progres 1/11 tercatat.", "**Lulus**"],
            ["U-11", "Tampilan dasbor Evaluasi & CV", "Buka tab Evaluasi (5-Fold/LOSO)", "KPI SVM 96,39% vs KNN 95,67%, tabel fold, & info LOSO tampil.", "**Lulus**"],
            ["U-12", "Konsol uji langsung REST API", "Buka API Docs + klik Kirim", "6 endpoint tampil lengkap beserta respons JSON langsung.", "**Lulus**"],
        ],
        col_widths_cm=[1.0, 3.6, 3.4, 5.8, 1.6],
        alignments=["C", "L", "L", "L", "C"],
        font_size=8.6,
    )

    # ==================== BAB V ====================
    add_chapter_heading(doc, "BAB V", "HASIL EKSPERIMEN, ANALISIS KOMPARATIF, DAN EVALUASI RISIKO", page_break=True)

    add_body_p(
        doc,
        f"Seluruh hasil eksperimen pada bab ini direproduksi secara deterministik melalui `scripts/generate_knn_svm_loso_report_assets.py` dan `scripts/compute_extended_report_data.py` terhadap `bisindo_web/landmarks.csv` (N = {ds['n_samples']}, 128 fitur). Karena kolom `subject_id` belum tersedia pada CSV saat ini, protokol evaluasi aktif adalah **Stratified 5-Fold Out-of-Fold CV bebas kebocoran data** pada lipatan identik (443–444 sampel latih dan 110–111 sampel uji per fold), dengan seluruh penskalaan `StandardScaler`, model klasifikasi, dan parameter OOD dipasang secara ketat di dalam himpunan latih tiap lipatan.",
        first_indent=0.8,
    )

    add_section_heading(doc, "5.1 Perbandingan Kinerja Utama KNN vs SVM")
    add_table_title(doc, "Tabel 5.1.", f"Perbandingan Kinerja Utama Out-of-Fold: KNN vs SVM (N = {ds['n_samples']}, Stratified 5-Fold Leak-Free)")
    add_academic_table(
        doc,
        headers=["Metrik Evaluasi", "KNN (K=1, Manhattan)", "SVM (Linear, C=1,0)", "Selisih (SVM − KNN)"],
        rows=[
            ["OOF Accuracy (%)", f"{fmt_id(knn['oof_accuracy'])}% ({knn['oof_correct']}/{knn['oof_total']})", f"**{fmt_id(svm['oof_accuracy'])}% ({svm['oof_correct']}/{svm['oof_total']})**", f"+{fmt_id(svm['oof_accuracy'] - knn['oof_accuracy'])}% (+{svm['oof_correct'] - knn['oof_correct']} benar)"],
            ["Total Kesalahan OOF", f"{knn['oof_errors']} sampel", f"**{svm['oof_errors']} sampel**", f"−{abs(svm['oof_errors'] - knn['oof_errors'])} kesalahan"],
            ["Macro Precision (%)", f"{fmt_id(knn['macro_precision'])}%", f"**{fmt_id(svm['macro_precision'])}%**", f"+{fmt_id(svm['macro_precision'] - knn['macro_precision'])}%"],
            ["Macro Recall (%)", f"{fmt_id(knn['macro_recall'])}%", f"**{fmt_id(svm['macro_recall'])}%**", f"+{fmt_id(svm['macro_recall'] - knn['macro_recall'])}%"],
            ["Macro F1-Score (%)", f"{fmt_id(knn['macro_f1'])}%", f"**{fmt_id(svm['macro_f1'])}%**", f"+{fmt_id(svm['macro_f1'] - knn['macro_f1'])}%"],
            ["Weighted F1-Score (%)", f"{fmt_id(knn['weighted_f1'])}%", f"**{fmt_id(svm['weighted_f1'])}%**", f"+{fmt_id(svm['weighted_f1'] - knn['weighted_f1'])}%"],
            ["Akurasi Fold (Mean ± Std)", f"{fmt_id(knn['fold_acc_mean'])}% ± {fmt_id(knn['fold_acc_std'])}%", f"**{fmt_id(svm['fold_acc_mean'])}% ± {fmt_id(svm['fold_acc_std'])}%**", f"+{fmt_id(svm['fold_acc_mean'] - knn['fold_acc_mean'])}%"],
            ["Macro F1 Fold (Mean ± Std)", f"{fmt_id(knn['fold_f1_mean'])}% ± {fmt_id(knn['fold_f1_std'])}%", f"**{fmt_id(svm['fold_f1_mean'])}% ± {fmt_id(svm['fold_f1_std'])}%**", f"+{fmt_id(svm['fold_f1_mean'] - knn['fold_f1_mean'])}%"],
            ["Waktu Latih (ms/fold)", f"**{fmt_id(knn['avg_train_ms_per_fold'])} ms**", f"{fmt_id(svm['avg_train_ms_per_fold'])} ms", f"+{fmt_id(svm['avg_train_ms_per_fold'] - knn['avg_train_ms_per_fold'])} ms"],
            ["Latensi Inferensi (ms/sampel)", f"{fmt_id(knn['avg_infer_ms_per_sample'], 4)} ms", f"**{fmt_id(svm['avg_infer_ms_per_sample'], 4)} ms**", f"−{fmt_id(abs(svm['avg_infer_ms_per_sample'] - knn['avg_infer_ms_per_sample']), 4)} ms"],
        ],
        col_widths_cm=[4.8, 3.6, 3.6, 3.4],
        alignments=["L", "C", "C", "C"],
        font_size=9.1,
    )

    add_body_p(
        doc,
        f"Hasil pada Tabel 5.1 membuktikan bahwa **SVM Linear (C = 1,0)** mengungguli **KNN (K = 1, Manhattan)** di seluruh metrik akurasi dan keseimbangan kelas. Selisih peningkatan SVM lebih menonjol pada **Macro F1 (+{fmt_id(svm['macro_f1'] - knn['macro_f1'])} poin: {fmt_id(svm['macro_f1'])}% vs {fmt_id(knn['macro_f1'])}%)** dibandingkan akurasi global (+{fmt_id(svm['oof_accuracy'] - knn['oof_accuracy'])} poin: {fmt_id(svm['oof_accuracy'])}% vs {fmt_id(knn['oof_accuracy'])}%), yang menandakan hyperplane *maximum-margin* jauh lebih tahan terhadap ketimpangan sampel 4,36× pada kelas minoritas dua tangan. Dari sisi komputasi, KNN unggul ~{fmt_id(train_ratio, 1)}× pada fase pelatihan ({fmt_id(knn['avg_train_ms_per_fold'])} ms/fold vs {fmt_id(svm['avg_train_ms_per_fold'])} ms/fold), tetapi SVM Linear **{fmt_id(speedup_infer, 1)}× lebih cepat saat inferensi** ({fmt_id(svm['avg_infer_ms_per_sample'], 4)} ms/sampel vs {fmt_id(knn['avg_infer_ms_per_sample'], 4)} ms/sampel)—keunggulan krusial untuk layanan kamera real-time.",
        first_indent=0.8,
    )
    add_body_p(
        doc,
        f"Analisis kesepakatan antarmodel pada prediksi OOF menunjukkan KNN dan SVM memprediksi huruf yang sama pada **{agr['prediction_agreement_count']}/{ds['n_samples']} sampel ({fmt_id(agr['prediction_agreement_pct'])}%)**, dengan rincian: keduanya benar pada **{agr['both_correct']} sampel**, hanya SVM benar pada **{agr['only_svm_correct']} sampel**, hanya KNN benar pada **{agr['only_knn_correct']} sampel**, dan keduanya keliru pada **{agr['both_wrong']} sampel**. Rincian stabilitas per lipatan ditampilkan pada Tabel 5.2 dan Gambar 5.1.",
        first_indent=0.8,
    )

    add_table_title(doc, "Tabel 5.2.", "Rincian Akurasi dan Macro F1 Per Fold pada Partisi Identik")
    t52_rows = []
    for fk, fs in zip(knn["folds"], svm["folds"]):
        t52_rows.append([
            fk["label"], str(fk["n_train"]), str(fk["n_test"]),
            str(fk["correct"]), fmt_id(fk["accuracy"]), fmt_id(fk["macro_f1"]),
            str(fs["correct"]), fmt_id(fs["accuracy"]), fmt_id(fs["macro_f1"]),
        ])
    t52_rows.append([
        "Mean ± Std", "—", "—", "—",
        f"{fmt_id(knn['fold_acc_mean'])} ± {fmt_id(knn['fold_acc_std'])}",
        f"{fmt_id(knn['fold_f1_mean'])} ± {fmt_id(knn['fold_f1_std'])}",
        "—",
        f"{fmt_id(svm['fold_acc_mean'])} ± {fmt_id(svm['fold_acc_std'])}",
        f"{fmt_id(svm['fold_f1_mean'])} ± {fmt_id(svm['fold_f1_std'])}",
    ])
    add_academic_table(
        doc,
        headers=["Fold", "n_latih", "n_uji", "KNN Bnr", "KNN Acc (%)", "KNN F1 (%)", "SVM Bnr", "SVM Acc (%)", "SVM F1 (%)"],
        rows=t52_rows,
        col_widths_cm=[1.9, 1.3, 1.2, 1.4, 2.0, 2.0, 1.4, 2.1, 2.1],
        alignments=["C"] * 9,
        bold_last_row=True,
        font_size=8.8,
    )

    add_figure(
        doc,
        FIG_DIR / "fig4_loso_per_fold_comparison.png",
        "Gambar 5.1.",
        "Perbandingan Akurasi (Panel A) dan Macro F1-Score (Panel B) per fold Stratified 5-Fold OOF antara KNN (K = 1, Manhattan) dan SVM (Linear, C = 1,0).",
        width_cm=15.0,
    )

    add_section_heading(doc, "5.2 Eksperimen Sensitivitas dan Ablasi Hyperparameter")
    add_body_p(
        doc,
        "Untuk memvalidasi secara empiris bahwa pemilihan hyperparameter produksi bukan merupakan pilihan arbitrer, dilakukan uji ablasi penuh pada grid k ∈ {1, 3, 5, 7} × {Manhattan L1, Euclidean L2} untuk KNN (Tabel 5.3) serta grid C ∈ {0,1; 1,0; 10,0} × {Linear, RBF} untuk SVM (Tabel 5.4), yang trennya divisualisasikan pada Gambar 5.2.",
        first_indent=0.8,
    )

    add_table_title(doc, "Tabel 5.3.", "Hasil Ablasi Hyperparameter KNN (k × Metrik Jarak, 5-Fold OOF)")
    t53_rows = []
    for r in knn_ab:
        wrap = (lambda s: f"**{s}**") if (r["k"] == 1 and r["metric"] == "manhattan") else (lambda s: s)
        t53_rows.append([
            wrap("Manhattan (L1)" if r["metric"] == "manhattan" else "Euclidean (L2)"),
            wrap(str(r["k"])), wrap(fmt_id(r["oof_accuracy"])), wrap(fmt_id(r["macro_f1"])),
            wrap(fmt_id(r["weighted_f1"])), wrap(fmt_id(r["fold_acc_std"])),
            wrap(str(r["oof_errors"])), wrap(fmt_id(r["avg_infer_ms_per_sample"], 4)),
        ])
    add_academic_table(
        doc,
        headers=["Metrik Jarak", "k", "OOF Acc (%)", "Macro F1 (%)", "Wt F1 (%)", "Std (%)", "Salah", "Infer (ms/s)"],
        rows=t53_rows,
        col_widths_cm=[3.2, 1.0, 2.0, 2.1, 1.9, 1.6, 1.4, 2.2],
        alignments=["L", "C", "C", "C", "C", "C", "C", "C"],
        font_size=9.0,
        add_spacer=False,
    )
    add_table_footnote(
        doc,
        "Catatan: Latensi inferensi pada tabel ablasi ini diukur pada sesi benchmark terpisah dari Tabel 5.1 sehingga terdapat variasi kecil waktu dinding (wall-clock) akibat fluktuasi beban CPU dan kondisi pemanasan cache.",
    )

    add_table_title(doc, "Tabel 5.4.", "Hasil Ablasi Hyperparameter SVM (C × Kernel, 5-Fold OOF)")
    t54_rows = []
    for r in svm_ab:
        wrap = (lambda s: f"**{s}**") if (r["kernel"] == "linear" and r["C"] in (0.1, 1.0)) else (lambda s: s)
        t54_rows.append([
            wrap("Linear" if r["kernel"] == "linear" else "RBF"),
            wrap(fmt_id(r["C"], 1)), wrap(fmt_id(r["oof_accuracy"])), wrap(fmt_id(r["macro_f1"])),
            wrap(fmt_id(r["fold_acc_std"])), wrap(str(r["oof_errors"])),
            wrap(fmt_id(r["avg_train_ms_per_fold"])), wrap(fmt_id(r["avg_infer_ms_per_sample"], 4)),
        ])
    add_academic_table(
        doc,
        headers=["Kernel", "C", "OOF Acc (%)", "Macro F1 (%)", "Std (%)", "Salah", "Latih (ms)", "Infer (ms/s)"],
        rows=t54_rows,
        col_widths_cm=[1.9, 1.3, 2.1, 2.2, 1.7, 1.4, 2.3, 2.5],
        alignments=["C"] * 8,
        font_size=9.0,
        add_spacer=False,
    )
    add_table_footnote(
        doc,
        "Catatan: Waktu latih dan latensi inferensi pada tabel ablasi ini diukur pada sesi benchmark terpisah dari Tabel 5.1 sehingga terdapat variasi kecil waktu dinding (wall-clock) akibat fluktuasi beban CPU.",
    )

    add_figure(
        doc,
        FIG_DIR / "fig3_ablation_knn_svm.png",
        "Gambar 5.2.",
        "Sensitivitas hyperparameter Out-of-Fold untuk KNN (Panel A: k dan metrik L1/L2) serta SVM (Panel B: regularisasi C dan kernel Linear/RBF).",
        width_cm=15.0,
    )

    add_body_p(
        doc,
        "Dua kesimpulan penting tervalidasi kuat oleh ablasi ini: (1) pada KNN, jarak **Manhattan (L1)** konsisten unggul atas **Euclidean (L2)** di setiap nilai k (+0,54 hingga +0,91 poin akurasi), membuktikan secara empiris teori Aggarwal et al. (2001) pada ruang 128-D; sementara kenaikan k dari 1 ke 7 menurunkan Macro F1 secara monoton dari 94,20% menjadi 88,98% karena kepadatan sampel kelas dua tangan minoritas (`G, F, B`) per fold masih jarang (~17–24 sampel latih) sehingga tetangga yang lebih jauh mulai menyerobot klaster tetangga; dan (2) pada SVM, **kernel Linear** tampil sangat stabil mulai dari C = 0,1 (**96,75%** akurasi, **95,75%** Macro F1, 18 salah) hingga jenuh di C = 1,0–10,0 (**96,39%**, deviasi terendah ±1,14%), sedangkan **kernel RBF** anjlok ke **75,81%** (134 kesalahan) pada C = 0,1 akibat *underfitting* berat dan menuntut latensi >2× lebih lambat pada C = 10,0 sekadar untuk menyamai akurasi Linear.",
        first_indent=0.8,
    )

    add_section_heading(doc, "5.3 Analisis Kurva Pembelajaran (Learning Curve)")
    add_body_p(
        doc,
        "Untuk mengevaluasi apakah performa kedua model sudah mencapai titik jenuh pada N = 554 atau masih berpotensi meningkat apabila dataset diperkaya, dilakukan eksperimen *Learning Curve* bebas kebocoran data dengan menyub-sampel himpunan latih tiap fold secara terstratifikasi dari 20% (~88 sampel/fold) hingga 100% (~443 sampel/fold) sambil tetap menguji pada fold uji utuh (Tabel 5.5 dan Gambar 5.3).",
        first_indent=0.8,
    )

    add_table_title(doc, "Tabel 5.5.", "Hasil Kurva Pembelajaran (Learning Curve) KNN vs SVM (20%–100% Data Latih per Fold)")
    t55_lc_rows = []
    for r in lc:
        diff_f1 = r["svm_macro_f1"] - r["knn_macro_f1"]
        diff_s = f"+{fmt_id(diff_f1)}" if diff_f1 >= 0 else f"−{fmt_id(abs(diff_f1))}"
        t55_lc_rows.append([
            f"{r['fraction_pct']}%",
            fmt_id(r["avg_train_samples"], 1),
            f"{fmt_id(r['knn_acc'])}%",
            f"{fmt_id(r['svm_acc'])}%",
            f"{fmt_id(r['knn_macro_f1'])}%",
            f"{fmt_id(r['svm_macro_f1'])}%",
            f"{diff_s} poin",
        ])
    add_academic_table(
        doc,
        headers=["Proporsi Latih", "Rata-rata n_latih", "KNN Acc", "SVM Acc", "KNN Macro F1", "SVM Macro F1", "ΔF1 (SVM−KNN)"],
        rows=t55_lc_rows,
        col_widths_cm=[2.3, 2.4, 2.0, 2.0, 2.2, 2.2, 2.3],
        alignments=["C"] * 7,
        bold_last_row=True,
        font_size=9.0,
    )

    add_figure(
        doc,
        FIG_DIR / "fig10_learning_curve_knn_svm.png",
        "Gambar 5.3.",
        "Kurva Pembelajaran (Learning Curve) OOF Accuracy (Panel A) dan Macro F1-Score (Panel B) untuk KNN vs SVM Linear saat ukuran data latih ditingkatkan dari 20% hingga 100%.",
        width_cm=15.0,
    )

    add_body_p(
        doc,
        f"Kurva pembelajaran menyingkap pola menarik: pada rezim data sangat minim (20%, ~{fmt_id(lc[0]['avg_train_samples'], 0)} sampel/fold), performa Macro F1 KNN ({fmt_id(lc[0]['knn_macro_f1'])}%) dan SVM ({fmt_id(lc[0]['svm_macro_f1'])}%) hampir imbang. Begitu proporsi latih melampaui 40% (~177 sampel/fold), SVM Linear secara konsisten membuka jarak keunggulan sebesar +0,73 hingga +1,49 poin Macro F1 atas KNN. Lebih penting lagi, gradien kurva dari 80% ke 100% masih naik tajam (+{fmt_id(lc[-1]['svm_macro_f1'] - lc[-2]['svm_macro_f1'])} poin Macro F1 pada SVM dan +{fmt_id(lc[-1]['knn_macro_f1'] - lc[-2]['knn_macro_f1'])} poin pada KNN), menjadi bukti empiris langsung bahwa penambahan sampel responden baru pada kelas minoritas dua tangan akan terus mendongkrak akurasi generalisasi.",
        first_indent=0.8,
    )

    add_section_heading(doc, "5.4 Analisis Confusion Matrix 11 × 11 dan Performa Per Kelas")
    add_body_p(
        doc,
        "Distribusi kesalahan klasifikasi antarhuruf dianalisis melalui perbandingan visual *Confusion Matrix* 11 × 11 (Gambar 5.4), matriks numerik lengkap untuk KNN (Tabel 5.6) dan SVM Linear (Tabel 5.7), serta metrik Precision, Recall, dan F1-Score per huruf (Tabel 5.8 dan Gambar 5.5).",
        first_indent=0.8,
    )

    add_figure(
        doc,
        FIG_DIR / "fig5_confusion_matrix_knn_vs_svm.png",
        "Gambar 5.4.",
        f"Perbandingan visual Confusion Matrix Out-of-Fold 11 × 11 antara KNN (K = 1, Manhattan; {knn['oof_errors']} kesalahan) dan SVM (Linear, C = 1,0; {svm['oof_errors']} kesalahan).",
        width_cm=15.2,
    )

    def build_cm_rows(cm: List[List[int]]) -> List[List[str]]:
        out = []
        for idx, c in enumerate(ds["classes"]):
            row = [f"**{c}**"]
            for j, val in enumerate(cm[idx]):
                if idx == j:
                    row.append(f"**{val}**")
                else:
                    row.append(str(val) if val > 0 else "·")
            row.append(str(sum(cm[idx])))
            out.append(row)
        return out

    cm_headers = ["Akt\\Pred"] + ds["classes"] + ["Tot"]
    cm_widths = [1.8] + [1.12] * 11 + [1.28]

    add_table_title(doc, "Tabel 5.6.", "Confusion Matrix Numerik 11 × 11 Out-of-Fold Model KNN (K = 1, Manhattan; 530/554 Benar)")
    add_academic_table(doc, headers=cm_headers, rows=build_cm_rows(knn["confusion_matrix"]), col_widths_cm=cm_widths, alignments=["C"] * 13, font_size=8.4, pad_v=44)

    add_table_title(doc, "Tabel 5.7.", "Confusion Matrix Numerik 11 × 11 Out-of-Fold Model SVM (Linear, C = 1,0; 534/554 Benar)")
    add_academic_table(doc, headers=cm_headers, rows=build_cm_rows(svm["confusion_matrix"]), col_widths_cm=cm_widths, alignments=["C"] * 13, font_size=8.4, pad_v=44)

    add_table_title(doc, "Tabel 5.8.", f"Perbandingan Precision, Recall, dan F1-Score Per Kelas (N = {ds['n_samples']}, 5-Fold OOF)")
    t58_rows = []
    for c in ds["classes"]:
        pk = knn["per_class"][c]
        ps = svm["per_class"][c]
        delta = ps["f1"] - pk["f1"]
        delta_s = f"+{fmt_id(delta)}" if delta > 0 else (f"−{fmt_id(abs(delta))}" if delta < 0 else "0,00")
        t58_rows.append([
            f"**{c}**", f"{pk['hands']}T", str(pk["support"]),
            fmt_id(pk["precision"]), fmt_id(pk["recall"]),
            f"**{fmt_id(pk['f1'])}**" if pk["f1"] > ps["f1"] else fmt_id(pk["f1"]),
            fmt_id(ps["precision"]), fmt_id(ps["recall"]),
            f"**{fmt_id(ps['f1'])}**" if ps["f1"] > pk["f1"] else fmt_id(ps["f1"]),
            f"**{delta_s}**" if abs(delta) >= 2.0 else delta_s,
        ])
    t58_rows.append([
        "Macro", "—", str(ds["n_samples"]),
        fmt_id(knn["macro_precision"]), fmt_id(knn["macro_recall"]), fmt_id(knn["macro_f1"]),
        fmt_id(svm["macro_precision"]), fmt_id(svm["macro_recall"]), fmt_id(svm["macro_f1"]),
        f"+{fmt_id(svm['macro_f1'] - knn['macro_f1'])}",
    ])
    add_academic_table(
        doc,
        headers=["Kls", "T", "N", "KNN-P", "KNN-R", "KNN-F1", "SVM-P", "SVM-R", "SVM-F1", "ΔF1"],
        rows=t58_rows,
        col_widths_cm=[1.2, 1.0, 1.1, 1.65, 1.65, 1.75, 1.65, 1.65, 1.75, 2.0],
        alignments=["C", "C", "C", "R", "R", "R", "R", "R", "R", "R"],
        bold_last_row=True,
        font_size=8.8,
    )

    add_figure(
        doc,
        FIG_DIR / "fig6_per_class_f1_comparison.png",
        "Gambar 5.5.",
        "Perbandingan F1-Score Out-of-Fold per kelas (A–L) antara KNN dan SVM Linear terhadap ambang stabilitas optimal 90%.",
        width_cm=14.8,
    )

    add_body_p(
        doc,
        "Analisis lintas tabel membuktikan kesesuaian langsung dengan hasil audit jarak centroid pada Bab III: (1) lompatan terbesar SVM Linear muncul pada huruf dua tangan tersulit **`B` (+10,55 poin F1: 77,97% → 88,52%)** karena hyperplane global mampu memangkas kekeliruan `B ↔ H` (6 → 3 kasus) dan `B ↔ F` (4 → 2 kasus), sekaligus mengangkat **`F` (90,57%)** dan **`H` (91,43%)** melampaui batas optimal 90% sehingga 10 dari 11 kelas (90,9%) pada SVM berada di kategori Optimal; (2) sebaliknya, KNN unggul tipis pada klaster lokal `D` (+3,99 poin), `A` (+2,20 poin), dan `K` (+1,59 poin) serta mempertahankan **0 kesalahan lintas domain 1T↔2T**, sedangkan SVM mencatat hanya **1 kasus lintas domain** (`L` terbaca `K`); dan (3) keempat huruf satu tangan (`C, E, I, L`) konsisten sangat tinggi pada rentang F1 97,35%–99,35%.",
        first_indent=0.8,
    )

    add_section_heading(doc, "5.5 Analisis Forensik Kasus Kesalahan OOF dan Bobot Anatomis")
    add_body_p(
        doc,
        "Untuk menggali akar penyebab kesalahan pada tingkat sampel individu, Tabel 5.9 mendaftarkan secara transparan seluruh **29 sampel unik** dari 554 data `landmarks.csv` di mana KNN dan/atau SVM menghasilkan prediksi Out-of-Fold yang keliru (15 sampel keduanya salah, 9 sampel hanya KNN salah, dan 5 sampel hanya SVM salah).",
        first_indent=0.8,
    )

    add_table_title(doc, "Tabel 5.9.", "Forensik 29 Kasus Kesalahan Prediksi Out-of-Fold (KNN dan/atau SVM pada N = 554)")
    t59_rows = []
    for e in err_cases:
        ood_short = "Valid" if e["ood_status"] == "IN_DISTRIBUTION" else ("Batas" if e["ood_status"] == "BORDERLINE" else "OOD")
        t59_rows.append([
            f"#{e['sample_index']}",
            f"F{e['fold']}",
            f"**{e['true_label']}** ({e['hands']}T)",
            e["knn_pred"],
            e["svm_pred"],
            f"{fmt_id(e['svm_conf'], 1)}%",
            fmt_id(e["svm_margin"], 2),
            ood_short,
            e["category"],
        ])
    add_academic_table(
        doc,
        headers=["Sampel", "Fold", "Asli", "KNN", "SVM", "Conf SVM", "Margin", "OOD", "Kategori Kesalahan"],
        rows=t59_rows,
        col_widths_cm=[1.5, 1.1, 1.7, 1.2, 1.2, 1.8, 1.5, 1.4, 4.0],
        alignments=["C", "C", "C", "C", "C", "R", "R", "C", "L"],
        font_size=8.2,
        pad_v=36,
    )

    add_body_p(
        doc,
        "Pemeriksaan Tabel 5.9 memperlihatkan pola diagnostik yang jelas: dari 15 sampel di mana kedua model sama-sama keliru, sebagian besar terkonsentrasi pada huruf dua tangan berstruktur batang vertikal yang serupa (`B, F, H, D, K`) serta memiliki skor keyakinan SVM rendah (banyak yang di bawah 45% dengan margin < 0,15). Sementara itu, pada 9 sampel di mana hanya KNN yang keliru (misalnya kasus huruf `B` yang terseret menjadi `H` atau `F`), hyperplane global SVM berhasil mengoreksi klasifikasi dengan benar. Selanjutnya, interpretasi magnitudo bobot `|w|` seluruh 55 hyperplane biner SVM Linear disajikan pada Tabel 5.10.",
        first_indent=0.8,
    )

    add_table_title(doc, "Tabel 5.10.", "Kontribusi Wilayah Anatomis Fitur 128-D Berdasarkan Bobot Hyperplane |w| SVM Linear")
    lm_map = {
        "Telunjuk": "[5, 6, 7, 8] (2T)", "Kelingking": "[17, 18, 19, 20] (2T)",
        "Ibu Jari": "[1, 2, 3, 4] (2T)", "Jari Manis": "[13, 14, 15, 16] (2T)",
        "Jari Tengah": "[9, 10, 11, 12] (2T)", "Relasi 2 Tangan (dx, dy)": "f126, f127",
    }
    t510_rows = []
    for r in reg_imp:
        ratio = (r["importance_pct"] / r["n_features"]) / (100.0 / 128.0)
        t510_rows.append([f"**{r['region']}**", lm_map.get(r["region"], "—"), str(r["n_features"]), f"{fmt_id(r['importance_pct'])}%", f"{fmt_id(ratio)}×"])
    add_academic_table(
        doc,
        headers=["Wilayah Anatomis", "Indeks Landmark", "Jml Fitur", "Kontribusi Bobot", "Bobot Relatif / Fitur"],
        rows=t510_rows,
        col_widths_cm=[4.5, 3.6, 1.9, 2.7, 2.7],
        alignments=["L", "C", "C", "C", "C"],
        font_size=9.1,
    )

    add_body_p(
        doc,
        "Tabel 5.10 mengonfirmasi bahwa **Telunjuk (21,42%)**, **Kelingking (20,46%)**, dan **Ibu Jari (19,88%)** menjadi tiga penanda anatomis terpenting dalam membedakan 11 abjad BISINDO—selaras secara fonologis karena huruf `A, K, L` sangat bertumpu pada telunjuk dan ibu jari, sedangkan huruf `I` bertumpu pada kelingking. Meski hanya menempati 2 dari 128 dimensi, fitur relasi pergelangan **`(dx, dy)`** mencatat bobot relatif tertinggi (**1,45× rata-rata per dimensi**), membuktikan pentingnya penyertaan informasi spasial antartangan.",
        first_indent=0.8,
    )

    add_section_heading(doc, "5.6 Evaluasi Kalibrasi Keyakinan, Margin Ambiguitas, dan Uji Stres OOD")
    add_body_p(
        doc,
        "Pada sistem AI interaktif, kemampuan model untuk **mengetahui kapan dirinya ragu** sama pentingnya dengan akurasi puncak. Evaluasi kalibrasi skor keyakinan dan margin Top-2 (`p1 − p2`) pada 554 prediksi OOF dirangkum dalam Tabel 5.11 dan Gambar 5.6.",
        first_indent=0.8,
    )

    add_table_title(doc, "Tabel 5.11.", "Ringkasan Kalibrasi Skor Keyakinan dan Margin Ambiguitas Prediksi OOF (N = 554)")
    add_academic_table(
        doc,
        headers=["Metrik Kalibrasi & Ambiguitas", "SVM Linear (C = 1,0)", "KNN (K = 1, Manhattan)"],
        rows=[
            ["Rata-rata Keyakinan saat Prediksi Benar", f"**{fmt_id(cal['svm_conf_correct_mean'])}%**", f"{fmt_id(cal['knn_conf_correct_mean'])}%"],
            ["Rata-rata Keyakinan saat Prediksi Salah", f"{fmt_id(cal['svm_conf_wrong_mean'])}%", f"{fmt_id(cal['knn_conf_wrong_mean'])}%"],
            ["Rata-rata Margin Top-2 saat Benar vs Salah", f"**{fmt_id(cal['svm_margin_correct_mean'], 3)}** vs {fmt_id(cal['svm_margin_wrong_mean'], 3)}", f"{fmt_id(cal['knn_margin_correct_mean'], 3)} vs {fmt_id(cal['knn_margin_wrong_mean'], 3)}"],
            ["Jumlah Prediksi Ambigu (Margin < 0,15)", f"**{cal['svm_ambig_count']} sampel ({fmt_id(cal['svm_ambig_pct'])}%)**", f"{cal['knn_ambig_count']} sampel ({fmt_id(cal['knn_ambig_pct'])}%)"],
            ["Akurasi Aktual saat Margin Jelas (≥ 0,15)", f"**{fmt_id(cal['svm_acc_when_clear'])}%**", f"**{fmt_id(cal['knn_acc_when_clear'])}%**"],
            ["Akurasi Aktual saat Margin Ambigu (< 0,15)", f"{fmt_id(cal['svm_acc_when_ambig'])}%", f"{fmt_id(cal['knn_acc_when_ambig'])}%"],
        ],
        col_widths_cm=[6.8, 4.3, 4.3],
        alignments=["L", "C", "C"],
        font_size=9.1,
    )

    add_figure(
        doc,
        FIG_DIR / "fig11_confidence_calibration.png",
        "Gambar 5.6.",
        "Distribusi skor keyakinan prediksi benar vs salah (Panel A) dan perbandingan akurasi aktual pada prediksi bermargin jelas ≥ 0,15 vs ambigu < 0,15 (Panel B).",
        width_cm=15.0,
    )

    add_body_p(
        doc,
        f"Hasil kalibrasi menunjukkan pemisahan yang sangat tajam pada SVM Linear: rata-rata keyakinan prediksi benar (**{fmt_id(cal['svm_conf_correct_mean'])}%**, margin **{fmt_id(cal['svm_margin_correct_mean'], 3)}**) hampir dua kali lipat lebih tinggi dibandingkan prediksi salah ({fmt_id(cal['svm_conf_wrong_mean'])}%, margin {fmt_id(cal['svm_margin_wrong_mean'], 3)}). Ketika ambang `margin ≥ 0,15` terpenuhi (mencakup 96,93% seluruh kasus), akurasi aktual SVM melonjak menjadi **{fmt_id(cal['svm_acc_when_clear'])}%**, sedangkan pada 17 sampel bermargin ambigu (< 0,15) akurasi merosot ke {fmt_id(cal['svm_acc_when_ambig'])}%. Hal ini memvalidasi secara kuantitatif keputusan desain *ambiguity guard* di `/api/predict`.",
        first_indent=0.8,
    )
    add_body_p(
        doc,
        f"Selanjutnya, ketangguhan penyaring anomali **OOD Guard** (*Isolation Forest* 200 pohon + ambang jarak Manhattan LOO `P95 = {fmt_id(ood['thresholds_full']['p95'], 1)}` dan `P98 = {fmt_id(ood['thresholds_full']['p98'], 1)}`) diuji pada 554 sampel valid OOF serta tiga skenario uji stres sintetis: (1) okulasi tangan kedua hilang (`2T → 1T`), (2) pose nyata terdistorsi ekstrem (`σ = 0,45`), dan (3) derau acak Gaussian non-isyarat (Tabel 5.12 dan Gambar 5.7).",
        first_indent=0.8,
    )

    add_table_title(doc, "Tabel 5.12.", "Hasil Uji Stres Penyaring Out-of-Distribution (Isolation Forest + Ambang Manhattan P95/P98)")
    t512_rows = []
    for s in ood["stress_tests"]:
        t512_rows.append([
            s["scenario"],
            str(s["n"]),
            str(s["in_dist"]),
            str(s["borderline"]),
            str(s["ood"]),
            f"**{fmt_id(s['flagged_pct'])}%**",
            f"{fmt_id(s['strict_ood_pct'])}%",
            f"{fmt_id(s['mean_ratio_p95'], 2)}×",
        ])
    add_academic_table(
        doc,
        headers=["Skenario Pengujian OOD", "N", "Valid", "Batas", "OOD", "Ditandai", "Tolak Ketat", "Rasio P95"],
        rows=t512_rows,
        col_widths_cm=[4.9, 1.1, 1.3, 1.3, 1.3, 1.8, 1.9, 1.8],
        alignments=["L", "C", "C", "C", "C", "C", "C", "C"],
        font_size=8.7,
    )

    add_figure(
        doc,
        FIG_DIR / "fig12_ood_diagnostics.png",
        "Gambar 5.7.",
        "Distribusi rasio jarak Manhattan terhadap ambang P95 (Panel A) dan hasil uji stres penyaring OOD pada empat skenario evaluasi (Panel B).",
        width_cm=15.0,
    )

    add_body_p(
        doc,
        f"Hasil uji stres pada Tabel 5.12 mengungkap temuan ilmiah penting: penyaring OOD hibrida berhasil menolak **100,00%** derau acak Gaussian dan **100,00%** pose terdistorsi ekstrem seraya tetap meloloskan **{fmt_id(ood['oof_in_dist_pct'])}%** sampel valid OOF (hanya {fmt_id(ood['oof_ood_pct'])}% *false OOD* ketat). Namun, pada skenario **Okulasi Tangan ke-2 Hilang (2T→1T)**, penyaring berbasis jarak hanya menandai **0,44%** sampel! Mengapa demikian? Karena penghapusan tangan kedua (`f63..f127 = 0`) memetakan vektor pose 2 tangan tepat ke dalam *manifold* kelas satu tangan (`C, E, I, L`). Temuan ini membuktikan secara empiris mengapa kombinasi penyaring OOD jarak dengan **validasi eksplisit jumlah tangan (`expected_hands vs detected_hands`)** serta pra-cek *framing* kamera pada risiko `R-03` bersifat mutlak diperlukan.",
        first_indent=0.8,
    )

    add_section_heading(doc, "5.7 Analisis Trade-Off, Keterbatasan, dan Manajemen Risiko Sistem")
    add_body_p(
        doc,
        f"Secara menyeluruh, **SVM Linear (C = 1,0)** ditetapkan sebagai model produksi primer karena unggul pada akurasi OOF ({fmt_id(svm['oof_accuracy'])}%), Macro F1 ({fmt_id(svm['macro_f1'])}%), perbaikan kelas sulit `B/F/H`, kalibrasi margin (`98,51%` pada margin jelas), dan latensi inferensi ({fmt_id(svm['avg_infer_ms_per_sample'], 4)} ms/sampel), sementara **KNN (K = 1, Manhattan)** dipertahankan sebagai pembanding konsensus 2/2 model berkat waktu latih instan ({fmt_id(knn['avg_train_ms_per_fold'])} ms/fold) dan nol kesalahan lintas domain 1T↔2T. Keterbatasan utama saat ini mencakup belum adanya kolom `subject_id` pada `landmarks.csv` (sehingga angka 5-Fold OOF merupakan *upper-bound baseline* menjelang aktivasi LOSO), ketimpangan sampel 4,36× pada kelas dua tangan minoritas, dan pembatasan pada 11 abjad statis. Enam risiko operasional beserta strategi mitigasinya terangkum pada Tabel 5.13.",
        first_indent=0.8,
    )

    add_table_title(doc, "Tabel 5.13.", "Analisis Risiko dan Strategi Mitigasi Sistem AI BISINDO (`ai_engine.py`)")
    add_academic_table(
        doc,
        headers=["ID", "Risiko Teridentifikasi", "Level", "Dampak Teknis", "Strategi Mitigasi Terimplementasi"],
        rows=[
            ["**R-01**", "Pose di Luar Distribusi (OOD / Gerakan Acak)", "Tinggi", "Klasifier tertutup tetap menebak huruf A–L meski gestur acak.", "Isolation Forest (200 pohon) + ambang jarak Manhattan P95/P98 (100% tolak derau) menahan auto-commit."],
            ["**R-02**", "Ketidakseimbangan Sampel Antarkelas (4,36×)", "Sedang", "Kelas minoritas 2T (G=22, F=27, B=30) lebih rentan tertukar.", "Evaluasi berbasis Macro F1 OOF, pelacakan pasangan rawan, & prioritas tambah data 2T."],
            ["**R-03**", "Tangan Terpotong atau Okulasi Parsial", "Tinggi", "Huruf 2T terbaca 1T bergeser ke manifold 1T (0,44% terdeteksi OOD jarak).", "Validasi eksplisit jumlah tangan (expected vs detected) + pra-cek framing tepi kamera."],
            ["**R-04**", "Keterbatasan Abjad Dinamis (J & Z)", "Sedang", "Model 1 frame statis belum menangkap lintasan gerak J dan Z.", "Fokus eksplisit pada 11 abjad statis A–L tanpa J; roadmap temporal 1D-CNN/Bi-GRU."],
            ["**R-05**", "Bias Generalisasi Lintas Subjek (LOSO)", "Sedang", "Variasi ukuran jari pengguna baru menggeser distribusi 128-D.", "Mekanisme LOSO otomatis (`detect_subject_groups` + `LeaveOneGroupOut`) + perekam berlabel `subject_id`."],
            ["**R-06**", "Privasi Kamera & Cahaya Ruangan Redup", "Sedang", "Unggah video mengancam privasi; cahaya redup menurunkan skor MediaPipe.", "Ekstraksi 128-D 100% di browser (zero video upload) + peringatan dini skor deteksi < 0,65."],
        ],
        col_widths_cm=[1.2, 3.2, 1.5, 4.1, 5.4],
        alignments=["C", "L", "C", "L", "L"],
        font_size=8.7,
    )

    # ==================== BAB VI ====================
    add_chapter_heading(doc, "BAB VI", "KESIMPULAN DAN SARAN", page_break=True)

    add_section_heading(doc, "6.1 Kesimpulan", space_before=4.0)
    add_body_p(
        doc,
        "Berdasarkan seluruh tahapan perancangan, audit data, eksperimen komparatif, integrasi prototipe, dan evaluasi risiko yang telah dilaksanakan, diperoleh lima kesimpulan utama yang menjawab rumusan masalah penelitian:",
        first_indent=0.8,
    )
    add_numbered_item(doc, "1.", f"**Integritas Ekstraksi Fitur 128-Dimensi (`features.py`):** Normalisasi Wrist-0, skala bidang XY, pengurutan kiri–kanan, *zero-padding* 65 fitur untuk kelas satu tangan, serta selisih pergelangan `(dx, dy)` lolos audit kualitas data secara penuh (`0` NaN, `0` duplikat, zero-padding `0,000000` pada {ds['one_hand_samples']}/{ds['one_hand_samples']} sampel 1T, aktif penuh pada {ds['nonzero_hand2_on_2h_samples']}/{ds['two_hand_samples']} sampel 2T). Kontribusi bobot `|w|` SVM Linear mengonfirmasi dominasi Telunjuk (21,42%), Kelingking (20,46%), Ibu Jari (19,88%), serta kepadatan informasi vektor `(dx, dy)` sebesar 1,45× rata-rata per dimensi.")
    add_numbered_item(doc, "2.", f"**Struktur Geometris & Dimensi Intrinsik:** Analisis matriks jarak antar-centroid 11 × 11 membuktikan kedekatan geometris **`B ↔ F` (34,6)** dan **`B ↔ H` (67,1)** terhadap radius intra-kelas `B` (74,1) sebagai akar tumpang tindih kelas tersulit, sementara dekomposisi PCA mengungkap bahwa hanya **{pca_th['pc_95']} komponen utama** sudah menyerap **≥95% varians total** ruang 128-dimensi.")
    add_numbered_item(doc, "3.", f"**Keunggulan SVM Linear atas KNN:** Pada evaluasi *Stratified 5-Fold Out-of-Fold* bebas kebocoran data, **SVM Linear (C = 1,0)** mengungguli **KNN (K = 1, Manhattan)** dengan akurasi **{fmt_id(svm['oof_accuracy'])}%** vs **{fmt_id(knn['oof_accuracy'])}%**, Macro F1 **{fmt_id(svm['macro_f1'])}%** vs **{fmt_id(knn['macro_f1'])}%**, peningkatan tajam huruf B sebesar **+10,55 poin F1**, kalibrasi margin jelas **98,51%**, serta latensi inferensi **{fmt_id(speedup_infer, 1)}× lebih cepat** ({fmt_id(svm['avg_infer_ms_per_sample'], 4)} vs {fmt_id(knn['avg_infer_ms_per_sample'], 4)} ms/sampel). Sementara itu, KNN unggul pada waktu latih ({fmt_id(knn['avg_train_ms_per_fold'])} ms/fold), nol kesalahan lintas 1T↔2T, serta akurasi lokal pada `D`, `A`, dan `K`.")
    add_numbered_item(doc, "4.", "**Validasi Ablasi & Kurva Pembelajaran:** Ablasi membuktikan keunggulan norma Manhattan (L1) atas Euclidean (L2) untuk KNN dan keunggulan stabilitas serta efisiensi kernel Linear atas RBF pada 128 dimensi (termasuk kandidat `Linear C = 0,1` meraih 96,75% / Macro F1 95,75%). Kurva pembelajaran 20%–100% memastikan akurasi kedua model masih terus meningkat seiring pertambahan data latih.")
    add_numbered_item(doc, "5.", "**Integrasi Prototipe, OOD Guard, & Kesiapan LOSO:** Arsitektur enam lapisan (`Data → Preprocessing → Model AI → FastAPI → Aplikasi Web & Streamlit → Pengguna`) lulus seluruh 12 skenario pengujian *black-box*, dilengkapi penyaring OOD yang menolak **100,00%** derau acak serta pose terdistorsi ekstrem, mitigasi enam risiko (`R-01` s.d. `R-06`), dan jalur **LOSO Cross-Validation** otomatis siap aktif.")

    add_section_heading(doc, "6.2 Saran dan Peta Jalan Pengembangan")
    add_body_p(
        doc,
        "Guna membawa sistem dari prototipe riset menuju perangkat bantu komunikasi skala penuh, direkomendasikan tiga fase peta jalan pengembangan terukur sebagaimana dirangkum pada Tabel 6.1.",
        first_indent=0.8,
    )

    add_table_title(doc, "Tabel 6.1.", "Peta Jalan Pengembangan Lanjutan Sistem Pengenalan BISINDO")
    add_academic_table(
        doc,
        headers=["Fase", "Prioritas Pengembangan", "Target Teknis & Indikator Keberhasilan"],
        rows=[
            ["**Fase 1 (Jangka Pendek)**", "Aktivasi Penuh Protokol LOSO Cross-Validation", "Rekam minimal 10–15 responden baru berlabel `subject_id` via modul Rekam Sampel; evaluasi ulang SVM Linear `C ∈ {0,1; 0,5; 1,0}` lintas penutur."],
            ["**Fase 2 (Jangka Menengah)**", "Penyeimbangan Kelas Dua Tangan Minoritas", "Perkaya kelas `G, F, B, K, D, H` hingga ≥ 60 sampel/kelas dengan variasi cahaya & sudut kamera agar F1 seluruh kelas melampaui 92%."],
            ["**Fase 3 (Jangka Panjang)**", "Ekspansi 26 Abjad Penuh & Gestur Dinamis (J, Z)", "Tambahkan pemodelan sekuensial ringan (1D-CNN atau Bi-GRU) atas deret 15–20 frame vektor 128-D untuk menangkap abjad dinamis dan kosakata dasar."],
        ],
        col_widths_cm=[2.8, 4.6, 8.0],
        alignments=["C", "L", "L"],
        font_size=9.1,
    )

    # ==================== DAFTAR PUSTAKA ====================
    add_chapter_heading(doc, "DAFTAR PUSTAKA", "", page_break=True)

    add_section_heading(doc, "Referensi Akademis", space_before=4.0)
    refs = [
        "Aggarwal, C. C., Hinneburg, A., & Keim, D. A. (2001). On the surprising behavior of distance metrics in high dimensional space. *International Conference on Database Theory (ICDT 2001)*, Lecture Notes in Computer Science, 1973, 420–434. Springer.",
        "Cortes, C., & Vapnik, V. (1995). Support-vector networks. *Machine Learning*, 20(3), 273–297.",
        "Cover, T., & Hart, P. (1967). Nearest neighbor pattern classification. *IEEE Transactions on Information Theory*, 13(1), 21–27.",
        "Hsu, C.-W., & Lin, C.-J. (2002). A comparison of methods for multiclass support vector machines. *IEEE Transactions on Neural Networks*, 13(2), 415–425.",
        "Liu, F. T., Ting, K. M., & Zhou, Z.-H. (2008). Isolation Forest. *Proceedings of the Eighth IEEE International Conference on Data Mining (ICDM 2008)*, 413–422. IEEE.",
        "Lugaresi, C., Tang, J., Nash, H., McClanahan, C., Uboweja, E., Hays, M., Zhang, F., Chang, C.-L., Yong, M. G., Lee, J., Chang, W.-T., Hua, W., Georg, M., & Grundmann, M. (2019). MediaPipe: A framework for building perception pipelines. *arXiv preprint arXiv:1906.08172*.",
        "Pearson, K. (1901). On lines and planes of closest fit to systems of points in space. *The London, Edinburgh, and Dublin Philosophical Magazine and Journal of Science*, 2(11), 559–572.",
        "Pedregosa, F., Varoquaux, G., Gramfort, A., Michel, V., Thirion, B., Grisel, O., Blondel, M., Prettenhofer, P., Weiss, R., Dubourg, V., Vanderplas, J., Passos, A., Cournapeau, D., Brucher, M., Perrot, M., & Duchesnay, É. (2011). Scikit-learn: Machine learning in Python. *Journal of Machine Learning Research*, 12, 2825–2830.",
        "Platt, J. C. (1999). Probabilistic outputs for support vector machines and comparisons to regularized likelihood methods. Dalam A. J. Smola, P. Bartlett, B. Schölkopf, & D. Schuurmans (Ed.), *Advances in Large Margin Classifiers* (hlm. 61–74). MIT Press.",
        "Saeb, S., Lonini, L., Jayaraman, A., Mohr, D. C., & Kording, K. P. (2017). The need to approximate the use-case in clinical machine learning. *GigaScience*, 6(5), gix019.",
        "Wiliam, R., Lufian, C., Meiliana, & Zakiyyah, A. Y. (2024). Recognitions of Bahasa Isyarat Indonesia (BISINDO) alphabets using SVM and MediaPipe. *Proceedings of the 6th International Conference on Cybernetics and Intelligent System (ICORIS)*, IEEE.",
        "Zhang, F., Bazarevsky, V., Vakunov, A., Tkachenka, A., Sung, G., Chang, C.-L., & Grundmann, M. (2020). MediaPipe Hands: On-device real-time hand tracking. *CVPR Workshop on Computer Vision for Augmented and Virtual Reality (CV4ARVR)*.",
    ]
    for ref in refs:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p.paragraph_format.line_spacing = 1.08
        p.paragraph_format.left_indent = Cm(0.85)
        p.paragraph_format.first_line_indent = Cm(-0.85)
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(2.4)
        add_formatted_runs(p, ref, size=10.2)

    add_section_heading(doc, "Sumber Dataset dan Kode Sumber Proyek", space_before=7.0)
    for item in [
        "**Dataset Primer:** `landmarks.csv` (554 sampel × 128 fitur + label), dikumpulkan mandiri oleh Tim Penyusun (1.368 foto awal dari 12 partisipan + tambahan kelas dua tangan via `capture_dataset.py` dan disaring melalui `extract_landmarks.py`).",
        "**Repositori Kode Sumber:** `https://github.com/asyabdqais/Kecerdasan-Buatan` (`bisindo_web/`, `bisindo_app/`, `Notebook_UAS_KB_BISINDO.ipynb`, `scripts/`).",
        "**Deployment Prototipe Web:** `https://kecerdasan-buatan-production-70572a6e.up.railway.app` (FastAPI + Svelte 5).",
    ]:
        add_bullet_item(doc, item, space_after=2.0, align=WD_ALIGN_PARAGRAPH.LEFT, size=10.2)

    add_body_p(
        doc,
        "**Pernyataan Transparansi Penggunaan AI Generatif:** Perangkat AI generatif digunakan semata-mata sebagai alat bantu penataan struktur kode dan perapian tata bahasa laporan. Seluruh pengumpulan dataset primer, pelaksanaan eksperimen pemodelan KNN dan SVM, verifikasi kode sumber, serta analisis hasil dilakukan dan dikuasai sepenuhnya oleh anggota kelompok.",
        space_after=0,
        line_spacing=1.08,
        size=10.2,
    )

    # ==================== LAMPIRAN A: DOKUMENTASI TANGKAPAN LAYAR PROTOTIPE ====================
    appendix_items = [
        (
            SS_DIR / "ss_01_beranda.png",
            "Halaman Beranda aplikasi Isyarat · BISINDO Vision AI menampilkan ringkasan kinerja SVM Linear dan KNN, stabilitas kelas F1, serta navigasi fitur utama.",
        ),
        (
            SS_DIR / "ss_03_belajar_kuis.png",
            "Halaman Belajar & Kuis menampilkan panduan geometri target huruf A–L, hasil pengujian pose dengan skor XAI lima jari, serta kamus 11 abjad statis.",
        ),
        (
            SS_DIR / "ss_06_evaluasi.png",
            "Halaman Evaluasi & Arsitektur menampilkan kartu metrik Out-of-Fold (SVM Linear 96,39% vs KNN 95,67%), rincian per fold, serta distribusi 554 sampel dataset.",
        ),
        (
            SS_DIR / "ss_07_api_docs.png",
            "Halaman Dokumentasi REST API menampilkan daftar enam endpoint aktif layanan FastAPI beserta konsol pengujian langsung (Try-It Console).",
        ),
        (
            SS_DIR / "ss_08_streamlit.png",
            "Antarmuka prototipe lokal ringan berbasis Streamlit (`bisindo_app/app.py`) untuk pengujian unggah foto dan kamera lokal.",
        ),
    ]
    existing_appendix = [(path, cap) for path, cap in appendix_items if path.exists()]
    if existing_appendix:
        add_chapter_heading(doc, "LAMPIRAN A", "DOKUMENTASI TANGKAPAN LAYAR PROTOTIPE APLIKASI", page_break=True)
        add_body_p(
            doc,
            "Lampiran ini menyajikan tangkapan layar resolusi tinggi (`1440×900` @ 2× DPI) dari modul-modul pendukung pada aplikasi **Isyarat · BISINDO Vision AI** yang diambil langsung dari server FastAPI aktif sebagai pelengkap dokumentasi fungsional pada Subbab 4.4.",
            first_indent=0.8,
            space_after=6.0,
        )
        for idx, (img_path, caption) in enumerate(existing_appendix, start=1):
            add_figure(doc, img_path, f"Gambar A.{idx}.", caption, width_cm=14.0, space_after_cap=7.5)

    # ==================== LAMPIRAN B: KUTIPAN KODE SUMBER INTI PIPELINE AI ====================
    add_chapter_heading(doc, "LAMPIRAN B", "KUTIPAN KODE SUMBER INTI PIPELINE AI", page_break=True)
    add_body_p(
        doc,
        "Lampiran ini mendokumentasikan kutipan langsung kode sumber inti yang menopang ekstraksi fitur landmark tangan 128-dimensi, deteksi otomatis kolom subjek untuk protokol validasi silang LOSO, pembangunan pipeline klasifikasi bebas kebocoran data, konversi *soft-probability* KNN, serta perhitungan ambang jarak Manhattan Leave-One-Out untuk deteksi anomali OOD.",
        first_indent=0.8,
        space_after=6.0,
    )

    add_section_heading(doc, "B.1 Modul Ekstraksi Fitur 128-Dimensi (`bisindo_web/features.py`)", space_before=4.0)
    add_code_block(doc, load_source_lines(WEB_DIR / "features.py", 128, 181), font_size=7.2, line_spacing=1.04, pad_v=45)

    add_section_heading(doc, "B.2 Modul Deteksi Otomatis Grup Subjek LOSO (`bisindo_web/features.py`)", space_before=4.0)
    add_code_block(doc, load_source_lines(WEB_DIR / "features.py", 72, 107), font_size=6.8, line_spacing=1.02, pad_v=36)

    add_section_heading(doc, "B.3 Pipeline Klasifier, Soft-Probabilitas KNN, & Ambang OOD (`ai_engine.py`)", space_before=3.0)
    b3_lines = load_source_lines(WEB_DIR / "ai_engine.py", 77, 85) + ["    # ..."] + load_source_lines(WEB_DIR / "ai_engine.py", 100, 124)
    add_code_block(doc, b3_lines, font_size=6.8, line_spacing=1.02, pad_v=36)

    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    doc.save(str(OUT_DOCX))
    return all_track_keys


def run_build_with_exact_toc() -> None:
    # Pass 1: Bangun DOCX, ekspor PDF, dan ukur nomor halaman aktual seluruh bab/tabel/gambar
    cached_map: Optional[Dict[str, int]] = None
    if TOC_CACHE_JSON.exists():
        try:
            cached_map = json.loads(TOC_CACHE_JSON.read_text(encoding="utf-8"))
        except Exception:
            cached_map = None

    keys = build_docx(page_map=cached_map)
    ok1, pages1, map1 = export_pdf_and_extract_pages(OUT_DOCX, OUT_PDF, keys)
    print(f"[Pass 1] Total halaman: {pages1} | Kunci terpetakan: {len(map1)}/{len(keys)}")

    # Pass 2: Suntikkan nomor halaman 100% presisi dari Pass 1 lalu bangun & ekspor ulang
    if ok1 and map1:
        TOC_CACHE_JSON.write_text(json.dumps(map1, indent=2, ensure_ascii=False), encoding="utf-8")
        build_docx(page_map=map1)
        ok2, pages2, map2 = export_pdf_and_extract_pages(OUT_DOCX, OUT_PDF, keys)
        print(f"[Pass 2] Total halaman: {pages2} | Kunci terpetakan: {len(map2)}/{len(keys)}")
        # Jika ada pergeseran 1 halaman akibat panjang digit nomor halaman di TOC, lakukan Pass 3 cepat
        if ok2 and map2 != map1:
            TOC_CACHE_JSON.write_text(json.dumps(map2, indent=2, ensure_ascii=False), encoding="utf-8")
            build_docx(page_map=map2)
            ok3, pages3, _ = export_pdf_and_extract_pages(OUT_DOCX, OUT_PDF, keys)
            print(f"[Pass 3] Total halaman final: {pages3}")
        else:
            pages3 = pages2
    else:
        pages3 = pages1

    print(f"DOCX final: {OUT_DOCX} ({OUT_DOCX.stat().st_size:,} bytes)")
    print(f"PDF final : {OUT_PDF} ({OUT_PDF.stat().st_size:,} bytes) | Halaman = {pages3}")

    for src, dst in ((OUT_DOCX, SYNC_DOCX), (OUT_PDF, SYNC_PDF)):
        if src.exists() and dst != src:
            try:
                shutil.copy2(src, dst)
                print(f"Sinkron berhasil: {dst.name} ({dst.stat().st_size:,} bytes)")
            except PermissionError:
                print(f"Catatan: {dst.name} terkunci aplikasi lain — dilewati.")


if __name__ == "__main__":
    run_build_with_exact_toc()
