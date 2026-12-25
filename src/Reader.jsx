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
  return <dialog ref={ref} aria-label={label} className={'dialog '+className} onCancel={event=>{event.preventDefault();onClose()}}
    onClick={event=>{if(event.target===ref.current) {const r=ref.current.getBoundingClientRect(); if(event.clientX<r.left||event.clientX>r.right||event.clientY<r.top||event.clientY>r.bottom) onClose()}}}>
    {children}</dialog>
}

function Thumb({item,courseId,index,open}) {
  const ref=useRef(null)
  const [show,setShow]=useState(false)
  useEffect(()=>{
    const obs=new IntersectionObserver(rows=>{if(rows.some(r=>r.isIntersecting)){setShow(true);obs.disconnect()}},{rootMargin:'240px'})
    obs.observe(ref.current);return ()=>obs.disconnect()
  },[])
  const url=useImage(courseId,item.path,show)
  return <figure ref={ref} className="reader-figure"><button type="button" className="figure-trigger" onClick={open} aria-label={'放大图 '+(index+1)}>
    {url?<img src={url} alt={item.caption||'课程配图'}/>:<span>读取原图…</span>}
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
    <div className="light-stage" ref={stage} onPointerDown={e=>{e.currentTarget.setPointerCapture(e.pointerId);pointers.current.set(e.pointerId,point(e));previous.current=sample()}}
      onPointerMove={move} onPointerUp={released} onPointerCancel={released} onDoubleClick={()=>view.scale>1?reset():zoom(2)}>
      {url&&<img draggable="false" src={url} alt={item.caption} style={{transform:'translate('+view.x+'px,'+view.y+'px) scale('+view.scale+')'}}/>}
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
export function Figures({images=[],courseId}) {
  images=images.map((pic,i)=>({...pic,caption:caption(pic.caption,i)}))
  const [position,setPosition]=useState(null)
  if(!images.length)return null
  const thumb=(pic,i)=><Thumb key={pic.path+i} item={pic} index={i} courseId={courseId} open={()=>setPosition(i)}/>
  return <div className="figures">{thumb(images[0],0)}{images.length>1&&<section><h4 className="g-label">其余 {images.length-1} 张配图</h4>
    {images.slice(1).map((pic,i)=>thumb(pic,i+1))}</section>}
    {position!==null&&<Lightbox images={images} courseId={courseId} position={position} setPosition={setPosition} onClose={()=>setPosition(null)}/>}</div>
}

export function Template({item,course,progress,pin,compact=false,hideExample=false}) {
  if(!item)return null
  const pinned=!!progress?.template_mastery?.[item.id]?.pinned
  const example=course.quiz_items.find(q=>q.id===item.worked_example_ref)
  return <article className={'template-card '+(compact?'compact':'')}>
    <div className="template-head"><h3>{item.title}</h3><button className={'icon-btn '+(pinned?'marked':'')} aria-pressed={pinned} aria-label={pinned?'取消重点模板':'标为重点模板'} onClick={()=>pin(item.id,!pinned)}><Pin size={17}/></button></div>
    <p className="section-label">题型识别</p><Rich text={item.trigger_signals.join('　·　')}/>
    <ol className="method-steps">{item.steps.map(s=><li key={s.step_no}><strong>{s.label}</strong>
      {s.formula_or_rule!==s.label&&<Rich text={s.formula_or_rule}/>}
      {s.trap_note&&<div className="trap"><b>易错</b><Rich text={s.trap_note}/></div>}</li>)}</ol>
    {item.pseudocode && <section className="pseudo"><h4 className="g-label">伪代码</h4><pre>{item.pseudocode}</pre></section>}
    {example&&!hideExample&&<section><h4 className="g-label">例题</h4><Rich text={example.stem}/><Rich text={example.explanation||example.answer}/></section>}
    {item.source_ref&&!compact&&<small className="source">{item.source_ref}</small>}
  </article>
}
