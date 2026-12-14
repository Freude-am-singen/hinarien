from docx import Document
from docx.oxml import parse_xml
from docx.shared import Pt, Mm

def table(doc, n, first_row_border=True):
    xml = ['<w:tbl xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">']
    xml.append('<w:tblPr><w:tblW w:w="0" w:type="auto"/>'
               '<w:tblCellMar><w:left w:w="0" w:type="dxa"/><w:right w:w="0" w:type="dxa"/>'
               '<w:top w:w="0" w:type="dxa"/><w:bottom w:w="0" w:type="dxa"/></w:tblCellMar>'
               '<w:tblLayout w:type="fixed"/></w:tblPr>')
    xml.append('<w:tblGrid><w:gridCol w:w="92"/><w:gridCol w:w="6458"/></w:tblGrid>')
    for i in range(n):
        bA = ('<w:left w:val="single" w:sz="16" w:space="0" w:color="000000"/>'
              if (first_row_border and i < 3)
              else '<w:left w:val="none" w:sz="0" w:space="0" w:color="auto"/>')
        xml.append(f'<w:tr><w:trPr><w:trHeight w:val="360" w:hRule="exact"/></w:trPr>'
                   f'<w:tc><w:tcPr><w:tcW w:w="92" w:type="dxa"/><w:tcBorders>{bA}</w:tcBorders></w:tcPr><w:p/></w:tc>'
                   f'<w:tc><w:tcPr><w:tcW w:w="6458" w:type="dxa"/><w:tcBorders>'
                   '<w:left w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
                   f'</w:tcBorders></w:tcPr>'
                   f'<w:p><w:pPr><w:spacing w:line="360" w:lineRule="exact" w:before="0" w:after="0"/></w:pPr>'
                   f'<w:r><w:rPr><w:sz w:val="32"/></w:rPr><w:t>R{i}</w:t></w:r></w:p></w:tc></w:tr>')
    xml.append('</w:tbl>')
    doc.element.body.append(parse_xml("".join(xml)))

def tiny(doc):
    p = doc.add_paragraph()
    p.paragraph_format.line_spacing = Pt(1)
    p.add_run("").font.size = Pt(1)
    return p

def header(doc, label, brk):
    p = doc.add_paragraph()
    if brk: p.paragraph_format.page_break_before = True
    p.paragraph_format.line_spacing = Pt(20)
    r = p.add_run(label); r.bold = True; r.font.size = Pt(18)

doc = Document()
sec = doc.sections[0]
sec.page_width, sec.page_height = Mm(148), Mm(210)
sec.left_margin, sec.right_margin = Pt(54), Pt(38.5)
sec.top_margin, sec.bottom_margin = Pt(53.6), Pt(57.5)
header(doc, "PAGE1", False)
table(doc, 6)
tiny(doc)                      # plain paragraph between table and next page break
header(doc, "PAGE2", True)     # page break AFTER a table+paragraph
table(doc, 6)
tiny(doc)                       # trailing paragraph at end of body
doc.save("pipeline/data/pocs/bars/breaktest.docx")
print("saved")
