from docx import Document
from docx.oxml import parse_xml
from docx.shared import Pt, Mm
import sys

which = sys.argv[1]  # "onepage" | "twopages-narrow" | "twopages"

def table(doc, n, wcolb=6458):
    xml = ['<w:tbl xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">']
    xml.append('<w:tblPr><w:tblW w:w="0" w:type="auto"/>'
               '<w:tblCellMar><w:left w:w="0" w:type="dxa"/><w:right w:w="0" w:type="dxa"/>'
               '<w:top w:w="0" w:type="dxa"/><w:bottom w:w="0" w:type="dxa"/></w:tblCellMar>'
               '<w:tblLayout w:type="fixed"/></w:tblPr>')
    xml.append(f'<w:tblGrid><w:gridCol w:w="92"/><w:gridCol w:w="{wcolb}"/></w:tblGrid>')
    for i in range(n):
        bA = ('<w:left w:val="single" w:sz="16" w:space="0" w:color="000000"/>' if i < 3
              else '<w:left w:val="none" w:sz="0" w:space="0" w:color="auto"/>')
        xml.append(f'<w:tr><w:trPr><w:trHeight w:val="360" w:hRule="exact"/></w:trPr>'
                   f'<w:tc><w:tcPr><w:tcW w:w="92" w:type="dxa"/><w:tcBorders>{bA}</w:tcBorders></w:tcPr><w:p/></w:tc>'
                   f'<w:tc><w:tcPr><w:tcW w:w="{wcolb}" w:type="dxa"/><w:tcBorders>'
                   '<w:left w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
                   f'</w:tcBorders></w:tcPr>'
                   f'<w:p><w:pPr><w:spacing w:line="360" w:lineRule="exact" w:before="0" w:after="0"/></w:pPr>'
                   f'<w:r><w:rPr><w:sz w:val="32"/></w:rPr><w:t>T{i}</w:t></w:r></w:p></w:tc></w:tr>')
    xml.append('</w:tbl>')
    doc.element.body.append(parse_xml("".join(xml)))

def normline(doc, label="", brk=False):
    p = doc.add_paragraph()
    if brk: p.paragraph_format.page_break_before = True
    p.paragraph_format.line_spacing = Pt(18)
    p.add_run(label).font.size = Pt(16)

doc = Document()
sec = doc.sections[0]
sec.page_width, sec.page_height = Mm(148), Mm(210)
sec.left_margin, sec.right_margin = Pt(54), Pt(38.5)
sec.top_margin, sec.bottom_margin = Pt(53.6), Pt(57.5)

if which == "onepage":
    normline(doc, "A")
    table(doc, 6)
    normline(doc, "B")
elif which == "twopages":
    normline(doc, "A")
    table(doc, 6)
    normline(doc, "B")
    normline(doc, "C", brk=True)
    table(doc, 6)
    normline(doc, "D")
else:  # twopages-narrow
    normline(doc, "A")
    table(doc, 6, wcolb=5000)
    normline(doc, "B")
    normline(doc, "C", brk=True)
    table(doc, 6, wcolb=5000)
    normline(doc, "D")
doc.save(f"pipeline/data/pocs/bars/bt3_{which}.docx")
print("saved", which)
