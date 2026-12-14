from docx import Document
from docx.oxml import parse_xml
from docx.shared import Pt, Mm
import sys

variant = sys.argv[1]  # plain | exact | cellmar | layout

doc = Document()
sec = doc.sections[0]
sec.page_width, sec.page_height = Mm(148), Mm(210)
sec.left_margin, sec.right_margin = Pt(54), Pt(38.5)
sec.top_margin, sec.bottom_margin = Pt(53.6), Pt(57.5)

def normline(label, brk=False):
    p = doc.add_paragraph()
    if brk: p.paragraph_format.page_break_before = True
    p.paragraph_format.line_spacing = Pt(18)
    p.add_run(label).font.size = Pt(16)

def table(n, row_xml, extra_pr=""):
    xml = ['<w:tbl xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">']
    xml.append(f'<w:tblPr><w:tblW w:w="0" w:type="auto"/>{extra_pr}</w:tblPr>')
    xml.append('<w:tblGrid><w:gridCol w:w="3000"/><w:gridCol w:w="3550"/></w:tblGrid>')
    for i in range(n):
        xml.append(row_xml(i))
    xml.append('</w:tbl>')
    doc.element.body.append(parse_xml("".join(xml)))

PLAIN = ('<w:tr><w:tc><w:p><w:r><w:t>A{i}</w:t></w:r></w:p></w:tc>'
         '<w:tc><w:p><w:r><w:t>B{i}</w:t></w:r></w:p></w:tc></w:tr>')
EXACT = ('<w:tr><w:trPr><w:trHeight w:val="360" w:hRule="exact"/></w:trPr>'
         '<w:tc><w:p><w:r><w:t>A{i}</w:t></w:r></w:p></w:tc>'
         '<w:tc><w:p><w:r><w:t>B{i}</w:t></w:r></w:p></w:tc></w:tr>')
CELLMAR = ('<w:tr><w:trPr><w:trHeight w:val="360" w:hRule="exact"/></w:trPr>'
           '<w:tc><w:tcPr><w:tcW w:w="3000" w:type="dxa"/></w:tcPr>'
           '<w:p><w:r><w:t>A{i}</w:t></w:r></w:p></w:tc>'
           '<w:tc><w:tcPr><w:tcW w:w="3550" w:type="dxa"/></w:tcPr>'
           '<w:p><w:r><w:t>B{i}</w:t></w:r></w:p></w:tc></w:tr>')

if variant == "plain":
    row, pr = PLAIN, ""
elif variant == "exact":
    row, pr = EXACT, ""
elif variant == "cellmar":
    row, pr = EXACT, ('<w:tblCellMar><w:left w:w="0" w:type="dxa"/><w:right w:w="0" w:type="dxa"/>'
                      '<w:top w:w="0" w:type="dxa"/><w:bottom w:w="0" w:type="dxa"/></w:tblCellMar>')
else:
    row, pr = EXACT, '<w:tblLayout w:type="fixed"/>'

normline("A")
table(4, lambda i: row.format(i=i), pr)
normline("B")
normline("C", brk=True)
table(4, lambda i: row.format(i=i), pr)
normline("D")
doc.save(f"pipeline/data/pocs/bars/bt4_{variant}.docx")
print("saved", variant)
