import {Flashcards,SaveMark} from './Review'
import {source} from './sourceLabel'
import React, {useEffect, useMemo, useRef, useState} from 'react'
import {ArrowDown, ArrowLeft, ArrowRight, BookmarkCheck, BookmarkPlus, Check, ChevronDown, ChevronLeft, ChevronRight, CircleCheck, CircleX, Eye, Layers3, ListChecks, ListRestart, NotebookPen, Pin, RotateCcw, Trash2, Zap} from 'lucide-react'
import {Figures, Rich, Template} from './Reader.jsx'
import './practice.css'

const typeNames = {self_test:'考纲自测',mcq_single: '单选题', mcq_multi: '多选题', cloze: '填空题', short_answer: '简答题', calculation: '计算与推导'}
const trackNames = {memory: '记忆轨', compute: '计算轨'}
const filterNames = {all: '全部', compute: '计算轨', memory: '记忆轨', high: '历史高频', focus: '教师重点'}
const getTitle = item => item.stem || item.term || item.title
import {examCount,sprintPlan} from './sprint.js'
const splitNote = text => Array.from(text).slice(0, 300).join('')
const letter = i => String.fromCharCode(65 + i)
const optionText = option => option.replace(/^\s*[A-Z][.．、]\s*/, '')
// 较早的内部课程包把“仅供参考”保存在旧库字段中。
const hasAnswer = item => item.answer != null && item.answer_status !== 'unavailable'
  && !(item.q_type?.startsWith('mcq_') && item.legacy?.verification_status === 'reference_only')
const quizLabel = item => item.q_type === "mcq_single" && (item.legacy?.type==="true_false"||item.source_ref?.startsWith("判断题")) ? "判断题" : item.q_type === "short_answer" && item.source_ref?.startsWith("综合分析题") ? "综合分析题" : typeNames[item.q_type]
const labelOf = item => quizLabel(item) || (item.term ? '概念卡' : item.dimensions ? '辨析卡' : '计算模板')

function Filters({active, select, high, count, features, course}) {
  return <div className="practice-filters" role="group" aria-label="按轨道筛选">
    {(high ? ['all','compute','memory'] : ['all','compute','memory']).filter(id=>
      id==='all'||(id==='compute'&&features.compute)||(id==='memory'&&features.canRemember&&features.compute)||
      (id==='high'&&course.quiz_items.some(q=>examCount(q)>=2))||(id==='focus'&&course.quiz_items.some(q=>q.teacher_focus))).map(id =>
      <button type="button" key={id} aria-pressed={active === id} onClick={() => select(id)}>{filterNames[id]}</button>)}<span className="filter-count">{count} {high ? '题' : '项'}</span>
  </div>
}

function BlankState({icon: Icon, title, children}) {
  return <section className="practice-empty"><Icon size={32} strokeWidth={1.4} /><h2>{title}</h2><p>{children}</p></section>
}

function Answer({item, courseId}) {
  if (item.term) return <>{item.lesson?.question && <strong><Rich text={item.lesson.question}/></strong>}<Rich text={item.definition} />{item.key_points?.length > 0 && <ul>{item.key_points.map((point, i) => <li key={i}><Rich text={point}/></li>)}</ul>}</>
  if (item.dimensions) return <>{item.dimensions.map((dimension, i) => <section className="practice-compare" key={i}><h4>{dimension.heading}</h4>{dimension.items.map((sub, j) => <div key={j}><b>{sub.name}</b><Rich text={sub.diff_point}/></div>)}</section>)}<Rich text={item.summary}/></>
  if (item.steps) return <ol>{item.steps.map(step => <li key={step.step_no}><b>{step.label}</b><Rich text={step.formula_or_rule}/></li>)}</ol>
  if (!hasAnswer(item)) return <p>原资料未提供确定答案。</p>
  if (item.q_type?.startsWith('mcq_')) {
    const keys = Array.isArray(item.answer) ? item.answer : [item.answer]
    return <><p>参考选项 <strong>{keys.join('、')}</strong></p>{keys.map(key => {
      const text = item.options?.[String(key).charCodeAt(0) - 65]
      return text ? <div key={key}><Rich text={text}/></div> : null
    })}</>
  }
  return <Rich text={Array.isArray(item.answer) ? item.answer.join('\n') : String(item.answer)}/>
}

