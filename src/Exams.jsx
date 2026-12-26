import React,{useState,useEffect,useRef} from 'react'
import {Sketch,Timeline} from './Diagrams'
import {drawingTask,isPaper} from './diagramRules.js'
import {Rich,useImage} from './Reader'
import {questionKind} from './methods.js'
import {questionImage} from './sourceLabel.js'
import {AutoNote} from './Notes'
import {WrongBookButton} from './Review'
import {getSetting,setSetting} from './store'
import {mark,collect} from './exam'
import {printExam} from './native'
import './exam.css'

function Figure({image,id}){
 const url=useImage(id,image.path,true)
 return <figure>{url?<img src={url} alt={image.caption}/>:<span className="missing-image">读图中…</span>}<figcaption>{image.caption}</figcaption></figure>
}
const display=a=>Array.isArray(a)?a.join('、'):a
const letter=i=>String.fromCharCode(65+i)
const top=()=>window.scrollTo(0,0)
export default function Exams(props){
 const [active,open]=useState(null)
 if(active)return <Sheet {...props} {...active} close={()=>{open(null);top()}}/>
 return <div className="exam-index">{props.course.mock_papers.map(paper=><section key={paper.id}>
  <h2>{paper.title}</h2><p>{paper.minutes} 分钟　·　{paper.total} 分　·　{paper.questions.length} 题</p>
  <div className="exam-actions">{[['paper','纸笔试卷'],['write','电子作答'],['key','参考答案']].map(([mode,title])=>
   <button key={mode} onClick={()=>{open({paper,mode});top()}}>{title}</button>)}</div>
 </section>)}</div>
}

