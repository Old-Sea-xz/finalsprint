"""Use the original FinalReview launcher from @capacitor/cli (MIT)."""
from pathlib import Path
import tarfile
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / 'android/app/src/main/res'
CLI = ROOT / 'node_modules/@capacitor/cli'

def size(im,n):
    return im.resize((n,n),Image.Resampling.LANCZOS)

if __name__=='__main__':
    with tarfile.open(CLI/'assets/android-template.tar.gz') as archive:
        for density in ['mdpi','hdpi','xhdpi','xxhdpi','xxxhdpi']:
            for suffix in ['', '_round', '_foreground']:
                name=f'mipmap-{density}/ic_launcher{suffix}.png'
                (RES/name).write_bytes(archive.extractfile('app/src/main/res/'+name).read())
    fg=Image.open(RES/'mipmap-xxxhdpi/ic_launcher_foreground.png').convert('RGBA')
    fg=fg.crop(fg.getbbox())
    web=Image.new('RGB',fg.size,'white')
    web.paste(fg,mask=fg.getchannel('A'))
    for n in (192,512):
        size(web,n).save(ROOT/f'public/icon-{n}.png')
    size(web,96).save(ROOT/'src/brand.png')
    # Windows does not apply a launcher mask. Keep the original grid and mark.
    tile=Image.new('RGBA',(1024,1024))
    mask=Image.new('L',(840,840),0)
    ImageDraw.Draw(mask).rounded_rectangle((0,0,839,839),radius=210,fill=255)
    tile.paste(size(web,840),(92,92),mask)
    size(tile,256).save(ROOT/'tools/FinalSprint.ico',sizes=[(n,n) for n in (16,24,32,48,64,128,256)])
    for path in RES.glob('*/splash.png'):
        with Image.open(path) as previous:
            w,h=previous.size
        splash=Image.new('RGB',(w,h),'white')
        n=min(w,h)//3
        splash.paste(size(web,n),((w-n)//2,(h-n)//2))
        splash.save(path)