function NoteInput({value, update, id}) {
  return <label className="practice-note" htmlFor={id}><NotebookPen size={16} aria-hidden="true"/><input id={id} value={value} onChange={e => update(splitNote(e.target.value))} placeholder="本题备注（选填）" aria-label="本题备注，最多300个字" /><small>{Array.from(value).length}/300</small></label>
}

export function PoolControl({item, saved, setPool, highlight, features, quick}) {
  const [note, edit] = useState(saved?.note || '')
  const inPool = Boolean(saved?.in_pool)
  return <div className={'practice-collect' + (highlight ? ' emphasis' : '')}>
    <NoteInput value={note} update={edit} id={'note-'+item.id}/>
    {quick?<button onClick={()=>setPool(item.id,true,note,false)}>移出考前30min</button>:<SaveMark {...{item,features,saved,setPool,note}}/>}
    {note !== (saved?.note || '') && <button type="button" className="practice-plain" onClick={() => setPool(item.id, Boolean(saved?.in_pool), note)}>保存备注</button>}
  </div>
}

export function Question({item, features, manifest, course, progress, pin, setPool, submitAttempt, node, position, count, move}) {
  const [selected, choose] = useState([])
  const [draft, editDraft] = useState('')
  const [submitted, finish] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const lock = useRef(false)
  const choice = item.q_type.startsWith('mcq_')
  const multi = item.q_type === 'mcq_multi'
  const template = !course.quick && item.linked_template_id && course.derivation_chains.find(t => t.id === item.linked_template_id)
  const courseId = manifest.course_id
  async function submit() {
    if (lock.current || submitted || (choice && !selected.length)) return
    lock.current = true
    setBusy(true)
    setError('')
    const given = choice ? (multi ? selected : selected[0]) : draft
    const available = hasAnswer(item)
    const expected = (Array.isArray(item.answer) ? item.answer : [item.answer]).map(String).sort()
    const correct = choice && available ? [...selected].sort().join(',') === expected.join(',') : null
    try {
      await submitAttempt({item_id: item.id, selected: given, is_correct: correct})
      finish({correct})
    } catch (err) { setError(err?.message || '这次提交未保存，请重试。') }
    finally { lock.current = false; setBusy(false) }
  }
  return <article className="practice-paper">
    <div className="practice-paper-meta"><span className="practice-track"><i/>{trackNames[item.track]}</span><span>{quizLabel(item)}</span>{examCount(item)>=2 && <span className="practice-hot">历史高频</span>}{item.teacher_focus && <span className="practice-hot">教师重点</span>}<span className="practice-index">第 {position + 1} / {count} 题</span></div>
    {node && <p className="practice-context">{node.title}</p>}
    {(item.teacher_focus || item.exam_refs?.length>0) && <section className="practice-context"><h4 className="g-label">重点依据</h4>
      {item.teacher_focus && <p>{item.teacher_focus.quote} · {item.teacher_focus.source}</p>}
      {item.exam_refs?.map((r,i)=><p key={i}>{r.exam_id} · {r.source}</p>)}</section>}
    <div className="practice-stem"><Rich text={item.stem}/></div>
    {item.q_type === 'cloze' && !submitted && <div className="practice-cloze"><Eye size={14}/>填空答案已遮住</div>}
    {!!item.images?.length && <Figures images={item.images} courseId={courseId}/>}
    {choice ? <div className="practice-options" role="group" aria-label={multi ? '多选答案' : '单选答案'}>
      {item.options.map((option, i) => {
        const key = letter(i)
        const picked = selected.includes(key)
        return <button type="button" key={key} disabled={Boolean(submitted) || busy} aria-pressed={picked} onClick={() => choose(old => multi ? old.includes(key) ? old.filter(k => k !== key) : [...old,key].sort() : [key])} className={picked ? 'picked' : ''}><span className="practice-letter">{picked && multi ? <Check size={14}/> : key}</span><Rich text={optionText(option)}/></button>
      })}
    </div> : <section className="practice-draft"><h4 className="g-label"><NotebookPen size={16}/> 写草稿（选填）</h4><textarea aria-label="答题草稿" placeholder="写下思路或关键词" value={draft} readOnly={Boolean(submitted)} onChange={e => editDraft(e.target.value)}/></section>}
    {!submitted && <button className="practice-primary" type="button" onClick={submit} disabled={busy || (choice && !selected.length)}>{busy ? '正在保存…' : choice ? '提交答案' : '提交并查看参考'}<ArrowRight size={16}/></button>}
    {error && <p role="alert">{error}</p>}
    <PoolControl quick={course.quick} key={item.id+':'+(progress.sprint_pool?.[item.id]?.updated_at||0)} item={item} saved={progress.sprint_pool?.[item.id]} setPool={setPool} features={features} highlight={submitted?.correct===false}/>
    {submitted && <section className="practice-feedback" aria-live="polite">
      <h3>{submitted.correct === null ? <NotebookPen size={19}/> : submitted.correct ? <CircleCheck size={19}/> : <CircleX size={19}/>}
        {submitted.correct === null ? '作答参考' : submitted.correct ? '回答正确' : '这题答错了'}</h3>
      <Answer item={item} courseId={courseId}/>
      {item.explanation && item.explanation !== item.answer && <div className="practice-explanation"><h4>解析</h4><Rich text={item.explanation}/></div>}
      {template && <section className="practice-linked"><h4 className="g-label"><Layers3 size={17}/>关联计算模板</h4><Template item={template} course={course} progress={progress} pin={pin} compact/></section>}
    </section>}
    {item.source_ref && <div className="practice-source">来源　{source(item)}</div>}
    <footer className="practice-pager"><button type="button" className="practice-plain" disabled={position === 0} onClick={() => move(position - 1)}><ChevronLeft size={15}/>上一题</button><span>{position + 1} / {count}</span>{position < count - 1
      ? <button type="button" className="practice-plain" onClick={() => move(position + 1)}>下一题<ChevronRight size={15}/></button>
      : <button type="button" className="practice-plain" disabled={count < 2} onClick={() => move(0)}><ListRestart size={15}/>回到首题</button>}</footer>
  </article>
}

