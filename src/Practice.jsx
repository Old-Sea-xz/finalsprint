import {Sketch,Timeline} from './Diagrams'
import {drawingTask,isPaper} from './diagramRules.js'
import {Flashcards,PeakMark,WrongBookButton} from './Review'
import {source,questionImage} from './sourceLabel'
import {useNoteDraft} from './Notes'
import React, {useEffect, useMemo, useRef, useState} from 'react'
import {BookOpen, X, ArrowDown, ArrowLeft, ArrowRight, NotebookTabs, Check, ChevronDown, ChevronLeft, ChevronRight, CircleCheck, CircleX, Eye, Layers3, ListChecks, ListRestart, NotebookPen, Pin, RotateCcw, Trash2, Zap} from 'lucide-react'
import {Dialog, Figures, Rich, Template} from './Reader.jsx'
import './practice.css'
import './wrongbook.css'

const typeNames = {pseudocode:'伪代码题',true_false:'判断题',analysis:'综合分析题',self_test:'考纲自测',mcq_single: '单选题', mcq_multi: '多选题', cloze: '填空题', short_answer: '简答题', calculation: '计算与推导'}
const trackNames = {memory: '记忆轨', compute: '计算轨'}
const filterNames = {all: '全部', compute: '计算轨', memory: '记忆轨', high: '历史高频', focus: '教师重点'}
const getTitle = item => item.stem || item.term || item.title
import {asksForCode,questionKind} from './methods.js'
import {examCount,inPeak,sprintPlan} from './sprint.js'
const splitNote = text => Array.from(text).slice(0, 300).join('')
const letter = i => String.fromCharCode(65 + i)
const optionText = option => option.replace(/^\s*[A-Z][.．、]\s*/, '')
// 较早的内部课程包把“仅供参考”保存在旧库字段中。
const hasAnswer = item => item.answer != null && item.answer_status !== 'unavailable'
  && !(item.q_type?.startsWith('mcq_') && item.legacy?.verification_status === 'reference_only')
const quizLabel = item => typeNames[questionKind(item)]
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
  const answer=Array.isArray(item.answer) ? item.answer.join('\n') : String(item.answer)
  return questionKind(item)==='pseudocode'?<div className="code-answer"><Rich text={answer}/></div>:<Rich text={answer}/>
}

function NoteInput({value, update, id}) {
  return <label className="practice-note" htmlFor={id}><NotebookPen size={16} aria-hidden="true"/><input id={id} value={value} onChange={e => update(splitNote(e.target.value))} placeholder="本题备注（选填）" aria-label="本题备注，最多300个字" /><small>{Array.from(value).length}/300</small></label>
}

export function PoolControl({item, saved, setPool, highlight, features}) {
  const [note, edit] = useNoteDraft(saved)
  const inPool = Boolean(saved?.in_pool)
  return <div className={'practice-collect' + (highlight ? ' emphasis' : '')}>
    <NoteInput value={note} update={edit} id={'note-'+item.id}/>
    {features?.favorites && <WrongBookButton active={inPool} highlight={highlight}
      onSave={()=>setPool(item.id,true,note!==(saved?.note||'')?note:undefined,'question')}/>}
    {note !== (saved?.note || '') && <button type="button" className="practice-plain" onClick={() => setPool(item.id, undefined, note)}>保存备注</button>}
  </div>
}

function QuestionImages({images=[],courseId,solved=true}){
  const [opened,show]=useState(false)
  const papers=[],inline=[]
  for(const image of images){
    if(isPaper(image))papers.push(image)
    else inline.push(image)
  }
  return <>
    <Figures images={solved?inline:inline.map(questionImage)} courseId={courseId}/>
    {papers.length>0&&<button type="button" className="reference-open paper-reference" aria-haspopup="dialog" onClick={()=>show(true)}><BookOpen size={15}/>原题参考 · {papers.length} 张</button>}
    {opened&&<Dialog label="原题参考" className="reference-drawer" onClose={()=>show(false)}>
      <div className="dialog-header"><h2>原题参考</h2><button className="icon-btn" aria-label="关闭原题参考" onClick={()=>show(false)}><X size={18}/></button></div>
      <Figures images={solved?papers:papers.map(questionImage)} courseId={courseId}/>
    </Dialog>}
  </>
}

