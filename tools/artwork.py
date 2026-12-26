"""Rebuild the two motion studies and the linked SVG from the public captures."""
from pathlib import Path
from functools import lru_cache
from math import sin, pi
import os
import sys

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from frametoll import read_trace, summarize  # noqa: E402

OUT = ROOT / "docs/assets"
BASE, RUN = [summarize(read_trace(ROOT / "examples" / (name+".npa")))["phases"]
             for name in ("baseline", "traverse")]
p = RUN["Traverse"]
vertex, index = [r for r in p["paths"] if r["direction"] == "import"]
count = vertex["calls"]
unit = vertex["bytes"] // count
assert vertex["largest"] == unit == index["bytes"]
assert count == 7 and unit == 65536
BG, GRID, IVORY, GREEN, DIM, COOL = "#051413","#19342c","#fff9e6","#c5fc50","#9aafa1","#8cd9cf"
W = 1040
S = 2
fonts = Path(os.environ.get("FRAMETOLL_FONTS","C:/Windows/Fonts"))
face = dict(bold="segoeuib.ttf", mono="consola.ttf", regular="segoeui.ttf")
if not (fonts/face["bold"]).exists():
    fonts = Path(os.environ.get("FRAMETOLL_FONTS","/usr/share/fonts/truetype/dejavu"))
    face = dict(bold="DejaVuSans-Bold.ttf", mono="DejaVuSansMono.ttf", regular="DejaVuSans.ttf")


@lru_cache(None)
def font(style, size):
    return ImageFont.truetype(str(fonts / face[style]), size*S)


def text(x,y,body,size=18,fill=IVORY,style="mono",align="l"):
    f = font(style,size)
    assert d.textlength(body,font=f) <= ((W-x) if align=="l" else x)*S
    d.text((x*S,y*S),body,anchor=align+"m",font=f,fill=fill)


def line(points, color, width=1):
    d.line([(round(x*S),round(y*S)) for x,y in points],fill=color,width=S*width,joint="curve")


def box(x,y,w,h,color):
    d.rectangle((x*S,y*S,(x+w)*S-1,(y+h)*S-1),fill=color)


def card(h, title):
    global d, image
    image = Image.new("RGB",(W*S,h*S),BG)
    d = ImageDraw.Draw(image)
    text(42,35,title,17,GREEN)
    text(W-42,35,"SYNTHETIC  /  120 FRAMES",16,DIM,align="r")
    line([(42,64),(998,64)],GRID)


def plate(x,y,w,top,side,edge):
    # An isometric memory tile. The whole drawing is generated from geometry.
    h=w*.37
    def facepoly(points,color):
        d.polygon([(int(a*S),int(b*S)) for a,b in points],fill=color)
    facepoly([(x-w,y),(x,y+h),(x,y+h+13),(x-w,y+13)],side)
    facepoly([(x+w,y),(x,y+h),(x,y+h+13),(x+w,y+13)],edge)
    facepoly([(x-w,y),(x,y-h),(x+w,y),(x,y+h)],top)
    line([(x-w,y),(x,y+h),(x+w,y)],IVORY if top==GREEN else DIM)


