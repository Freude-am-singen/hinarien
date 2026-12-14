from docx import Document
from docx.oxml import parse_xml
from docx.shared import Pt, Mm
from docx.enum.text import WD_TAB_ALIGNMENT

PT = ["É  Mãe Natureza","É  Pai protetor","","Ei grande Rei",
      "Que vive no meu coração","","Palavras de Deus","Ouço aqui nesta sessão",
      "","São os ensinamentos","Do velho Juramidam"]
DE = ["Mutter bist du, Natur","Vater, der uns beschützt","","O großer König",
      "Der in meinem Herzen lebt","","Gottes Worte","Hör ich hier in dieser Versammlung",
      "","Sie sind die Lehren","Des alten Juramidam"]
CH = ["Am","Am",None,"Am/ E","Am",None,None,None,None,None,None]
OUTER = {0,1,2,3,4,6,7,8,9,10}
INNER = {0,1,3,4,6,7,9,10}
W_A = 92          # 4.6 pt column for the outer bar
W_B = 6458        # rest of the 327.5 pt text width
TBLIND = -234     # -11.7 pt: pull the table left so text lands at x=54
TAB = 6280        # empirical, tune later

def page(doc, lines, chords, is_pt, first):
    p = doc.add_paragraph()
    if not first: p.paragraph_format.page_break_before = True
    p.paragraph_format.line_spacing = Pt(27)
    p.add_run("").font.size = Pt(27)
    p2 = doc.add_paragraph()
    p2.paragraph_format.line_spacing = Pt(20)
    p2.add_run("2 O GRANDE REI").font.size = Pt(18)
    p2.runs[0].bold = True
    p2.paragraph_format.tab_stops.add_tab_stop(Mm(115.3), WD_TAB_ALIGNMENT.RIGHT)
    r = p2.add_run("\tAm"); r.font.size = Pt(18); r.bold = True
    p3 = doc.add_paragraph()
    p3.paragraph_format.line_spacing = Pt(12)
    p3.paragraph_format.tab_stops.add_tab_stop(Mm(115.3), WD_TAB_ALIGNMENT.RIGHT)
    p3.add_run("\tLuis Roque").font.size = Pt(10)
    xml = ['<w:tbl xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">']
    xml.append(f'<w:tblPr><w:tblW w:w="0" w:type="auto"/>'
               f'<w:tblInd w:w="{TBLIND}" w:type="dxa"/>'
               '<w:tblCellMar><w:left w:w="0" w:type="dxa"/><w:right w:w="0" w:type="dxa"/>'
               '<w:top w:w="0" w:type="dxa"/><w:bottom w:w="0" w:type="dxa"/></w:tblCellMar>'
               '<w:tblLayout w:type="fixed"/></w:tblPr>')
    xml.append(f'<w:tblGrid><w:gridCol w:w="{W_A}"/><w:gridCol w:w="{W_B}"/></w:tblGrid>')
    for i, t in enumerate(lines):
        bA = ('<w:left w:val="single" w:sz="16" w:space="0" w:color="000000"/>' if (is_pt and i in OUTER)
              else '<w:left w:val="none" w:sz="0" w:space="0" w:color="auto"/>')
        bB = ('<w:left w:val="single" w:sz="16" w:space="0" w:color="000000"/>' if (is_pt and i in INNER)
              else '<w:left w:val="none" w:sz="0" w:space="0" w:color="auto"/>')
        runs = f'<w:r><w:rPr><w:sz w:val="32"/></w:rPr><w:t xml:space="preserve">{t}</w:t></w:r>'
        if is_pt and chords and chords[i]:
            runs += (f'<w:r><w:rPr><w:sz w:val="32"/><w:b/></w:rPr>'
                     f'<w:t xml:space="preserve">\t{chords[i]}</w:t></w:r>')
        xml.append(f'<w:tr><w:trPr><w:trHeight w:val="360" w:hRule="exact"/></w:trPr>'
                   f'<w:tc><w:tcPr><w:tcW w:w="{W_A}" w:type="dxa"/><w:tcBorders>{bA}</w:tcBorders></w:tcPr><w:p/></w:tc>'
                   f'<w:tc><w:tcPr><w:tcW w:w="{W_B}" w:type="dxa"/><w:tcBorders>{bB}</w:tcBorders></w:tcPr>'
                   f'<w:p><w:pPr><w:spacing w:line="360" w:lineRule="exact" w:before="0" w:after="0"/>'
                   f'<w:tabs><w:tab w:val="right" w:pos="{TAB}"/></w:tabs></w:pPr>'
                   f'{runs}</w:p></w:tc></w:tr>')
    xml.append('</w:tbl>')
    doc.element.body.append(parse_xml("".join(xml)))

doc = Document()
sec = doc.sections[0]
sec.page_width, sec.page_height = Mm(148), Mm(210)
sec.left_margin, sec.right_margin = Pt(54), Pt(38.5)
sec.top_margin, sec.bottom_margin = Pt(53.6), Pt(57.5)
page(doc, DE, None, False, True)
page(doc, PT, CH, True, False)
doc.save("pipeline/data/pocs/bars/poc2.docx")
print("saved")