function PracticeView(props) {
  const {course, initialQuiz, initialFilter, onPosition, features} = props
  const valid = initialFilter==='compute'?features.compute:initialFilter==='memory'?features.canRemember&&features.compute:initialFilter==='high'?course.quiz_items.some(q=>examCount(q)>=2):initialFilter==='focus'?course.quiz_items.some(q=>q.teacher_focus):false
  const [filter, setFilter] = useState(valid ? initialFilter : 'all')
  const [currentId, setCurrent] = useState(initialQuiz || course.quiz_items[0]?.id)
  const nodes = useMemo(() => new Map(course.outline_nodes.map(n => [n.id,n])), [course])
  const counts = useMemo(() => {
    const map = new Map()
    for (const q of course.quiz_items) map.set(q.node_id, (map.get(q.node_id) || 0) + 1)
    return map
  }, [course])
  const [topic, setTopic] = useState(props.initialTopic || '')
  const listFor = f => props.eligible.filter(q => (!topic || q.node_id === topic) && (f === 'all' || f === q.track || (f === 'high' && examCount(q)>=2) || (f === 'focus' && q.teacher_focus)))
  const list = listFor(filter), pos = Math.max(list.findIndex(q => q.id === currentId), 0), item = list[pos]
  useEffect(() => { if (item) onPosition?.(item.id, filter, topic) }, [item?.id, filter, topic, onPosition])
  function go(id) { if (id) setCurrent(id) }
  return <section className="practice-view">
    <label className="topic-picker">专题练习
      <select value={topic} onChange={event => {
        const id = event.target.value
        setTopic(id)
        setFilter('all')
        go(course.quiz_items.find(q => !id || q.node_id === id)?.id)
      }}>
        <option value="">全部专题 · {course.quiz_items.length} 题</option>
        {course.outline_nodes.filter(n => counts.has(n.id)).map(n =>
          <option value={n.id} key={n.id}>{n.title} · {counts.get(n.id)} 题</option>)}
      </select>
    </label>
    <Filters features={features} course={course} active={filter} high count={list.length} select={f => { setFilter(f); const next = listFor(f); go(next.find(q => q.id === currentId)?.id || next[0]?.id) }}/>
    {item ? <Question key={item.id} {...props} item={item} node={nodes.get(item.node_id)} position={pos} count={list.length} move={i => go(list[i]?.id)}/> : <BlankState title="当前范围没有练习题" icon={ListChecks}>{filter==='high'?'同一考点须有至少两场独立考试的记录。':filter==='focus'?'暂无对应到具体题目的教师重点。':filter==='compute'?'此范围没有手算、推导或伪代码任务。':'请切换专题、轨道或将重点来源改为不限来源。'}</BlankState>}
  </section>
}