function choiceRules(item) {
  const choice = item.q_type?.startsWith('mcq_') && item.options?.length > 0
  const multi = item.q_type === 'mcq_multi'
  const expected = choice && hasAnswer(item) ? [item.answer].flat().map(String).sort() : []
  const ready = expected.length > 0 && expected.every(key => /^[A-Z]$/.test(key) && key.charCodeAt(0)-65 < item.options.length)
  const result = picks => ready ? picks.join(',') === expected.join(',') : null
  return {choice,multi,expected,ready,result}
}

function ChoiceOptions({item,rules,selected,choose,shown,busy,commit}) {
  const {multi,ready,expected} = rules
  function pick(key) {
    if (shown || busy) return
    const next = !multi ? [key] : selected.includes(key) ? selected.filter(k => k !== key) : [...selected,key].sort()
    choose(next)
    if (!multi || (ready && next.length === expected.length)) commit(next)
  }
  return <div className="practice-options wrongbook-options" role="group" aria-label={multi?'多选答案':'单选答案'}>
    {item.options.map((option,i) => {
      const key = letter(i)
      const picked = selected.includes(key)
      const right = shown && ready && expected.includes(key)
      const wrong = shown && ready && picked && !right
      return <button type="button" key={key} disabled={shown || busy} aria-pressed={picked} onClick={()=>pick(key)}
        className={right?'is-right':wrong?'is-wrong':picked?'picked':''}>
        <span className="practice-letter">{key}</span><Rich text={optionText(option)}/>
        {right ? <CircleCheck size={18} aria-label="正确选项"/> : wrong ? <CircleX size={18} aria-label="选择错误"/> : picked && <Check size={18}/>}
      </button>
    })}
  </div>
}

