import React, {useEffect, useRef, useState} from 'react'
import katex from 'katex'
import 'katex/dist/katex.min.css'
import {ChevronLeft, ChevronRight, Expand, Minus, Plus, RotateCcw, Pin, X} from 'lucide-react'
import {getAsset} from './store'

// KaTeX（MIT）只渲染公式，正文和题库中的标签均按文字显示。
export function Rich({text = ''}) {
  const tokens = String(text ?? '').split(/(\$\$[\s\S]+?\$\$|(?<!\\)\$(?!\$)(?:\\.|[^$\n])+(?<!\\)\$|\\\[[\s\S]+?\\\]|\\\([\s\S]+?\\\))/g)
  return <div className="rich">{tokens.map((part,i) => {
    if (i % 2 === 0) return <React.Fragment key={i}>{part.replace(/\\\$/g,'$')}</React.Fragment>
    const displayMode = part.startsWith('$$') || part.startsWith('\\[')
    const trim = displayMode || part.startsWith('\\(') ? 2 : 1
    const html = katex.renderToString(part.slice(trim,-trim), {displayMode, throwOnError:false, trust:false, output:'htmlAndMathml'})
    return <span className={displayMode?'formula-block':'formula'} key={i} dangerouslySetInnerHTML={{__html:html}} />
  })}</div>
}

export function useImage(courseId, path, visible) {
  const [url,setUrl] = useState('')
  useEffect(() => {
    let cancelled = false, objectUrl
    setUrl('')
    if (visible) getAsset(courseId,path).then(blob => {
      if (blob && !cancelled) {objectUrl=URL.createObjectURL(blob); setUrl(objectUrl)}
    }).catch(() => {})
    return () => {cancelled=true; if(objectUrl) URL.revokeObjectURL(objectUrl)}
  }, [courseId,path,visible])
  return url
}

export function Dialog({children,onClose,label,className=''}) {
  const ref = useRef(null)
  useEffect(() => {
    const dlg=ref.current
    if (!dlg.open) dlg.showModal()
    return () => {if(dlg.open) dlg.close()}
  }, [])
  return <dialog ref={ref} aria-label={label} className={'dialog '+className} onCancel={event=>{event.stopPropagation();event.preventDefault();onClose()}}
    onClick={event=>{if(event.target===ref.current) {const r=ref.current.getBoundingClientRect(); if(event.clientX<r.left||event.clientX>r.right||event.clientY<r.top||event.clientY>r.bottom) onClose()}}}>
    {children}</dialog>
}

// Original scanned pages in the legacy import lack EXIF orientation. Only correct reviewed files.
const scanAngles = new Map(Object.entries({
  "assets/paper-ca14803091bd2be86a4e9fa6ae840bbe.jpg": 90,
  "assets/paper-ce2ab4dc79b0d99ac2643a27f0fc8e6e.jpg": 90,
  "assets/paper-5eaf8fa7bc103a2ce8f04ae10b8911c3.jpg": 90,
  "assets/paper-a06b8c308e889d83c4999de9c4173b04.jpg": 180,
  "assets/paper-9ceeffe3fcec221d9db15ad9664fbaf7.jpg": 90,
  "assets/paper-ded610fbd6571fbeabd95cad7be52f32.jpg": 90,
  "assets/paper-718381d488275e3018ccf4e42d7a3ca4.jpg": 90,
  "assets/paper-66d2b08f069f10d24a4e6f41e46b5f59.jpg": 90,
  "assets/paper-20c7b3783f62f3f1088794063f0cbf9b.jpg": 90,
  "assets/paper-6a86cbd0a93db4e9ce1b65a17f7be01a.jpg": 90,
  "assets/paper-2c6ee6c981fd455d40918de38f294630.jpg": 90,
  "assets/paper-a4780a19f825da2ce341ed856e33bfdb.jpg": 90,
  "assets/paper-f885ee5fb3e81dd01b49e663eec630b7.jpg": 90,
  "assets/paper-b991cd3148755da50507ff1ab2c32776.jpg": 90,
  "assets/paper-75d01a4d2a43b1b014b854d36dfbd43b.jpg": 90,
  "assets/paper-7b5031c0f54e6f035bf6327b1f0d51bf.jpg": 90,
  "assets/paper-b4f8e6f2a43fb0266767eaf03d8709c4.jpg": 90,
  "assets/paper-35553040b01973095a5f51061932c3e8.jpg": 90,
  "assets/paper-bb17aede156e9080336e78240d1d8c0e.jpg": 90,
  "assets/paper-eb715181b4062319393bf4ba660616e6.jpg": 90,
  "assets/paper-f4142d0e74fc4e189d53e44871d5a197.jpg": 90,
  "assets/paper-96843eae4fe6e9f2400f100e90f03c50.jpg": 90,
  "assets/paper-e42d7d3c1ac85ab403ec19eb843e1f5a.jpg": 90,
  "assets/paper-a870cad34087e206203acd9c178e8ea5.jpg": 90,
  "assets/paper-8cfa43c099e7e24a4c26ab188837d5b8.jpg": 90,
  "assets/paper-940fddc07e043ac9eff83ffccd8b8e62.jpg": 90,
  "assets/paper-479ae20bdd798725fef4f2ed6f4e2d8d.jpg": 90,
  "assets/paper-352033e26705489c352e86514724353f.jpg": 90,
  "assets/paper-372504999f6366ba51dba8ad41adeb69.jpg": 90
}))
function scanStyle(item){
  const angle=scanAngles.get(item.path)
  if(!angle)return {}
  return {rotate:angle+'deg',...(angle===90?{width:'100cqh',height:'100cqw',maxWidth:'none',maxHeight:'none'}:{})}
}