function Sheet({course,manifest,paper,mode,close,progress,update,notify,setPool,setPeak,features}){
 const [view,show]=useState(mode),[draft,setDraft]=useState(null),[chosen,pick]=useState([]),[busy,lock]=useState(false)
 const key='exam:'+JSON.stringify([manifest.course_id,manifest.version,paper.id])
 const answers=view==='key',writing=view==='write'
 const bank=new Map(course.quiz_items.map(q=>[q.id,q]))
 const sheet=useRef()
 const [submitted,confirmSubmission]=useState(false)
 useEffect(()=>{getSetting(key).then(v=>setDraft(v||{})).catch(()=>notify('读取答卷失败'))},[key])
 if(!draft)return <p>正在读取答卷…</p>
 const value=id=>draft['q:'+id]??''
 const strokes=id=>draft['drawing:'+id]||[]
 const count=paper.questions.filter(r=>value(r.quiz_id).length||strokes(r.quiz_id).length).length
 function write(id,v,prefix='q:'){
  const next={...draft,[prefix+id]:v}
  setDraft(next)
  setSetting(key,next).catch(()=>notify('本机草稿未保存'))
 }
 async function finish(){
  if(busy||!window.confirm('已作答 '+count+' / '+paper.questions.length+' 题，确认交卷并查看答案？'))return
  lock(true)
  try{
   await update(p=>{
    for(const {quiz_id:id} of paper.questions){
     const selected=value(id)||(strokes(id).length?'已在本机作图':'')
     if(selected.length)p.attempts.push({item_id:id,selected,is_correct:mark(bank.get(id),selected),attempt_id:crypto.randomUUID(),submitted_at:Date.now()})
    }
   })
   confirmSubmission(true);show('key');top()
  }catch{notify('交卷失败，请重试')}finally{lock(false)}
 }
 async function save(ids){
  lock(true)
  try{await update(p=>collect(p,ids,Date.now()));pick(old=>old.filter(id=>!ids.includes(id)));notify('已加入错题本')}
  catch{notify('加入失败，请重试')}finally{lock(false)}
 }
 async function print(){
  try{
   if(sheet.current.querySelector('.missing-image'))throw Error()
   await Promise.all([...sheet.current.querySelectorAll('img')].map(i=>i.decode()))
   await document.fonts.ready
   await printExam()
  }catch{notify('请确认配图已加载且系统支持打印')}
 }
 return <div className="exam-wrap">
 <div className="exam-actions exam-tools">
  <button onClick={close}>返回卷目</button>
  {writing?<button disabled={busy} onClick={finish}>交卷 · {count}/{paper.questions.length}</button>:<>
   <button onClick={print}>打印 / 保存 PDF</button>
   <button onClick={()=>{show(answers?'paper':'key');top()}}>{answers?'查看试卷':'核对答案'}</button>
  </>}
  {answers&&chosen.length>0&&<button disabled={busy} onClick={()=>save(chosen)}>批量加入错题本（{chosen.length}）</button>}
 </div>
 <article ref={sheet} className="exam-sheet" data-paper={paper.id} data-view={view}>
  <h2>{paper.title}</h2>
  <div className="exam-info">{answers?'参考答案及评分标准':('考试时间 '+paper.minutes+' 分钟　　满分 '+paper.total+' 分')}</div>
  {!answers&&!writing&&<div className="exam-name">姓名 ______________　学号 ______________</div>}
  {paper.questions.map(({quiz_id:id,points,section},i)=>{
    const q=bank.get(id),multi=q.q_type==='mcq_multi',choice=q.q_type.startsWith('mcq_'),v=value(id),saved=progress.sprint_pool[id],selected=chosen.includes(id)
    const result=mark(q,v)
    const heading=paper.questions[i-1]?.section!==section
    return <section className="exam-question" key={id}>
     {heading&&<h3>{section}</h3>}
     <div className="exam-stem"><b>{i+1}．</b><Rich text={q.stem}/><small>（{points} 分）</small></div>
     {q.images?.filter(image=>!isPaper(image)).map((img,j)=><Figure key={j} image={answers?img:questionImage(img,j)} id={manifest.course_id}/>)}
     {!answers&&choice&&q.options?.map((opt,j)=>{
      const a=letter(j)
      return <label key={a}>{writing&&<input type={multi?'checkbox':'radio'} name={'option'+i} checked={v.includes(a)} onChange={e=>write(id,multi?(e.target.checked?[...v,a].sort():v.filter(x=>x!==a)):a)}/>}<Rich text={a+'．'+opt.replace(/^[A-Z][.．、]\s*/,'')}/></label>
     })}
     {!answers&&!choice&&(writing?<textarea aria-label={'第'+(i+1)+'题作答'} placeholder="在此作答" rows={q.q_type==='cloze'?2:5} value={v} onChange={e=>write(id,e.target.value)}/>:<div style={{height:q.q_type==='cloze'?'10mm':drawingTask(q)?'80mm':Math.min(80,points*6)+'mm'}}/>)}
     {(writing||(submitted&&answers))&&<Sketch item={q} lines={strokes(id)} locked={answers} onChange={v=>write(id,v,'drawing:')}/>}
     {answers&&<>
      <div className="exam-solution">{questionKind(q)==='pseudocode'?<div className="code-answer"><strong>参考答案</strong><Rich text={display(q.answer)}/></div>:<Rich text={'参考答案　'+display(q.answer)}/>} <Rich text={q.explanation}/></div>
      <Timeline item={q}/>
      {q.solution_images?.map((img,j)=><Figure key={j} image={img} id={manifest.course_id}/>)}
     </>}
     {(writing||answers)&&<div className="exam-feedback">
       {answers&&submitted&&v.length>0&&<p>你的作答　{display(v)}　{result===null?'请按采分点核对':result?'正确':'答错'}</p>}
       {answers&&!saved?.in_pool&&<label><input type="checkbox" checked={selected} onChange={()=>pick(selected?chosen.filter(x=>x!==id):[...chosen,id])}/>选中第 {i+1} 题</label>}
       <WrongBookButton active={!!saved?.in_pool} disabled={busy} highlight={answers&&submitted&&v.length>0&&result===false} onSave={()=>save([id])}/>
     </div>}
     {(answers||writing)&&<AutoNote className="exam-note" aria-label={'第'+(i+1)+'题备注'} placeholder="本题备注（失焦保存）" key={id+':note:'+view} itemId={id} saved={saved} setPool={setPool}/>}
    </section>
  })}
 </article>
 {writing&&<div className="exam-actions"><button disabled={busy} onClick={finish}>提交整卷</button><button onClick={()=>{if(confirm('清空本机本卷的作答草稿？已提交记录会保留。')){setDraft({});setSetting(key,{});top()}}}>清空草稿</button></div>}
 </div>
}
