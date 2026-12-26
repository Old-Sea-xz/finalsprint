"""Prepare a local question figure from an agent-reviewed page. Coordinates use a 0–1000 frame."""
import argparse
import hashlib
import json
import math
from pathlib import Path
from PIL import Image, ImageOps


def rectify(page, corners):
    if len(corners)!=8 or not all(0<=v<=1000 for v in corners):
        raise ValueError("四角坐标须在 0～1000")
    pts=[(page.width*x/1000,page.height*y/1000) for x,y in zip(corners[::2],corners[1::2])]
    edges=[(b[0]-a[0],b[1]-a[1]) for a,b in zip(pts,pts[1:]+pts[:1])]
    if any(x*v-y*u<4 for (x,y),(u,v) in zip(edges,edges[1:]+edges[:1])):
        raise ValueError("请按左上、右上、右下、左下排列四角，不能交叉或退化")
    w,h=[round(max(math.hypot(*edges[i]),math.hypot(*edges[i+2]))) for i in (0,1)]
    if min(w,h)<8 or w*h>24000000:
        raise ValueError("矫正尺寸超出范围")
    (x0,y0),(x1,y1),(x2,y2),(x3,y3)=pts
    # Map a unit square to the source quadrilateral, then scale output pixel coordinates.
    a,b=x1-x2,x3-x2
    c,d=y1-y2,y3-y2
    u,v=x0-x1+x2-x3,y0-y1+y2-y3
    g,k=(u*d-b*v)/(a*d-b*c),(a*v-u*c)/(a*d-b*c)
    coeff=((x1-x0+g*x1)/w,(x3-x0+k*x3)/h,x0,
           (y1-y0+g*y1)/w,(y3-y0+k*y3)/h,y0,g/w,k/h)
    return page.transform((w,h),Image.Transform.PERSPECTIVE,coeff,Image.Resampling.BICUBIC)


def prepare(source,output,turn=0,corners=None,box=None):
    if output.suffix.lower()!='.png' or source.resolve()==output.resolve():
        raise ValueError("请输出到独立的 PNG 文件")
    if turn not in (0,90,180,270):
        raise ValueError("只接受整直角旋转")
    with Image.open(source) as raw:
        if raw.width*raw.height>50000000:
            raise ValueError("原图超过 5000 万像素")
        page=ImageOps.exif_transpose(raw).convert('RGB')
    if turn:
        page=page.rotate(-turn,expand=True)
    if corners is not None:
        page=rectify(page,corners)
    if box is not None:
        l,t,r,b=box
        if not (0<=l<r<=1000 and 0<=t<b<=1000):
            raise ValueError("裁剪框须为左、上、右、下，取值 0～1000")
        page=page.crop((int(l*page.width/1000),int(t*page.height/1000),
                        math.ceil(r*page.width/1000),math.ceil(b*page.height/1000)))
    if min(page.size)<8:
        raise ValueError("裁图过小")
    page.info.clear()
    output.parent.mkdir(parents=True,exist_ok=True)
    page.save(output)
    return dict(source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                clockwise=turn,corners=corners,box=box,size=page.size,
                result_sha256=hashlib.sha256(output.read_bytes()).hexdigest())


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--turn",type=int,default=0)
    parser.add_argument("--corners",type=int,nargs=8)
    parser.add_argument("--box",type=int,nargs=4)
    args=parser.parse_args()
    print(json.dumps(prepare(**vars(args))))
