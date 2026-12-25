"""Draw the FinalSprint rising score mark from geometric primitives."""
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / 'android/app/src/main/res'
N = 1536
def mark(style):
    canvas = Image.new('RGBA',(N,N))
    pen = ImageDraw.Draw(canvas)
    if style == 'round':
        pen.ellipse((0,0,N-1,N-1),'white')
    elif style == 'tile':
        pen.rounded_rectangle((14,14,N-15,N-15),345,'white','#e2ebf8',10)
    elif style == 'web':
        pen.rectangle((0,0,N,N),'white')
    scale = {'adaptive':.74,'round':.92,'web':.91}.get(style,1)
    def xy(x,y):
        return round(N*(.5+scale*(x-50)/100)),round(N*(.5+scale*(y-50)/100))
    def shape(color, points):
        pen.polygon([xy(*p) for p in points],color)
    # Clip the lattice to the launcher silhouette.
    alpha=canvas.getchannel('A')
    for j in range(-100,201,18):
        for dx in [-1,1]:
            pen.line([xy(j,0),xy(j+100*dx,100)],(232,242,253,255),width=7)
    if style!='adaptive':
        canvas.putalpha(alpha)
    # One continuous upward trace with a compact arrowhead.
    pts = [(19,69),(39,47),(53,58),(75,33)]
    width=10
    for i,(a,b) in enumerate(zip(pts,pts[1:])):
        for step in range(81):
            t=step/80
            x,y=[v+(u-v)*t for v,u in zip(a,b)]
            k=(step/80+i)/3
            color=tuple(round(lo+(hi-lo)*k) for lo,hi in zip((80,202,255),(30,100,244)))
            r=width/2
            pen.ellipse([xy(x-r,y-r),xy(x+r,y+r)],color)
    shape('#2066f5',[(58,26),(84,24),(82,50)])
    return canvas

def size(im,n):
    return im.resize((n,n),Image.Resampling.LANCZOS)

if __name__=='__main__':
    tile,circle,foreground,web=map(mark,['tile','round','adaptive','web'])
    for n in (192,512):
        size(web,n).save(ROOT/f'public/icon-{n}.png')
    size(web,96).save(ROOT/'src/brand.png')
    size(tile,256).save(ROOT/'tools/FinalSprint.ico',sizes=[(n,n) for n in (16,24,32,48,64,128,256)])
    for density,n in zip(['mdpi','hdpi','xhdpi','xxhdpi','xxxhdpi'],(48,72,96,144,192)):
        folder=RES/('mipmap-'+density)
        size(tile,n).save(folder/'ic_launcher.png')
        size(circle,n).save(folder/'ic_launcher_round.png')
        size(foreground,n*9//4).save(folder/'ic_launcher_foreground.png')
    for path in RES.glob('*/splash.png'):
        with Image.open(path) as previous:
            w,h=previous.size
        splash=Image.new('RGB',(w,h),'white')
        n=min(w,h)//3
        splash.paste(size(web,n),((w-n)//2,(h-n)//2))
        splash.save(path)
