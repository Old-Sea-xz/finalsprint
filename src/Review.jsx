import React,{useEffect,useRef,useState} from 'react'
import {createPortal} from 'react-dom'
import {Bookmark} from 'lucide-react'
import {Rich} from './Reader'
import './review.css'

export function SaveMark({item,features,saved,setPool,note,knowledge=false,after}){
 const button=useRef(null), hold=useRef(null), suppress=useRef(false)
 const [tip,show]=useState(null)
 const active=!!saved?.in_pool
 const target=knowledge?'考前30min · 必背要点':'错题本'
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
 if(!features.favorites)return null
 return <button ref={button} className="save-mark" type="button" aria-label={label} aria-pressed={active}
   onPointerEnter={e=>{if(e.pointerType==='mouse')reveal()}}
   onPointerDown={e=>{suppress.current=false;if(e.pointerType!=='mouse'){hide();hold.current=setTimeout(()=>{suppress.current=true;reveal()},420)}}}
   onPointerLeave={hide} onPointerCancel={hide} onPointerUp={e=>{if(e.pointerType!=='mouse')hide()}}
   onFocus={e=>{if(e.currentTarget.matches(':focus-visible'))reveal()}} onBlur={hide}
   onContextMenu={e=>e.preventDefault()}
   onClick={async e=>{e.stopPropagation();hide();if(suppress.current&&e.detail!==0)return
     await setPool(item.id,!active,note);after?.()
   }}>
   <Bookmark size={21} fill={active?'currentColor':'none'}/>
   {tip&&createPortal(<span className="save-tip" role="tooltip" style={tip}>{label}</span>,document.body)}
 </button>
}
export function Recall({item,progress,features,setPool}){
 if(!item?.recall?.length)return null
 return <section className="recall"><div className="review-line"><h5>必背要点</h5><SaveMark item={item} knowledge features={features} saved={progress.sprint_pool[item.id]} setPool={setPool}/></div>
 {progress.sprint_pool[item.id]?.note&&<label>备注<input key={item.id} maxLength={300} defaultValue={progress.sprint_pool[item.id].note} onBlur={e=>setPool(item.id,progress.sprint_pool[item.id].in_pool,e.target.value)}/></label>}
 {item.recall.map((line,i)=><Rich key={i} text={line}/>)}</section>
}

import {orderedCards} from './sprint.js'
const levels=['低','中','高']
export function Flashcards({course,progress,rate,features,setPool,peak=false}){
 const cards=orderedCards(course).filter(c=>c.recall?.length&&(!peak||progress.sprint_pool[c.id]?.in_pool))
 const grades=progress.grades||{}
 const [level,filter]=useState('全部'),[back,flip]=useState(false)
 const list=l=>cards.filter(c=>l==='全部'||(grades[c.id]?.level||'未评')===l)
 const [deck,deal]=useState(cards)
 const [total,setTotal]=useState(deck.length)
 function restart(l){const a=list(l);filter(l);deal(a);setTotal(a.length);flip(false)}
 const live=peak?deck.filter(x=>cards.some(c=>x.id===c.id)):deck
 const c=live[0]
 const size=total-deck.length+live.length
 if(!cards.length)return <p className="review-empty">{peak?'尚未收藏必背要点。可在考纲学习或闪卡中点书签加入。':'本课暂无必背要点。'}</p>
 function next(grade){
   let rest=live.slice(1)
   if(peak){if(!grade)rest.splice(3,0,c)}
   else rate(c.id,grade)
   deal(rest);flip(false)
 }
 return <section className="g-deck">
 <div className="review-line"><b>{peak?'必背要点':'知识点闪卡'} · 剩余 {live.length} / {size}</b>
 <div className="review-line"><label>熟练度 <select value={level} onChange={e=>restart(e.target.value)}>{['全部','未评',...levels].map(l=><option value={l} key={l}>{l} · {list(l).length}</option>)}</select></label>{c&&<SaveMark key={c.id} item={c} knowledge features={features} saved={progress.sprint_pool[c.id]} setPool={setPool} after={()=>{if(peak)flip(false)}}/>}</div></div>
 {c?<><progress value={size-live.length} max={size}/>
 <div className="g-face" role="button" tabIndex={0} onClick={()=>flip(!back)} onKeyDown={e=>{if(['Enter',' '].includes(e.key)){e.preventDefault();flip(!back)}}}>
 <small>{course.outline_nodes.find(n=>n.id===c.node_id).title}　/　{back?'必背要点':'知识点问题'}</small>
 <div key={c.id+back}>{back?c.recall.map((line,i)=><Rich key={i} text={line}/>):<h2>{c.prompt||((c.term||c.title)+'的要点是什么？')}</h2>}</div>
 <small>{back?'点击返回问题':'点击翻面看回答'}</small></div>
 {peak?<div className="g-rate"><button onClick={()=>next(false)}>没熟，再来</button><button onClick={()=>next(true)}>已记住，本轮划掉</button></div>:<>
 <div className="review-line"><b>熟练度</b><small>{grades[c.id]?.level?'上次评为'+grades[c.id]?.level:'选择后自动下一张'}</small></div>
 <div className="g-rate">{levels.map(l=><button key={l} onClick={()=>next(l)}>{l}</button>)}</div></>}</>:<div className="review-empty"><h2>{total?'本轮已完成':'该熟练度下暂无卡片'}</h2><button onClick={()=>restart('全部')}>重新查看全部</button></div>}
 </section>
}