function PoolEntry({item, saved, courseId, setPool, remove}) {
  const [note, edit] = useState(saved.note || '')

  return <article className="practice-pool-row">
    <div className="practice-paper-meta"><span className="practice-track"><i/>{trackNames[item.track]}</span><span>{labelOf(item)}</span><button type="button" className="practice-icon" aria-label={'移出错题本：' + getTitle(item).slice(0,24)} title="移出错题本" onClick={remove}><Trash2 size={16}/></button></div>
    <h3><Rich text={getTitle(item)}/></h3>
    {item.q_type&&<button className="peak-select" aria-pressed={!!saved.peak} onClick={()=>setPool(item.id,true,note,!saved.peak)}>{saved.peak?<Check size={16}/>:<Zap size={16}/>}{saved.peak?'移出考前30min':'加入考前30min'}</button>}
    {<div className="practice-pool-answer"><Answer item={item}/>{item.explanation && item.explanation !== item.answer && <Rich text={item.explanation}/>}<Figures images={item.images || []} courseId={courseId}/>{item.source_ref && <small>{source(item)}</small>}</div>}
    <div className="practice-note-row"><NoteInput id={'note-'+item.id} value={note} update={edit}/>{note !== (saved.note || '') && <button className="practice-plain" type="button" onClick={() => setPool(item.id, Boolean(saved?.in_pool), note)}>保存备注</button>}</div>
  </article>
}

