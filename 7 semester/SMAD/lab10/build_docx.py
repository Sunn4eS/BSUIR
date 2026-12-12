import re
from pathlib import Path
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn

BASE_DIR = Path(__file__).resolve().parent
MD_PATH = BASE_DIR / "report.md"
DOCX_PATH = BASE_DIR / "Отчет_Лабораторная_10.docx"

MATH_MAP = {
    r"\ge": "≥",
    r"\le": "≤",
    r"\approx": "≈",
    r"\to": "→",
    r"\leftrightarrow": "↔",
    r"\times": "×",
    r"\cdot": "·",
    r"\pm": "±",
    r"\alpha": "α",
    r"\beta": "β",
    r"\rho": "ρ",
    r"\tau": "τ",
    r"\sigma": "σ",
    r"\lambda": "λ",
    r"\varepsilon": "ε",
    r"\chi": "χ",
    r"\ln": "ln",
    r"\text{м}^2": "м²",
    r"\text{м}": "м",
    r"\text{км}": "км",
    r"\text{тыс.}": "тыс.",
    r"\text{мес}": "мес",
    r"\text{нед}": "нед",
    r"\text{adj}": "adj",
    r"\text{HC3}": "HC3",
    r"\text{Holm}": "Holm",
    r"\text{AIC}": "AIC",
    r"\text{BIC}": "BIC",
    r"\text{RMSE}": "RMSE",
    r"\text{MAE}": "MAE",
    r"\text{MAPE}": "MAPE",
    r"\text{ADF}": "ADF",
    r"\text{ARI}": "ARI",
    r"\text{Silhouette}": "Silhouette",
    r"\text{Me}": "Me",
    r"\text{IQR}": "IQR",
    r"\text{price\_usd}": "price_usd",
    r"\text{price\_per\_m2}": "price_per_m2",
    r"\text{площади}": "площади",
    r"\widehat{\text{Price}}": "Pricê",
    r"\text{AreaTotal}": "AreaTotal",
    r"\quad": "   ",
    r"\ ": " ",
    r"\_": "_",
}


def clean_inline(text: str) -> str:
    # Remove markdown file links keeping display text
    text = re.sub(r"\[([^\]]+)\]\(file:///[^)]+\)", r"\1", text)
    # Replace $...$ math expressions cleanly
    def repl_math(m):
        s = m.group(1)
        for k, v in MATH_MAP.items():
            s = s.replace(k, v)
        s = s.replace("{,}", ",").replace("{", "").replace("}", "")
        s = re.sub(r"\^2\b", "²", s)
        return s

    text = re.sub(r"\$\$(.*?)\$\$", repl_math, text)
    text = re.sub(r"\$([^$]+)\$", repl_math, text)
    text = text.replace("`", "")
    return text


def add_formatted_runs(p, text: str):
    parts = re.split(r"(\*\*.*?\*\*|\*[^*]+\*)", text)
    for part in parts:
        if not part:
            continue
        if part.startswith("**") and part.endswith("**"):
            r = p.add_run(part[2:-2])
            r.bold = True
        elif part.startswith("*") and part.endswith("*"):
            r = p.add_run(part[1:-1])
            r.italic = True
        else:
            p.add_run(part)


def set_cell_shading(cell, fill_hex: str):
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def add_table(doc: Document, rows: list[list[str]]):
    if not rows:
        return
    tbl = doc.add_table(rows=len(rows), cols=len(rows[0]))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.style = "Table Grid"
    for r_idx, row in enumerate(rows):
        for c_idx, val in enumerate(row):
            cell = tbl.cell(r_idx, c_idx)
            cell.text = ""
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(2)
            p.paragraph_format.space_after = Pt(2)
            txt = clean_inline(val.strip())
            add_formatted_runs(p, txt)
            for run in p.runs:
                run.font.size = Pt(8.5)
                if r_idx == 0:
                    run.bold = True
                    run.font.color.rgb = RGBColor(255, 255, 255)
            if r_idx == 0:
                set_cell_shading(cell, "1E3A8A")
            elif r_idx % 2 == 1:
                set_cell_shading(cell, "F8FAFC")


def main():
    lines = MD_PATH.read_text(encoding="utf-8").splitlines()
    doc = Document()

    for sec in doc.sections:
        sec.top_margin = Inches(0.7)
        sec.bottom_margin = Inches(0.7)
        sec.left_margin = Inches(0.8)
        sec.right_margin = Inches(0.65)

    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(10.5)

    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        if not stripped or stripped == "---":
            i += 1
            continue

        # Image embed
        m_img = re.match(r"^!\[(.*?)\]\(file:///(.+)\)$", stripped)
        if m_img:
            caption = m_img.group(1)
            rel_or_abs = m_img.group(2).replace("%20", " ")
            img_path = Path(rel_or_abs)
            if img_path.exists():
                p_img = doc.add_paragraph()
                p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p_img.add_run().add_picture(str(img_path), width=Inches(6.5))
                p_cap = doc.add_paragraph()
                p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
                rc = p_cap.add_run(caption)
                rc.italic = True
                rc.font.size = Pt(9)
            i += 1
            continue

        # Table block
        if stripped.startswith("|") and i + 1 < len(lines) and lines[i + 1].strip().startswith("|---"):
            tbl_rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                row_s = lines[i].strip()
                if not re.match(r"^\|[\s\-:|]+\|$", row_s):
                    cells = [c.strip() for c in row_s.strip("|").split("|")]
                    tbl_rows.append(cells)
                i += 1
            add_table(doc, tbl_rows)
            doc.add_paragraph()
            continue

        # Headings
        if stripped.startswith("# "):
            h = doc.add_heading(clean_inline(stripped[2:]), level=0)
            h.alignment = WD_ALIGN_PARAGRAPH.CENTER
            i += 1
            continue
        if stripped.startswith("## "):
            doc.add_heading(clean_inline(stripped[3:]), level=1)
            i += 1
            continue
        if stripped.startswith("### "):
            doc.add_heading(clean_inline(stripped[4:]), level=2)
            i += 1
            continue

        # Display math block $$...$$
        if stripped.startswith("$$"):
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            add_formatted_runs(p, clean_inline(stripped))
            i += 1
            continue

        # Bullet / numbered list
        if re.match(r"^[-*]\s+", stripped):
            p = doc.add_paragraph(style="List Bullet")
            p.paragraph_format.space_after = Pt(2)
            add_formatted_runs(p, clean_inline(re.sub(r"^[-*]\s+", "", stripped)))
            i += 1
            continue
        if re.match(r"^\d+\.\s+", stripped):
            p = doc.add_paragraph(style="List Number")
            p.paragraph_format.space_after = Pt(2)
            add_formatted_runs(p, clean_inline(re.sub(r"^\d+\.\s+", "", stripped)))
            i += 1
            continue

        # Regular paragraph
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(4)
        add_formatted_runs(p, clean_inline(stripped))
        i += 1

    doc.save(DOCX_PATH)
    print("DOCX created:", DOCX_PATH)


if __name__ == "__main__":
    main()