def finish():
    return image.resize((W,image.height//S),Image.Resampling.LANCZOS)


def flow(t):
    card(418,"01   /   MEMORY TRAFFIC")
    text(42,107,"Where did the import go?",34,IVORY,"bold")
    amount = min(8,int(t*10))
    text(998,106,f"{amount*unit//1024:3} / 512 KiB",27,GREEN,align="r")
    for j in range(11):
        for i in range(50):
            box(43+i*19,144+j*19,1,1,GRID)
    for k in range(3):
        plate(161,266-k*26,104,("#28483c","#396253","#466f5e")[k],"#122d25","#1d4235")
    for j in range(5):
        line([(100+j*14,214-22+j*5),(162+j*14,192+j*5)],"#6f9885")
    for i in range(2):
        y = 191+103*i
        line([(269,241),(325,241),(406,y),(766,y)],"#375c4e",2)
        line([(269,248),(326,248),(407,y+7),(766,y+7)],"#1e4536")
        text(424,y-24,"Vertex buffer" if not i else "Index buffer",21,IVORY,"bold")
        qty = min(7,amount) if not i else max(0,amount-7)
        text(998,y+4,f"{qty*unit//1024} KiB",23,GREEN if not i else COOL,align="r")
        for j in range(7 if i==0 else 1):
            color = (GREEN if not i else COOL) if j<qty else "#15352d"
            box(763+j*18,y-15,13,37,color)
    if amount<8:
        a=(t*10)%1
        x=269+490*a
        y=241+min(1,max(0,(x-325)/81))*(-50 if amount<7 else 53)
        plate(x,y-4,14,GREEN if amount<7 else COOL,"#759737","#495e21")
    text(161,342,"Memory mirror",21,IVORY,"bold","m")
    line([(42,367),(998,367)],GRID)
    text(42,391,"DRAW   /   PREPARE VERTICES   /   FILL REGION",16,DIM)
    text(998,391,"1 BLOCK = 64 KiB",16,IVORY,align="r")
    return finish()


def delta(t):
    card(358,"02   /   REGRESSION CHECK")
    text(42,111,"Same route, twice the traffic",33,IVORY,"bold")
    a=BASE["Traverse"]["bytes"]["import"]//1024
    b=p["bytes"]["import"]//1024
    assert b==2*a
    text(998,109,"+100%",32,GREEN,"bold","r")
    for x in (208,368,528,688,848):
        line([(x,152),(x,274)],GRID)
    for i,(label,value,color) in enumerate([("Baseline",a,DIM),("Candidate",b,GREEN)]):
        y=178+i*70
        text(42,y,label,21,IVORY,"bold")
        box(208,y-15,640*value/b,30,color)
        text(223+640*value/b,y,f"{value} KiB",20,color)
    # Keep both bars fixed. Move a ruler through the excess four tiles.
    x=528+int(320*(1-sin(t*2*pi+pi/2))/2)
    for xx in range(528,848,80):
        line([(xx,233),(xx,262)],BG,2)
    line([(x,215),(x,280)],IVORY,2)
    line([(528,201),(528,214),(848,214),(848,201)],IVORY)
    text(688,189,"+256 KiB",19,IVORY,"bold","m")
    line([(42,294),(998,294)],GRID)
    text(42,324,"TRAVERSE   /   MIRROR TO GPU",17,DIM)
    text(998,324,"4 EXTRA COPIES  x  64 KiB",17,GREEN,align="r")
    return finish()


def gif(fn, name, n, delay):
    frames = [fn(i/n) for i in range(n)]
    frames[0].save(OUT/(name+".gif"),save_all=True,append_images=frames[1:],
                   duration=delay,loop=0,disposal=1,optimize=True)
    frames[-1].save(OUT/(name+".png"))


def chart():
    rows = []
    maximum = p["bytes"]["import"]
    for i,(name,phase) in enumerate(RUN.items()):
        y = 155+i*70
        size = phase["bytes"]["import"]
        w = 610*size/maximum
        col = GREEN if name=="Traverse" else COOL
        rows.append(f'<text x="42" y="{y+7}">{name}</text>'
                    f'<rect x="227" y="{y-13}" width="{w}" height="26" fill="{col}"/>'
                    f'<text x="{244+w}" y="{y+7}" fill="{col}">{size//1024} KiB</text>')
    (OUT/"imports.svg").write_text(f'''<svg xmlns="http://www.w3.org/2000/svg" width="1040" height="360" viewBox="0 0 1040 360" role="img" aria-labelledby="title desc">
<title id="title">Mirror imports peak during traversal</title>
<desc id="desc">Synthetic trace. Idle 0 KiB. Traverse 512 KiB. Effects 128 KiB. Each phase lasts 120 frames.</desc>
<rect width="1040" height="360" fill="{BG}"/>
<g font-family="Consolas,monospace" font-size="19" fill="{GREEN}">
<text x="42" y="44">03   /   MIRROR IMPORTS</text>
<text x="998" y="44" fill="{DIM}" text-anchor="end">SYNTHETIC  /  120 FRAMES EACH</text>
</g>
<path d="M42 67 H998 M227 102 V321 M379.5 102 V321 M532 102 V321 M684.5 102 V321 M837 102 V321" stroke="#38544b"/>
<g font-family="Segoe UI,Arial,sans-serif" font-size="24" font-weight="600" fill="{IVORY}">
{''.join(rows)}
</g></svg>''',encoding="utf8")


if __name__ == "__main__":
    gif(flow,"traffic",60,90)
    gif(delta,"comparison",40,110)
    chart()