function Thumb({item,courseId,index,open}) {
  const ref=useRef(null)
  const [show,setShow]=useState(false)
  useEffect(()=>{
    const obs=new IntersectionObserver(rows=>{if(rows.some(r=>r.isIntersecting)){setShow(true);obs.disconnect()}},{rootMargin:'240px'})
    obs.observe(ref.current);return ()=>obs.disconnect()
  },[])
  const url=useImage(courseId,item.path,show)
  return <figure ref={ref} className="reader-figure"><button type="button" className={'figure-trigger'+(scanAngles.has(item.path)?' scan-stage':'')} onClick={open} aria-label={'放大图 '+(index+1)}>
    {url?<img src={url} style={scanStyle(item)} alt={item.caption||'课程配图'}/>:<span>读取原图…</span>}
    <span className="expand-image"><Expand size={15}/></span>
  </button><section className="caption"><h4 className="g-label">配图</h4><Rich text={item.caption}/></section></figure>
}

function Lightbox({images,position,setPosition,courseId,onClose}) {
  const item=images[position]
  const url=useImage(courseId,item.path,true)
  const [view,setView]=useState({scale:1,x:0,y:0})
  const pointers=useRef(new Map()), previous=useRef(null)
  const stage=useRef(null)
  const reset=()=>setView({scale:1,x:0,y:0})
  useEffect(()=>{reset();pointers.current.clear();previous.current=null},[position])
  const clamp=v=>Math.min(6,Math.max(1,v))
  const zoom=factor=>setView(v=>{const scale=clamp(v.scale*factor);return scale===1?{scale,x:0,y:0}:{...v,scale}})
  function sample(){
    const [a,b]=[...pointers.current.values()]
    if(!a)return null
    return b?{x:(a.x+b.x)/2,y:(a.y+b.y)/2,dist:Math.hypot(a.x-b.x,a.y-b.y)}:{...a,dist:0}
  }
  function point(event){
    const r=stage.current.getBoundingClientRect()
    return {x:event.clientX-r.left-r.width/2,y:event.clientY-r.top-r.height/2}
  }
  function move(event){
    if(!pointers.current.has(event.pointerId))return
    const prev=previous.current
    pointers.current.set(event.pointerId,point(event))
    const next=sample();previous.current=next
    if(!prev||!next)return
    setView(v=>{
      const scale=clamp(v.scale*(prev.dist&&next.dist?next.dist/prev.dist:1))
      if(scale===1)return {scale:1,x:0,y:0}
      return {scale,x:next.x-(prev.x-v.x)*scale/v.scale,y:next.y-(prev.y-v.y)*scale/v.scale}
    })
  }
  const released=event=>{pointers.current.delete(event.pointerId);previous.current=sample()}
  return <Dialog label="原图查看" className="lightbox" onClose={onClose}><div className="light-head"><span>原图　{position+1} / {images.length}</span><button className="icon-btn" onClick={onClose} aria-label="关闭原图"><X/></button></div>
    <div className={'light-stage'+(scanAngles.has(item.path)?' scan-stage':'')} ref={stage} onPointerDown={e=>{e.currentTarget.setPointerCapture(e.pointerId);pointers.current.set(e.pointerId,point(e));previous.current=sample()}}
      onPointerMove={move} onPointerUp={released} onPointerCancel={released} onDoubleClick={()=>view.scale>1?reset():zoom(2)}>
      {url&&<img draggable="false" src={url} alt={item.caption} style={{...scanStyle(item),translate:view.x+'px '+view.y+'px',scale:view.scale}}/>}
    </div><div className="light-tools">
      <button className="icon-btn" disabled={position===0} aria-label="上一幅图" onClick={()=>setPosition(position-1)}><ChevronLeft/></button>
      <button className="icon-btn" onClick={()=>zoom(1/1.5)} aria-label="缩小"><Minus/></button>
      <button onClick={reset} aria-label="还原尺寸"><RotateCcw size={14}/> {Math.round(view.scale*100)}%</button>
      <button className="icon-btn" onClick={()=>zoom(1.5)} aria-label="放大"><Plus/></button>
      <button className="icon-btn" disabled={position===images.length-1} aria-label="下一幅图" onClick={()=>setPosition(position+1)}><ChevronRight/></button></div>
    <section className="caption"><h4 className="g-label">图 {position+1}</h4><Rich text={item.caption}/></section>
  </Dialog>
}

