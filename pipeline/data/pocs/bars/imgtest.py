from docx import Document
from docx.shared import Pt, Mm

doc = Document()
sec = doc.sections[0]
sec.page_width, sec.page_height = Mm(148), Mm(210)
sec.left_margin, sec.right_margin = Pt(54), Pt(38.5)
sec.top_margin, sec.bottom_margin = Pt(53.6), Pt(57.5)
for i in range(4):
    p = doc.add_paragraph()
    p.paragraph_format.line_spacing = Pt(18)
    r = p.add_run()
    r.add_picture("pipeline/data/pocs/bars/bar_blk.png", width=Pt(2), height=Pt(18))
    p.add_run(f" TEXT{i}").font.size = Pt(16)
doc.save("pipeline/data/pocs/bars/imgtest.docx")
print("saved")
