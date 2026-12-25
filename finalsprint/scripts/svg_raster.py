"""用旧播放器已有的 Playwright（Apache-2.0）保留 SVG 的中文排版和箭头。"""

from pathlib import Path
import subprocess


RENDER = """
const { chromium } = require('playwright');
const fs = require('node:fs');
(async () => {
  const svg = fs.readFileSync(0);
  const browser = await chromium.launch({ channel: 'msedge' });
  try {
    const page = await browser.newPage({deviceScaleFactor: 2});
    await page.setContent('<style>body{margin:0;background:white}img{display:block}</style><img>');
    const image = page.locator('img');
    await image.evaluate(async (img, data) => {
      img.src = 'data:image/svg+xml;base64,' + data;
      await img.decode();
    }, svg.toString('base64'));
    await image.evaluate((img, size) => {img.width=size[0]; img.height=size[1]}, process.argv.slice(2).map(Number));
    await image.screenshot({path: process.argv[1], animations: 'disabled'});
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
"""


def rasterize_svg(svg, output, old_root):
    from xml.etree import ElementTree

    element = ElementTree.fromstring(svg)
    width, height = map(float, element.attrib["viewBox"].replace(",", " ").split()[2:])
    subprocess.run(
        ["node", "-e", RENDER, str(Path(output).resolve()), str(round(width)), str(round(height))],
        cwd=Path(old_root) / "frontend", input=svg.encode("utf-8"), check=True,
    )