import {caption} from './sourceLabel'
export function Figures({images=[],courseId,strip=false}) {
  images=images.map((pic,i)=>({...pic,caption:caption(pic.caption,i)}))
  const [position,setPosition]=useState(null)
  const [page,setPage]=useState(0)
  if(!images.length)return null
  const thumb=(pic,i)=><Thumb key={pic.path+i} item={pic} index={i} courseId={courseId} open={()=>setPosition(i)}/>
  if(strip)return <section className="study-gallery">
    {images.length>1&&<div className="slide-pager">
      <button className="icon-btn" aria-label="上一页课件" disabled={!page} onClick={()=>setPage(page-1)}><ChevronLeft size={17}/></button>
      <select aria-label="跳转课件页" value={page} onChange={event=>setPage(Number(event.target.value))}>
        {images.map((image,i)=><option key={i} value={i}>{i+1} / {images.length}　{image.caption.split('\n')[0]}</option>)}
      </select>
      <button className="icon-btn" aria-label="下一页课件" disabled={page===images.length-1} onClick={()=>setPage(page+1)}><ChevronRight size={17}/></button>
    </div>}
    {thumb(images[page],page)}
    {position!==null&&<Lightbox images={images} courseId={courseId} position={position} setPosition={setPosition} onClose={()=>{setPage(position);setPosition(null)}}/>}
  </section>
  return <div className="figures">{thumb(images[0],0)}{images.length>1&&<section><h4 className="g-label">其余 {images.length-1} 张配图</h4>
    {images.slice(1).map((pic,i)=>thumb(pic,i+1))}</section>}
    {position!==null&&<Lightbox images={images} courseId={courseId} position={position} setPosition={setPosition} onClose={()=>setPosition(null)}/>}</div>
}

export function Template({item,course,progress,pin,compact=false,hideExample=false,hideCode=false}) {
  if(!item)return null
  const pinned=!!progress?.template_mastery?.[item.id]?.pinned
  const example=course.quiz_items.find(q=>q.id===item.worked_example_ref)
  return <article className={'template-card '+(compact?'compact':'')}>
    <div className="template-head"><h3>{item.title}</h3><button className={'icon-btn '+(pinned?'marked':'')} aria-pressed={pinned} aria-label={pinned?'取消重点模板':'标为重点模板'} onClick={()=>pin(item.id,!pinned)}><Pin size={17}/></button></div>
    <p className="section-label">题型识别</p><Rich text={item.trigger_signals.join('　·　')}/>
    <ol className="method-steps">{item.steps.map(s=><li key={s.step_no}><strong>{s.label}</strong>
      {s.formula_or_rule!==s.label&&<Rich text={s.formula_or_rule}/>}
      {s.trap_note&&<div className="trap"><b>易错</b><Rich text={s.trap_note}/></div>}</li>)}</ol>
    {!hideCode && item.pseudocode && <section className="pseudo"><h4 className="g-label">伪代码</h4><pre>{item.pseudocode}</pre></section>}
    {example&&!hideExample&&<section><h4 className="g-label">例题</h4><Rich text={example.stem}/><Rich text={example.explanation||example.answer}/></section>}
    {item.source_ref&&!compact&&!hideExample&&<small className="source">{item.source_ref}</small>}
  </article>
}
