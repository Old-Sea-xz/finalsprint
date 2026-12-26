import React,{useEffect,useRef,useState} from 'react'
import {createPortal} from 'react-dom'
import {Bookmark,Zap,Check,Plus} from 'lucide-react'
import {inPeak} from './sprint.js'
import {Rich} from './Reader'
import './review.css'

import {AutoNote} from './Notes'

export function WrongBookButton({active,disabled=false,highlight=false,onSave}){
 const [pending,setPending]=useState(false)
 const busy=useRef(false)
 async function save(){
   if(busy.current||active||disabled)return
   busy.current=true
   setPending(true)
   try{await onSave()}catch{/* 保存失败时由进度或试卷面板提示，保留当前草稿 */}
   finally{busy.current=false;setPending(false)}
 }
 const Icon=active?Check:Plus
 return <button type="button" className={'wrongbook-button'+(highlight&&!active?' highlight':'')}
   data-saved={active?'true':'false'} disabled={active||pending||disabled} aria-busy={pending} onClick={save}>
   <Icon size={16} aria-hidden="true" strokeWidth={2.1}/>
   {active?'已加入错题本':pending?'加入中…':'加入错题本'}
 </button>
}

export function PeakMark({kind,item,progress,features,setPeak,note}){
 if(!setPeak||!features?.favorites||!['calc','code'].includes(kind))return null
 return <SaveMark {...{item,features}} saved={{in_pool:inPeak(progress,kind,item.id)}} peakKind={kind}
   setPool={(id,next)=>setPeak(kind,id,next,note)}/>
}
export function SaveMark({item,features,saved,setPool,note,knowledge=false,after,peakKind}){
 const button=useRef(null), hold=useRef(null), suppress=useRef(false)
 const [tip,show]=useState(null)
 const active=!!saved?.in_pool
 const target=peakKind?'考前30min · 解题流程':'考前30min · 必背要点'
 const Mark=peakKind?'zap':'bookmark'
 const label=(active?'移出':'加入')+target
 function hide(){clearTimeout(hold.current);show(null)}
 function reveal(){
   const r=button.current.getBoundingClientRect()
   const width=Math.min(16*label.length+36,innerWidth-16)
   show({left:Math.max(8,Math.min(innerWidth-width-8,r.left+r.width/2-width/2)),top:r.top>54?r.top-49:r.bottom+7,width})
 }
 useEffect(()=>{
   const esc=e=>{if(e.key==='Escape')hide()}
   window.addEventListener('scroll',hide,true)
   window.addEventListener('resize',hide)
   window.addEventListener('blur',hide)
   window.addEventListener('keydown',esc)
   return ()=>{clearTimeout(hold.current);window.removeEventListener('scroll',hide,true);window.removeEventListener('resize',hide);window.removeEventListener('blur',hide);window.removeEventListener('keydown',esc)}
 },[])
 if(!features.favorites||(!knowledge&&!peakKind))return null
 const Icon=peakKind?Zap:Bookmark
 return <button ref={button} className="save-mark" data-mark={Mark} type="button" aria-label={label} aria-pressed={active}
   onPointerEnter={e=>{if(e.pointerType==='mouse')reveal()}}
   onPointerDown={e=>{suppress.current=false;if(e.pointerType!=='mouse'){hide();hold.current=setTimeout(()=>{suppress.current=true;reveal()},420)}}}
   onPointerLeave={hide} onPointerCancel={hide} onPointerUp={e=>{if(e.pointerType!=='mouse')hide()}}
   onFocus={e=>{if(e.currentTarget.matches(':focus-visible'))reveal()}} onBlur={hide}
   onContextMenu={e=>e.preventDefault()}
   onClick={async e=>{e.stopPropagation();hide();if(suppress.current&&e.detail!==0)return
     await setPool(item.id,!active,note);after?.()
   }}>
   <Icon size={21} fill={active?'currentColor':'none'}/>
   {tip&&createPortal(<span className="save-tip" role="tooltip" style={tip}>{label}</span>,document.body)}
 </button>
}
export function Recall({item,progress,features,setPool}){
 if(!item?.recall?.length)return null
 return <section className="recall"><div className="review-line"><h5>必背要点</h5><SaveMark item={item} knowledge features={features} saved={progress.sprint_pool[item.id]} setPool={setPool}/></div>
 {progress.sprint_pool[item.id]?.note&&<label>备注<AutoNote key={item.id} itemId={item.id} saved={progress.sprint_pool[item.id]} setPool={setPool}/></label>}
 {item.recall.map((line,i)=><Rich key={i} text={line}/>)}</section>
}

