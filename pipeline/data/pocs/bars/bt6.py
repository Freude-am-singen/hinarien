from docx import Document
from docx.oxml import parse_xml
from docx.shared import Pt, Mm
import sys
variant = sys.argv[1]

def table(doc, n):
    xml = ['<w:tbl xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">']
    xml.append('<w:tblPr><w:tblW w:w="0" w:type="auto"/>'
               '<w:tblCellMar><w:left w:w="0" w:type="dxa"/><w:right w:w="0" w:type="dxa"/>'
               '<w:top w:w="0" w:type="dxa"/><w:bottom w:w="0" w:type="dxa"/></w:tblCellMar>'
               '<w:tblLayout w:type="fixed"/></w:tblPr>')
    xml.append('<w:tblGrid><w:gridCol w:w="92"/><w:gridCol w:w="6458"/></w:tblGrid>')
    for i in range(n):
        xml.append(f'<w:tr><w:trPr><w:trHeight w:val="360" w:hRule="exact"/></w:trPr>'
                   f'<w:tc><w:tcPr><w:tcW w:w="92" w:type="dxa"/></w:tcPr><w:p/></w:tc>'
                   f'<w:tc><w:tcPr><w:tcW w:w="6458" w:type="dxa"/></w:tcPr>'
                   f'<w:p><w:pPr><w:spacing w:line="360" w:lineRule="exact" w:before="0" w:after="0"/></w:pPr>'
                   f'<w:r><w:rPr><w:sz w:val="32"/></w:rPr><w:t>T{i}</w:t></w:r></w:p></w:tc></w:tr>')
    xml.append('</w:tbl>')
    doc.element.body.append(parse_xml("".join(xml)))

def line(doc, label, brk=False):
    p = doc.add_paragraph()
    if brk: p.paragraph_format.page_break_before = True
    p.paragraph_format.line_spacing = Pt(18)
    p.add_run(label).font.size = Pt(16)

doc = Document()
sec = doc.sections[0]
sec.page_width, sec.page_height = Mm(148), Mm(210)
sec.left_margin, sec.right_margin = Pt(54), Pt(38.5)
sec.top_margin, sec.bottom_margin = Pt(53.6), Pt(57.5)

if variant == "tablefirst":
    table(doc, 4)
    line(doc, "B")
elif variant == "tablefirst-twopage":
    table(doc, 4)
    line(doc, "B")
    line(doc, "C", brk=True)
    line(doc, "D")
elif variant == "after-two-paragraphs":
    line(doc, "A")
    line(doc, "B")
    table(doc, 4)
    line(doc, "B2")
doc.save(f"pipeline/data/pocs/bars/bt6_{variant}.docx")
print("saved", variant)
