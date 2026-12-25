"""Draw the FinalSprint book and lightning mark from geometric primitives."""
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
    scale = {'adaptive':.69,'round':.92,'web':.91}.get(style,1)
    def xy(x,y):
        return round(N*(.5+scale*(x-50)/100)),round(N*(.5+scale*(y-50)/100))
    def shape(color, points):
        pen.polygon([xy(*p) for p in points],color)
    def curve(a,b,c):
        return [tuple((1-t/32)**2*x+2*t/32*(1-t/32)*y+(t/32)**2*z for x,y,z in zip(a,b,c)) for t in range(33)]
    for side,col in [(1,'#104BCF'),(-1,'#1575F5')]:
        def page(points,color):
            shape(color,[(50+side*(x-50),y) for x,y in points])
        page([(50,40),(84,32),*curve((84,32),(88,31),(88,35)),(88,71),*curve((88,71),(88,75),(84,75)),*curve((84,75),(64,74),(50,82))],col)
        page([(50,32),*curve((50,32),(62,22),(78,21)),*curve((78,21),(81,21),(81,25)),(81,65),*curve((81,65),(81,67),(78,67)),*curve((78,67),(63,68),(50,78))], '#176BFF' if side==1 else '#41B3FF')
    shape('white',[(60,24),(39,53),(50,53),(42,76),(65,45),(54,45),(63,24)])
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