import {orderedCards} from './sprint.js'
const levels=['低','中','高']
export function Flashcards({course,progress,rate,features,setPool,peak=false}){
 const cards=orderedCards(course).filter(c=>c.recall?.length&&(!peak||progress.sprint_pool[c.id]?.in_pool))
 const grades=progress.grades||{}
 const [level,filter]=useState('全部'),[back,flip]=useState(false)
 const list=l=>cards.filter(c=>l==='全部'||(grades[c.id]?.level||'未评')===l)
 const [saving,setSaving]=useState(false)
 const [failure,setFailure]=useState('')
 const [step,advance]=useState(0)
 const [deck,deal]=useState(cards)
 const [total,setTotal]=useState(deck.length)
 function restart(l){const a=list(l);filter(l);deal(a);setTotal(a.length);flip(false)}
 const live=peak?deck.filter(x=>cards.some(c=>x.id===c.id)):deck
 const c=live[0]
 const size=total-deck.length+live.length
 if(!cards.length)return <p className="review-empty">{peak?'尚未收藏必背要点。可在考纲学习或闪卡中点书签加入。':'本课暂无必背要点。'}</p>
 async function next(grade){
   if(saving)return
   setSaving(true)
   setFailure('')
   try{
     await rate(c.id,grade)
     const rest=live.slice(1)
     if(peak && grade==='低' && (level==='全部'||level==='低'))rest.splice(3,0,c)
     deal(rest)
     flip(false)
     advance(n=>n+1)
   }catch{setFailure('熟练度未保存，请重试。')}
   finally{setSaving(false)}
 }
 return <section className="g-deck">
 <div className="review-line"><b>{peak?'必背要点':'知识点闪卡'} · 剩余 {live.length} / {size}</b>
 <div className="review-line"><label>熟练度 <select disabled={saving} value={level} onChange={e=>restart(e.target.value)}>{['全部','未评',...levels].map(l=><option value={l} key={l}>{l} · {list(l).length}</option>)}</select></label>{c&&<SaveMark key={c.id} item={c} knowledge features={features} saved={progress.sprint_pool[c.id]} setPool={setPool} after={()=>{if(peak)flip(false)}}/>}</div></div>
 {c?<><progress value={size-live.length} max={size}/>
 <div className="card-page" key={JSON.stringify([step,c.id])}>
  <div className={'g-face'+(back?' showing-answer':'')} role="button" aria-pressed={back} tabIndex={0}
   onClick={()=>flip(!back)} onKeyDown={e=>{if(['Enter',' '].includes(e.key)){e.preventDefault();if(!e.repeat)flip(!back)}}}>
   {[false,true].map(answer=><div key={String(answer)} className={'card-side'+(answer?' card-answer':'')} aria-hidden={answer!==back}>
    <small>{course.outline_nodes.find(n=>n.id===c.node_id).title}　/　{answer?'必背要点':'知识点问题'}</small>
    <div>{answer?c.recall.map((line,i)=><Rich key={i} text={line}/>):<h2>{c.prompt||((c.term||c.title)+'的要点是什么？')}</h2>}</div>
    <small>{answer?'点击返回问题':'点击翻面看回答'}</small>
   </div>)}
  </div>
 </div>
 <div className="review-line"><b>熟练度</b><small>{peak?'低：再练一次　中、高：本轮划掉':'选择后自动下一张'}</small></div>
 <div className="g-rate">{levels.map(l=><button key={l} disabled={saving} aria-pressed={grades[c.id]?.level===l} onClick={()=>next(l)}>{l}</button>)}</div>
 {failure&&<p role="alert">{failure}</p>}
 </>:<div className="review-empty"><h2>{total?'本轮已完成':'该熟练度下暂无卡片'}</h2><button onClick={()=>restart('全部')}>重新查看全部</button></div>}
 </section>
}
