"""在独立、断网的临时浏览器里用播放器原版排版导出两份 A4 PDF。"""
import argparse
import base64
import json
import re
from pathlib import Path

from playwright.sync_api import sync_playwright
from validate_and_pack import check_course, list_assets, image_signature, normalized


def render(course, assets, player, out):
    # Neither the user's browser profile nor the release package is written here.
    pictures = []
    for paper in course['mock_papers']:
        for row in paper['questions']:
            name = row['quiz_id']
            if not re.fullmatch(r'[A-Za-z0-9_.:-]+', name):
                raise ValueError("题号无效")
    ids = {row['quiz_id'] for p in course['mock_papers'] for row in p['questions']}
    paths = {img['path'] for q in course['quiz_items'] if q['id'] in ids for img in q.get('images',[])}
    for name in paths:
        data = assets[name].read_bytes()
        image_signature(name,data)
        ext = name.split('.')[-1]
        pictures.append([name,'image/'+('jpeg' if ext=='jpg' else ext),base64.b64encode(data).decode()])
    out.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as api:
        for channel in ['msedge','chrome',None]:
            try:
                browser=api.chromium.launch(channel=channel)
                break
            except Exception:
                if not channel:
                    raise
        page=browser.new_page(offline=True)
        page.set_default_timeout(20000)
        page.goto(player.resolve().as_uri())
        page.locator('.study-card').first.wait_for()
        # Draft only. Use the temporary demo namespace and never generate an unreviewed .frev.
        page.evaluate("""([course,images])=>new Promise((resolve,reject)=>{
          const req=indexedDB.open('FinalSprint')
          req.onerror=()=>reject(req.error)
          req.onsuccess=()=>{
            const db=req.result,id='finalsprint-demo'
            const tx=db.transaction(['courses','assets'],'readwrite')
            tx.oncomplete=()=>{db.close();resolve()}
            tx.onabort=()=>reject(tx.error)
            tx.objectStore('courses').put({id,course})
            for(const [path,type,b64] of images){
              const blob=new Blob([Uint8Array.from(atob(b64),x=>x.charCodeAt(0))],{type})
              tx.objectStore('assets').put({courseId:id,path,blob})
            }
          }
        })""",[course,pictures])
        page.reload()
        page.locator('.side-nav').get_by_text('模拟考试',exact=True).click()
        for i,paper in enumerate(course['mock_papers'],1):
            page.locator('.exam-index section').nth(i-1).get_by_text('纸笔试卷').click()
            for mode,label in [('paper','试卷'),('key','参考答案及评分标准')]:
                sheet=page.locator(f'.exam-sheet[data-view="{mode}"]')
                sheet.wait_for()
                if sheet.get_attribute('data-paper')!=paper['id'] or sheet.locator('.exam-question').count()!=len(paper['questions']):
                    raise ValueError("试卷编号或题量不一致")
                page.wait_for_function("!document.querySelector('.missing-image')")
                page.evaluate("async()=>{await document.fonts.ready;await Promise.all([...document.images].map(i=>i.decode()))}")
                if sheet.locator('.katex-error').count() or (mode=='paper' and sheet.locator('.exam-solution').count()):
                    raise ValueError('公式或试卷答案隔离失败')
                file=out/f'{i:02d}-{label}.pdf'
                page.pdf(path=str(file),format='A4',prefer_css_page_size=True,display_header_footer=False)
                print(paper['title'],file)
                if mode=='paper':
                    page.get_by_text('核对答案',exact=True).click()
            page.get_by_text('返回卷目',exact=True).click()
        browser.close()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('course',type=Path)
    parser.add_argument('--assets',type=Path)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--player',type=Path)
    args=parser.parse_args()
    course=normalized(json.loads(args.course.read_text('utf-8-sig')))
    assets=args.assets or args.course.parent/'assets'
    assets=list_assets(assets if assets.exists() else None)
    check_course(course,assets)
    if not course.get('mock_papers'):
        parser.error('当前课程未编排模拟卷')
    paths=[Path(__file__).resolve().parents[2]/'release/FinalSprint.html',Path.home()/'.workbuddy/FinalSprint/FinalSprint.html']
    player=args.player or next((p for p in paths if p.is_file()),None)
    if not player:
        parser.error('缺少期末速通 1.6+ 离线播放器 FinalSprint.html')
    render(course,assets,player,args.out)
