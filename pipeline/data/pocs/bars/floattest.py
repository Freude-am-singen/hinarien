from docx import Document
from docx.oxml import parse_xml
from docx.shared import Pt, Mm

# bar PNG: 3 px wide, 36 px tall, black  (1.5pt x 18pt at 96dpi)
from PIL import Image
Image.new("RGBA", (3, 36), (0, 0, 0, 255)).save("pipeline/data/pocs/bars/bar3.png")

EMU_PT = 12700

ANCHOR = ('<w:r xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:drawing xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
'xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture">'
'<wp:anchor distT="0" distB="0" distL="0" distR="0" simplePos="0" relativeHeight="0" behindDoc="0" locked="0" layoutInCell="0" allowOverlap="1">'
'<wp:simplePos x="0" y="0"/>'
'<wp:positionH relativeFrom="page"><wp:posOffset>{x}EMU</wp:posOffset></wp:positionH>'
'<wp:positionV relativeFrom="paragraph"><wp:posOffset>0</wp:posOffset></wp:positionV>'
'<wp:extent cx="{cx}" cy="{cy}"/>'
'<wp:wrapNone/>'
'<wp:docPr id="1" name="bar"/>'
'<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
'<pic:pic><pic:nvPicPr><pic:cNvPr id="1" name="bar.png"/><pic:cNvPicPr/></pic:nvPicPr>'
'<pic:blipFill><a:blip r:embed="{rid}" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"/>'
'<a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
'<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic>'
'</a:graphicData></a:graphic></wp:anchor></w:drawing></w:r>')

doc = Document()
sec = doc.sections[0]
sec.page_width, sec.page_height = Mm(148), Mm(210)
sec.left_margin, sec.right_margin = Pt(54), Pt(38.5)
sec.top_margin, sec.bottom_margin = Pt(53.6), Pt(57.5)

from docx.shared import Inches
import copy
# add the image part once
p0 = doc.add_paragraph()
r = p0.add_run()
r.add_picture("pipeline/data/pocs/bars/bar3.png", width=Pt(1.5), height=Pt(18))
blip = r._r.xpath('.//a:blip')[0]
rid = blip.attrib['{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed']
# remove the inline picture (we will use anchors)
p0._p.getparent().remove(p0._p)

cx, cy = int(1.5*EMU_PT), int(18*EMU_PT)
for i in range(4):
    p = doc.add_paragraph()
    p.paragraph_format.line_spacing = Pt(18)
    p.add_run(f"LINE{i}").font.size = Pt(16)
    if i < 3:
        run = parse_xml(ANCHOR.format(x=int(53*EMU_PT), cx=cx, cy=cy, rid=rid))
        p._p.append(run)
doc.save("pipeline/data/pocs/bars/floattest.docx")
print("saved", "rid:", rid)