export function Pool({course, progress, manifest, setPool, onPeak, features}) {
  const [filter, select] = useState('all')
  const [removed, remember] = useState(null)
  const {pool,legacy,selected} = sprintPlan(course,progress)
  const visible = pool.filter(q => filter === 'all' || filter === q.track)
  return <section className="practice-view">
    <div className="review-line"><h2>已收藏 · {pool.length} 道题</h2><button onClick={onPeak}>考前30min · {selected.length} 题 <ArrowRight size={16}/></button></div>
    <Filters features={features} course={course} active={filter} count={visible.length} select={select}/>
    {removed && !progress.sprint_pool?.[removed.id]?.in_pool && <div className="practice-undo" role="status"><span>已移出错题本</span><button type="button" onClick={() => { setPool(removed.id,true,removed.note); remember(null) }}><RotateCcw size={14}/>撤销</button></div>}
    {legacy.length>0 && <section><h4 className="g-label">旧版未提供必背内容的收藏 · {legacy.length} 项（不进考前队列）</h4>
      {legacy.map(item=><PoolEntry key={item.id} item={item} saved={progress.sprint_pool[item.id]} courseId={manifest.course_id} setPool={setPool} remove={()=>{remember({id:item.id,note:progress.sprint_pool[item.id].note});setPool(item.id,false)}}/>)}
    </section>}
    {visible.length ? <div className="practice-pool-list">{visible.map(item => <PoolEntry key={item.id} item={item} saved={progress.sprint_pool[item.id]} courseId={manifest.course_id} setPool={setPool} remove={() => { const note = progress.sprint_pool[item.id].note || ''; remember({id:item.id,note}); setPool(item.id,false,note) }}/>)}</div> :
      <BlankState icon={BookmarkPlus} title={pool.length ? '这条轨道还没有收藏' : '错题本还是空的'}>点自测或练习题旁的书签，下次就能在这里找到。</BlankState>}
  </section>
}

export function Practice({initialFilter='all',course,...props}){
 const [source,choose]=useState(()=>course.quiz_items.some(q=>initialFilter==='focus'?q.teacher_focus:initialFilter==='high'&&examCount(q)>=2)?initialFilter:'all')
 const qs=course.quiz_items
 const all=qs.filter(q=>source==='all'||(source==='focus'?q.teacher_focus:examCount(q)>=2))
 return <>{qs.some(q=>q.teacher_focus||examCount(q)>=2)&&<label className="g-source">重点来源<select value={source} onChange={e=>choose(e.target.value)}><option value="all">不限来源</option><option value="high">历史高频</option><option value="focus">教师重点</option></select></label>}
 <PracticeView {...props} initialFilter={['compute','memory'].includes(initialFilter)?initialFilter:'all'} course={course} eligible={all}/></>
}
export function Peak(props){
 const {course,progress,features,onExit,onPool,onStudy}=props
 const {selected,memory}=sprintPlan(course,progress)
 const [mode,change]=useState(!memory.length&&(selected.length||!features.canFlash)?'questions':'memory')
 const [pos,turn]=useState(0),[kind,filter]=useState('')
 const list=selected.filter(x=>!kind||x.q_type===kind)
 const index=Math.min(pos,list.length-1),item=list[index]
 return <section className="practice-view practice-peak">
 <div className="review-line"><h2>考前30min</h2><button onClick={onExit}>退出</button></div>
 {!features.favorites?<p className="review-empty">本课程没有可加入考前30min的内容。</p>:<>
 <label className="g-source">复习内容<select value={mode} onChange={e=>change(e.target.value)}><option value="memory">必背要点 · {memory.length}</option><option value="questions">题目 · {selected.length}</option></select></label>
 <div hidden={mode!=='memory'}>{features.canFlash?<><Flashcards {...props} peak/>{!memory.length&&<button onClick={onStudy}>去选必背要点</button>}</>:<p>当前课程没有必背要点，可从错题本选择题目。</p>}</div>
 {mode==='questions'&&<>{selected.length>0&&<label className="g-source">题型<select value={kind} onChange={e=>{filter(e.target.value);turn(0)}}><option value="">全部题型</option>{[...new Set([...selected.map(x=>x.q_type),kind])].filter(Boolean).map(k=><option key={k} value={k}>{typeNames[k]}</option>)}</select></label>}
 {item?<Question key={item.id} {...props} course={{...course,quick:true}} item={item} node={course.outline_nodes.find(n=>n.id===item.node_id)} position={index} count={list.length} move={turn}/>:<p className="review-empty">{selected.length?'当前题型暂无题目，请切换题型。':'到错题本中点「加入考前30min」，只复习自己选中的题目。'}</p>}
 <button onClick={onPool}>去错题本选题</button></>}
 </>}
 </section>
}
