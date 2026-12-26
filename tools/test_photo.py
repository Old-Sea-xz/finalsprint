from pathlib import Path
import sys, tempfile, unittest
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'finalsprint/scripts'))
from prepare_photo import prepare,rectify

class PhotoTests(unittest.TestCase):
    def test_exif_crop(self):
        with tempfile.TemporaryDirectory() as tmp:
            a,b=Path(tmp)/'a.jpg',Path(tmp)/'b.png'
            tags=Image.Exif()
            tags[274]=6
            Image.new('RGB',(240,120),'white').save(a,exif=tags)
            original=a.read_bytes()
            self.assertEqual(prepare(a,b,box=[0,0,500,1000])['size'],(60,240))
            with Image.open(b) as output:
                self.assertFalse(output.getexif())
            self.assertEqual(a.read_bytes(),original)
            with self.assertRaises(ValueError):prepare(a,b,box=[40,0,30,80])

    def test_perspective(self):
        im=Image.new('RGB',(200,200),'white')
        for y in range(18,40):
            for x in range(38,58):im.putpixel((x,y),(255,0,0))
        out=rectify(im,[200,100,800,100,900,900,100,900])
        self.assertEqual(out.getpixel((3,3)),(255,0,0))
        self.assertEqual(out.getpixel((155,3)),(255,255,255))
        with self.assertRaises(ValueError):rectify(im,[0,0,1000,1000,1000,0,0,1000])
