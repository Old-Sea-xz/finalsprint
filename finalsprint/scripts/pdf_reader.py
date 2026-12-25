"""PDFium bindings via pypdfium2 (Apache-2.0 / BSD-3-Clause)."""
from contextlib import closing
import math

from pypdfium2 import PdfDocument, raw


def valid_index(doc):
    return bool(raw.FPDF_DocumentHasValidCrossReferenceTable(doc))


def text(page):
    with closing(page.get_textpage()) as layer:
        return layer.get_text_bounded().replace("\r\n", "\n")


def raster(page, scale):
    w, h = page.get_size()
    if not (w > 0 and h > 0 and math.ceil(w*scale)*math.ceil(h*scale) <= 50_000_000):
        raise ValueError("PDF 页面尺寸超限")
    with closing(page.render(scale=scale)) as bitmap:
        return bitmap.to_pil().convert("RGB")
