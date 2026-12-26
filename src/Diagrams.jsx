import React,{useEffect,useRef,useState} from 'react'
import {getSetting,setSetting} from './store'
import {drawingTask,timelines} from './diagramRules.js'
import './diagrams.css'

export function Timeline({item}){
 return timelines(item).map(({label,parts},index)=>{
   const start=parts[0].from,end=parts.at(-1).to
   const unit=Math.max(28,520/(end-start))
   const width=(end-start)*unit+32
   return <figure className="time-plot" key={index}>
    <figcaption>{label}执行时间轴{/\bms\b|毫秒/.test(item.stem)?'（ms）':''}</figcaption>
    <svg viewBox={'0 0 '+width+' 80'} style={{minWidth:width}} role="img" aria-label={parts.map(p=>p.name+' '+p.from+' 至 '+p.to).join('，')}>
     {parts.map(({name,from,to},i)=>{
       const x=16+(from-start)*unit,w=(to-from)*unit
       return <g key={i}>
        <rect x={x} y="6" width={w} height="39" fill={i%2?'#fff':'#eef4fb'} stroke="#667585"/>
        <text x={x+w/2} y="31">{name}</text><text x={x} y="66">{from}</text>
       </g>
     })}
     <text x={width-16} y="66">{end}</text>
    </svg>
   </figure>
 })
}

export function Sketch({item,courseId,lines,onChange,onInk,locked=false,allowScratch=false}){
 if(!allowScratch&&!drawingTask(item))return null
 if(onChange)return <Board lines={lines||[]} save={onChange} locked={locked}/>
 const name='sketch:'+JSON.stringify([courseId,item.id])
 return <LocalSketch key={name} name={name} onInk={onInk}/>
}

function LocalSketch({name,onInk}){
 const [lines,set]=useState(null),[error,fail]=useState('')
 useEffect(()=>{
   let active=true
   getSetting(name).then(data=>{if(active)set(data||[])}).catch(()=>{if(active)fail('草图读取失败')})
   return ()=>{active=false}
 },[name])
 useEffect(()=>{onInk?.(!!lines?.length)},[onInk,lines])
 return <>{lines&&<Board lines={lines} save={next=>{
   set(next)
   setSetting(name,next).catch(()=>fail('草图未保存，请检查本机存储空间'))
 }}/>} {error&&<p role="alert">{error}</p>}</>
}

function Board({lines,save,locked}){
 const [straight,rule]=useState(false),[stroke,preview]=useState('')
 const pen=useRef(null)
 function point(e){
   const r=e.currentTarget.getBoundingClientRect()
   return Math.round((e.clientX-r.left)*720/r.width)+','+Math.round((e.clientY-r.top)*360/r.height)
 }
 function begin(e){
   if(locked||pen.current||e.button!==0)return
   e.currentTarget.setPointerCapture(e.pointerId)
   const first=point(e)
   pen.current={first,id:e.pointerId,path:first}
   preview(first)
 }
 function move(e){
   const p=pen.current
   if(!p||e.pointerId!==p.id)return
   p.path=(straight?p.first:p.path)+' '+point(e)
   preview(p.path)
 }
 function end(e){
   if(!pen.current||pen.current.id!==e.pointerId)return
   if(e.type==='pointerup'){move(e);save([...lines,pen.current.path])}
   preview('');pen.current=null
 }
 if(locked&&!lines.length)return null
 return <section className="sketch-pad">
  <div><b>{locked?'我的作图':'作图草稿 · 本机'}</b>
  {!locked&&<>
   <button type="button" aria-pressed={!straight} onClick={()=>rule(false)}>手绘</button>
   <button type="button" aria-pressed={straight} onClick={()=>rule(true)}>直线</button>
   <button type="button" disabled={!lines.length} onClick={()=>save(lines.slice(0,-1))}>撤销</button>
   <button type="button" disabled={!lines.length} onClick={()=>{if(confirm('清空本题草图？'))save([])}}>清空</button>
  </>}</div>
  <svg viewBox="0 0 720 360" aria-label="作图区域" style={{touchAction:locked?'auto':'none'}} onPointerDown={begin} onPointerMove={move} onPointerUp={end} onPointerCancel={end}>
    <g stroke="#18466c" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" fill="none">
     {lines.map((path,i)=><polyline key={i} points={path}/>)}
     {stroke&&<polyline points={stroke}/>}
    </g>
  </svg>
 </section>
}