function useAnswerScroll(shown) {
  const answer = useRef(null)
  useEffect(() => {
    if (!shown) return
    const token = requestAnimationFrame(() => {
      if (!answer.current) return
      const rect = answer.current.getBoundingClientRect()
      const footer = document.querySelector('.bottom-nav')?.offsetHeight || 0
      const overflow = rect.top + Math.min(rect.height,214) + footer + 24 - window.innerHeight
      if (overflow > 0) window.scrollBy({top:Math.min(overflow,Math.max(0,rect.top-144)),
        behavior:window.matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'})
    })
    return () => cancelAnimationFrame(token)
  },[shown])
  return answer
}

export function Question({item, features, manifest, course, progress, pin, setPool, setPeak, submitAttempt, node, position, count, move, guided}) {
  const [selected, choose] = useState([])
  const [draft, editDraft] = useState('')
  const [ink,setInk]=useState(false)
  const [handwriting,writeByHand]=useState(()=>Boolean(guided&&drawingTask(item)))
  const [lines,setLines]=useState([])
  const [submitted, finish] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const lock = useRef(false)
  const rules = choiceRules(item)
  const {choice,multi} = rules
  const feedback = useAnswerScroll(Boolean(submitted))
  const template = !guided && !course.quick && item.linked_template_id && course.derivation_chains.find(t => t.id === item.linked_template_id)
  const prompt=guided==='code'?'写下伪代码或执行过程':guided?'写下计算过程':'写下思路或关键词'
  const courseId = manifest.course_id
  async function submit(picks=selected) {
    if (lock.current || submitted || (choice && !picks.length)) return
    lock.current = true
    setBusy(true)
    setError('')
    const given = choice ? (multi ? picks : picks[0]) : draft || (ink||lines.length?'已在本机作图':'')
    const correct = choice ? rules.result(picks) : null
    try {
      await submitAttempt({item_id: item.id, selected: given, is_correct: correct})
      finish({correct})
    } catch (err) { setError(err?.message || '这次提交未保存，请重试。') }
    finally { lock.current = false; setBusy(false) }
  }
  return <article className="practice-paper">
    <div className="practice-paper-meta"><span className="practice-track"><i/>{trackNames[item.track]}</span><span>{quizLabel(item)}</span>{examCount(item)>=2 && <span className="practice-hot">历史高频</span>}{item.teacher_focus && <span className="practice-hot">教师重点</span>}<span className="practice-index">第 {position + 1} / {count} 题</span></div>
    {submitted && node && <p className="practice-context">{node.title}</p>}
    {submitted && (item.teacher_focus || item.exam_refs?.length>0) && <section className="practice-context"><h4 className="g-label">重点依据</h4>
      {item.teacher_focus && <p>{item.teacher_focus.quote} · {item.teacher_focus.source}</p>}
      {item.exam_refs?.map((r,i)=><p key={i}>{r.exam_id} · {r.source}</p>)}</section>}
    <div className="practice-stem"><Rich text={item.stem}/></div>
    {item.q_type === 'cloze' && !submitted && <div className="practice-cloze"><Eye size={14}/>填空答案已遮住</div>}
    {!!item.images?.length && <QuestionImages images={item.images} courseId={courseId} solved={Boolean(submitted)}/>}
    {choice && <ChoiceOptions {...{item,rules,selected,choose,busy}} shown={Boolean(submitted)} commit={submit}/>}
    {guided&&<div className="method-input" role="group" aria-label="草稿输入方式">
      <button type="button" aria-pressed={!handwriting} onClick={()=>writeByHand(false)}>{choice?'直接选答':'文字草稿'}</button>
      <button type="button" disabled={Boolean(submitted)&&!lines.length} aria-pressed={handwriting} onClick={()=>writeByHand(true)}>手写草稿</button>
    </div>}
    {!choice&&!handwriting&&<section className="practice-draft">
      {!guided&&<h4 className="g-label"><NotebookPen size={16}/> 写草稿（选填）</h4>}
      <textarea spellCheck={guided==='code'?false:undefined} aria-label="答题草稿" placeholder={prompt} value={draft} readOnly={Boolean(submitted)} onChange={e => editDraft(e.target.value)}/>
    </section>}
    {guided ? handwriting&&<Sketch item={item} allowScratch lines={lines} onChange={setLines} locked={Boolean(submitted)}/>
      : <Sketch item={item} courseId={courseId} onInk={setInk}/>}
    {!submitted && (!choice || multi || error) && <button className="practice-primary" type="button" onClick={()=>submit()} disabled={busy || (choice && !selected.length)}>
      {busy ? '正在保存…' : choice ? '核对答案' : guided ? '查看答案与解析' : '提交并查看参考'}<ArrowRight size={16}/></button>}
    {error && <p role="alert">{error}</p>}
    <PoolControl {...{item,setPool,features}} key={item.id} saved={progress.sprint_pool?.[item.id]} highlight={submitted?.correct===false}/>
    {submitted && <section ref={feedback} className="practice-feedback" aria-live="polite">
      <h3>{submitted.correct === null ? <NotebookPen size={19}/> : submitted.correct ? <CircleCheck size={19}/> : <CircleX size={19}/>}
        {submitted.correct === null ? '作答参考' : submitted.correct ? '回答正确' : '这题答错了'}</h3>
      <Answer item={item} courseId={courseId}/>
      {item.explanation && item.explanation !== item.answer && <div className="practice-explanation"><h4>解析</h4><Rich text={item.explanation}/></div>}
      <Timeline item={item}/><Figures images={item.solution_images} courseId={courseId}/>
      {(guided || choice)&&<button className="practice-plain" onClick={()=>{finish(null);choose([]);editDraft('');setLines([])}}><RotateCcw size={15}/>再练一次</button>}
      {template && <section className="practice-linked"><div className="review-line"><h4 className="g-label"><Layers3 size={17}/>解题流程</h4><PeakMark kind={asksForCode(item)&&template.pseudocode?'code':'calc'} item={template} {...{features,progress,setPeak}}/></div><Template item={template} course={course} progress={progress} pin={pin} compact hideExample/></section>}
    </section>}
    {submitted && item.source_ref && <div className="practice-source">来源　{source(item)}</div>}
    {count>1&&<footer className="practice-pager"><button type="button" className="practice-plain" disabled={position === 0} onClick={() => move(position - 1)}><ChevronLeft size={15}/>上一题</button><span>{position + 1} / {count}</span>{position < count - 1
      ? <button type="button" className="practice-plain" onClick={() => move(position + 1)}>下一题<ChevronRight size={15}/></button>
      : <button type="button" className="practice-plain" onClick={() => move(0)}><ListRestart size={15}/>回到首题</button>}</footer>}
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

const gradeLevels = ['低','中','高']
function gradeOf(progress,item) {
  const row = progress.question_grades?.[item.id]
  return row && !row.cleared ? row.level : '未评'
}

function QuestionGrade({item,progress,rate}) {
  const grade = gradeOf(progress,item)
  const [saving,setSaving] = useState(false)
  async function mark(level) {
    if (saving) return
    setSaving(true)
    try { await rate(item.id, grade === level ? null : level, 'question') }
    catch { /* update 会显示保存错误 */ }
    finally { setSaving(false) }
  }
  return <div className="wrongbook-grade" role="group" aria-label="本题熟练度"><span>熟练度</span>
    {gradeLevels.map(level => <button type="button" key={level} aria-pressed={grade === level}
      title={grade === level ? '再次点击取消评分' : '标为' + level} disabled={saving}
      onClick={() => mark(level)}>{level}</button>)}
  </div>
}

function PoolReview({item,courseId,submitAttempt}) {
  const [selected,choose] = useState([])
  const [shown,reveal] = useState(false)
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState('')
  const lock = useRef(false)
  const rules = choiceRules(item)
  const {choice,multi,result} = rules
  const correct = shown && selected.length ? result(selected) : null
  const answerId = 'review-answer-' + item.id
  const answer = useAnswerScroll(shown)

  async function judge(next) {
    if (shown || lock.current || !next.length) return
    lock.current = true
    choose(next)
    reveal(true)
    setBusy(true)
    setError('')
    try {
      await submitAttempt({item_id:item.id,selected:multi ? next : next[0],is_correct:result(next)})
    } catch { setError('本次作答未保存，请收起后重试。') }
    finally { lock.current = false; setBusy(false) }
  }
  function toggle() {
    if (busy) return
    if (!shown && selected.length) return judge(selected)
    choose([])
    setError('')
    reveal(!shown)
  }
  return <>
    <h3><Rich text={getTitle(item)}/></h3>
    {!!item.images?.length && <QuestionImages images={item.images} courseId={courseId} solved={shown}/>}
    {choice && <ChoiceOptions {...{item,rules,selected,choose,shown,busy}} commit={judge}/>}
    <div className="wrongbook-answer-bar">
      <button type="button" className="wrongbook-toggle" aria-controls={answerId} aria-expanded={shown} disabled={busy} onClick={toggle}>
        {shown ? '收起答案' : selected.length ? '核对答案' : '查看答案与解析'}<ChevronDown size={16}/>
      </button>
      <span role="status" className={correct===null?'':correct?'is-right':'is-wrong'}>
        {correct===null?'':correct?'回答正确':'回答错误'}
      </span>
    </div>
    {error && <p role="alert">{error}</p>}
    <div id={answerId} ref={answer} hidden={!shown}>
      {shown && <div className="practice-pool-answer">
        <Answer item={item} courseId={courseId}/>
        {item.explanation && item.explanation !== item.answer && <div className="practice-explanation"><h4>解析</h4><Rich text={item.explanation}/></div>}
        <Timeline item={item}/><Figures images={item.solution_images} courseId={courseId}/>
        {item.source_ref && <small>{source(item)}</small>}
      </div>}
    </div>
  </>
}

function PoolEntry({item,saved,courseId,setPool,remove,progress,setPeak,rate,submitAttempt,view,drafts}) {
  const [draft,setDraft] = useState(() => drafts.current.get(item.id))
  const note = draft ?? saved.note ?? ''
  function edit(text) {
    const value = text === (saved.note || '') ? undefined : text
    if (value === undefined) drafts.current.delete(item.id)
    else drafts.current.set(item.id,value)
    setDraft(value)
  }
  useEffect(()=>{
    if (draft !== undefined && draft === (saved.note || '')) {
      drafts.current.delete(item.id)
      setDraft(undefined)
    }
  },[draft,saved.note,drafts,item.id])
  const inExam=inPeak(progress,'q',item.id)
  return <article className="practice-pool-row">
    <div className="practice-paper-meta"><span className="practice-track"><i/>{trackNames[item.track]}</span><span>{labelOf(item)}</span><button type="button" className="practice-icon" aria-label={'移出错题本：' + getTitle(item).slice(0,24)} title="移出错题本" onClick={remove}><Trash2 size={16}/></button></div>
    <PoolReview key={view} {...{item,courseId,submitAttempt}}/>
    {item.q_type && <div className="wrongbook-tools">
      <QuestionGrade {...{item,progress,rate}}/>
      <button type="button" className="peak-select" aria-pressed={inExam} onClick={()=>setPeak('q',item.id,!inExam,note!==(saved?.note||'')?note:undefined)}>{inExam?<Check size={16}/>:<Zap size={16}/>}{inExam?'移出考前30min':'加入考前30min'}</button>
    </div>}
    <div className="practice-note-row"><NoteInput id={'note-'+item.id} value={note} update={edit}/>{note !== (saved.note || '') && <button className="practice-plain" type="button" onClick={() => setPool(item.id, undefined, note)}>保存备注</button>}</div>
  </article>
}

export function Pool({course, progress, manifest, setPool, setPeak, onPeak, features,rate,submitAttempt}) {
  const [filter, select] = useState('all')
  const [grade,filterGrade] = useState('全部')
  const [removed, remember] = useState(null)
  const drafts = useRef(new Map())
  const {pool,legacy,selected} = sprintPlan(course,progress)
  const track = pool.filter(q => filter === 'all' || filter === q.track)
  const byGrade = level => level === '全部' ? track : track.filter(q => gradeOf(progress,q) === level)
  const visible = byGrade(grade)
  const row = item => <PoolEntry key={item.id} {...{item,progress,setPeak,setPool,rate,submitAttempt,drafts}}
    view={filter+grade} saved={progress.sprint_pool[item.id]} courseId={manifest.course_id}
    remove={()=>{remember({id:item.id});setPool(item.id,false)}}/>
  return <section className="practice-view wrongbook">
    <div className="review-line wrongbook-summary"><h2>共 {pool.length} 道题</h2><button onClick={onPeak}>考前30min · {selected.length} 题 <ArrowRight size={16}/></button></div>
    <div className="wrongbook-filters">
      <Filters features={features} course={course} active={filter} count={visible.length} select={select}/>
      <label>熟练度<select aria-label="按熟练度筛选" value={grade} onChange={e=>filterGrade(e.target.value)}>
        {['全部','未评',...gradeLevels].map(l=><option key={l} value={l}>{l} · {byGrade(l).length}</option>)}
      </select></label>
    </div>
    {removed && !progress.sprint_pool?.[removed.id]?.in_pool && <div className="practice-undo" role="status"><span>已移出错题本</span><button type="button" onClick={() => { setPool(removed.id,true); remember(null) }}><RotateCcw size={14}/>撤销</button></div>}
    {legacy.length>0 && grade==='全部' && filter==='all' && <section><h4 className="g-label">旧版未提供必背内容的收藏 · {legacy.length} 项（不进考前队列）</h4>
      {legacy.map(row)}
    </section>}
    {visible.length ? <div className="practice-pool-list">{visible.map(row)}</div> :
      <BlankState icon={NotebookTabs} title={pool.length ? '没有符合条件的错题' : '错题本还是空的'}>{pool.length ?
        <button type="button" className="practice-plain" onClick={()=>{select('all');filterGrade('全部')}}>清除筛选</button> :
        '点题目下方的「加入错题本」，再从这里选题加入考前30min。'}</BlankState>}
  </section>
}

export function Practice({initialFilter='all',course,...props}){
 const [source,choose]=useState(()=>course.quiz_items.some(q=>initialFilter==='focus'?q.teacher_focus:initialFilter==='high'&&examCount(q)>=2)?initialFilter:'all')
 const qs=course.quiz_items
 const all=qs.filter(q=>source==='all'||(source==='focus'?q.teacher_focus:examCount(q)>=2))
 return <>{qs.some(q=>q.teacher_focus||examCount(q)>=2)&&<label className="g-source">重点来源<select value={source} onChange={e=>choose(e.target.value)}><option value="all">不限来源</option>{qs.some(q=>examCount(q)>=2)&&<option value="high">历史高频</option>}{qs.some(q=>q.teacher_focus)&&<option value="focus">教师重点</option>}</select></label>}
 <PracticeView {...props} initialFilter={['compute','memory'].includes(initialFilter)?initialFilter:'all'} course={course} eligible={all}/></>
}
export function Peak(props){
 const {course,progress,features,onExit,onPool,onStudy}=props
 const {selected,memory,flows}=sprintPlan(course,progress)
 const [mode,change]=useState(memory.length?'memory':flows.length?'flows':selected.length||!features.canFlash?'questions':'memory')
 const [flowIndex,toFlow]=useState(0)
 const flow=flows[Math.min(flowIndex,flows.length-1)]
 const [pos,turn]=useState(0),[kind,filter]=useState('')
 const list=selected.filter(x=>!kind||questionKind(x)===kind)
 const index=Math.min(pos,list.length-1),item=list[index]
 return <section className="practice-view practice-peak">
 <div className="review-line"><h2>考前30min</h2><button onClick={onExit}>退出</button></div>
 {!features.favorites?<p className="review-empty">本课程没有可加入考前30min的内容。</p>:<>
 <label className="g-source">复习内容<select value={mode} onChange={e=>change(e.target.value)}>{features.canFlash&&<option value="memory">必背要点 · {memory.length}</option>}{(features.compute||flows.length>0||mode==='flows')&&<option value="flows">解题流程 · {flows.length}</option>}<option value="questions">题目 · {selected.length}</option></select></label>
 {mode==='flows'&&(flow?<section className="peak-flow">
   <div className="review-line"><label>解题流程<select aria-label="选择解题流程" value={flows.indexOf(flow)} onChange={e=>toFlow(Number(e.target.value))}>
     {flows.map(({kind,item},i)=><option key={kind+':'+item.id} value={i}>{i+1} · {kind==='code'?'伪代码':'计算'} · {item.title}</option>)}
   </select></label><PeakMark {...props} {...flow}/></div>
   <Template item={flow.item} course={course} progress={progress} pin={props.pin} compact hideExample hideCode={flow.kind==='calc'}/>
   {flows.length>1&&<div className="practice-pager"><button onClick={()=>toFlow(flows.indexOf(flow)-1)} disabled={flow===flows[0]}>上一个</button>
     <span>{flows.indexOf(flow)+1} / {flows.length}</span><button disabled={flow===flows.at(-1)} onClick={()=>toFlow(flows.indexOf(flow)+1)}>下一个</button></div>}
 </section>:<div className="review-empty">还没有收藏解题流程。{props.onMethods&&<button onClick={props.onMethods}>去选解题流程</button>}</div>)}
 <div hidden={mode!=='memory'}>{features.canFlash?<><Flashcards {...props} peak/>{!memory.length&&<button onClick={onStudy}>去选必背要点</button>}</>:<p>当前课程没有必背要点，可从错题本选择题目。</p>}</div>
 {mode==='questions'&&<>{selected.length>0&&<label className="g-source">题型<select value={kind} onChange={e=>{filter(e.target.value);turn(0)}}><option value="">全部题型</option>{[...new Set([...selected.map(questionKind),kind])].filter(Boolean).map(k=><option key={k} value={k}>{typeNames[k]}</option>)}</select></label>}
 {item?<Question key={item.id} {...props} course={{...course,quick:true}} item={item} node={course.outline_nodes.find(n=>n.id===item.node_id)} position={index} count={list.length} move={turn}/>:<p className="review-empty">{selected.length?'当前题型暂无题目，请切换题型。':'先把题目加入错题本，再从错题本加入考前30min。'}</p>}
 {item && <QuestionGrade item={item} progress={props.progress} rate={props.rate}/>}
 <div className="peak-question-actions"><button type="button" onClick={onPool}>去错题本选题</button>
 {item&&<button type="button" className="peak-drop" onClick={()=>props.setPeak('q',item.id,false)}>移出考前30min</button>}</div></>}
 </>}
 </section>
}
