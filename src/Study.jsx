import React, {useEffect, useMemo, useRef, useState} from 'react'
import {ArrowLeft, ArrowRight, BookOpen, ChevronRight, GitCompareArrows, Layers3, ListTree, MessageSquareQuote, X} from 'lucide-react'
import {Dialog, Figures, Rich, Template} from './Reader'
import './study.css'
import Perception from './Perception'

const weights = {high: '重点', mid: '常规', low: '拓展'}

import {PoolControl} from './Practice'
import {collectOutline,orderedCards,selfTest} from './sprint.js'

function Outline({tree, selected, choose, cards, active}) {
  function branch(parent) {
    return <ul>{(tree.children.get(parent) || []).map(node => {
      const entries = cards.get(node.id) || []
      const kids = tree.children.has(node.id) || entries.length > 0
      const open = true
      return <li key={node.id}>
        <div className={`study-leaf ${selected === node.id ? 'selected' : ''}`}>

          <button type="button" className="study-jump" aria-current={selected === node.id ? 'location' : undefined}
            onClick={() => choose(node.id, null, kids)}><span>{node.title}</span>
            <small className={`study-weight weight-${node.priority}`}>{weights[node.priority]}</small>
          </button>
        </div>
        {open && entries.length > 0 && <ul className="study-items">{entries.map((item,i) =>
          <li key={item.id}>{item.lesson && entries[i-1]?.lesson?.stage !== item.lesson.stage && <small className="lesson-stage">{item.lesson.stage}</small>}<button aria-current={active === item.id ? 'page' : undefined}
            onClick={() => choose(node.id,item.id)}>{item.term || item.title}</button></li>)}</ul>}
        {open && tree.children.has(node.id) && branch(node.id)}
      </li>
    })}</ul>
  }
  return <nav className="study-tree" aria-label="考纲知识树">{branch(null)}</nav>
}

function CardHeading({label, icon: Icon}) {
  return <div className="study-card-tools"><span><Icon size={15} strokeWidth={1.7}/>{label}</span></div>
}

export function Goal({goal,index,card,progress,setPool,features}) {
  const question=selfTest(card,goal)
  const saved=progress.sprint_pool?.[question.id]
  const [attempt,setAttempt]=useState(false)
  const [shown,show]=useState(false)
  return <section className="goal">
    <h4 className="g-label">自测 {index+1}　{goal.action}</h4>
    <Rich text={goal.check}/>
    <textarea rows="2" placeholder="写下思路，或先默答" aria-label={'自测草稿 '+(index+1)} onChange={e=>setAttempt(!!e.target.value.trim())}/>
    <button aria-expanded={shown} onClick={()=>show(!shown)}>{shown?'收起参考':attempt?'查看参考':'已默答，查看参考'}</button>
    <PoolControl item={question} saved={saved} features={features} setPool={setPool}/>
    {shown && <div className="check-answer"><Rich text={goal.answer}/><small>核对标准　{goal.criterion}</small></div>}
  </section>
}

function Lesson({item,courseId,progress,setPool,features}) {
  const l=item.lesson
  return <div className="lesson">
    <div className="lesson-body">
      <h4>{l.question}</h4>
      {item.recall?.length ? <Recall {...{item,progress,setPool,features}}/> : item.term && <Rich text={item.definition}/>}
      {l.principle.split('\n').every(line=>line.includes('｜')) ? l.principle.split('\n').map((line,i)=>{
        const [name,detail]=line.split(/｜(.*)/s)
        return <div key={i}><b>{name}</b><Rich text={detail}/></div>
      }) : <div><b>原理</b><Rich text={l.principle}/></div>}
      {item.id==='card_v2_3' && courseId==='dlut-vehicle-nav' && <Perception item={item} compact/>}
      <div><b>例子</b><Rich text={l.example}/></div>
      <div><b>易混点</b><Rich text={l.boundary}/></div>
    </div>
    {l.goals.map((g,i)=><Goal goal={g} index={i} key={g.action} card={item} {...{progress,setPool,features}}/>)}
  </div>
}

function Concept({item, courseId, progress, setPool,features}) {
  const points = item.key_points || []
  const brief = points.filter(point => point.length <= 180)
  const more = points.filter(point => point.length > 180)
  return <article className="study-card">
    <CardHeading label={item.lesson?.kind || "概念卡"} icon={BookOpen}/>
    <h3>{item.term}</h3>
    {item.lesson ? <><Lesson {...{item,courseId,progress,setPool,features}}/><Figures images={item.images} courseId={courseId}/></> : courseId === 'dlut-vehicle-nav' && item.id === 'card_v2_3' ? <Perception item={item}/> : <>
    {item.recall?.length?<Recall {...{item,progress,setPool,features}}/>:<Rich text={item.definition}/>}
    <Figures images={item.images} courseId={courseId}/>
    {brief.length > 0 && <ul className="study-points">{brief.map(point => <li key={point}><Rich text={point}/></li>)}</ul>}
    {more.length > 0 && <section className="study-details"><h4 className="g-label">完整讲解</h4>{more.map(point => <Rich key={point} text={point}/>)}</section>}
    </>}
    {item.source_ref && (!item.lesson || courseId !== "dlut-vehicle-nav") && <small className="study-source">{item.source_ref}</small>}
  </article>
}

function Contrast({item, courseId, progress, setPool,features}) {
  return <article className="study-card">
    <CardHeading label="辨析卡" icon={GitCompareArrows} {...{item, progress, setPool}}/>
    <h3>{item.title}</h3>
    {item.lesson && <Lesson {...{item,courseId,progress,setPool,features}}/>}
    {item.dimensions.map((dim,i) => <section className="study-contrast" key={i}>
      <h4>{dim.heading}</h4>
      <dl>{dim.items.map((entry,j) => <div key={j}><dt>{entry.name}</dt><dd><Rich text={entry.diff_point}/></dd></div>)}</dl>
    </section>)}
    {item.summary && <div className="study-summary"><Rich text={item.summary}/></div>}
    <Figures images={item.images} courseId={courseId}/>
    {item.source_ref && (!item.lesson || courseId !== "dlut-vehicle-nav") && <small className="study-source">{item.source_ref}</small>}
  </article>
}

export function Modules({manifest,node,position}) {
  const blocks = (manifest.player?.sections||[]).filter(s=>s.position===position&&(!s.node_id||s.node_id===node.id))
  return blocks.map(section=><section key={section.id} className="course-module">
    <h4 className="g-label">{section.title}</h4>
    {section.blocks.map((b,i)=>{
      if(b.kind==='text') return <Rich key={i} text={b.text}/>
      if(b.kind==='qa') return <section key={i}><b>{b.question}</b><Rich text={b.answer}/></section>
      if(b.kind==='table') return <div key={i} className="module-table"><table>
        <thead><tr>{b.headers.map((h,k)=><th key={k}>{h}</th>)}</tr></thead>
        <tbody>{b.rows.map((r,k)=><tr key={k}>{r.map((cell,j)=><td key={j}><Rich text={cell}/></td>)}</tr>)}</tbody>
      </table></div>
      const List=b.kind==='steps'?'ol':'ul'
      return <List key={i}>{b.items.map((x,k)=><li key={k}><Rich text={x}/></li>)}</List>
    })}
  </section>)
}

export {Flashcards} from './Review'
import {Recall} from './Review'
export default function Study({course, manifest, initialCard, nodeId, setNodeId, startTopic, progress, setPool, pin,features}) {
  const tree = useMemo(() => collectOutline(course.outline_nodes), [course])
  const node = tree.byId.get(nodeId) || tree.flat[0]
  const [cardId, setCardId] = useState(initialCard || '')
  const cards = useMemo(() => {
    const groups = new Map()
    for (const item of orderedCards(course)) {
      if (!groups.has(item.node_id)) groups.set(item.node_id,[])
      groups.get(item.node_id).push(item)
    }
    return groups
  },[course])
  const entries = cards.get(node.id) || []
  const page = Math.max(0,entries.findIndex(c => c.id === cardId))
  const active = entries[page]
  const [drawer, setDrawer] = useState(false)
  const titleRef = useRef(null)
  const oldNode = useRef(null)
  const courseId = manifest.course_id
  const questions = course.quiz_items.filter(q => q.node_id === node.id)
  const index = tree.flat.findIndex(entry => entry.id === node.id)
  const parent = tree.byId.get(node.parent_id)
  useEffect(() => {
    if (oldNode.current && oldNode.current !== (active || node)) {
      titleRef.current?.scrollIntoView({block:'start', behavior:'instant'})
    }
    oldNode.current = active || node
  }, [tree, node, active])
  function choose(id, card, browsing=false) {
    setCardId(card || "")
    setNodeId(id,card || "")
    if (!browsing) setDrawer(false)
  }
  const menu = <Outline cards={cards} active={active?.id} tree={tree} selected={node.id} choose={choose}/>
  const prev = entries[page-1] || tree.flat[index-1]
  const next = entries[page+1] || tree.flat[index+1]
  const turn = item => choose(item.node_id || item.id,item.node_id ? item.id : null)
  const quoteList = node.teacher_quotes || []
  const quote = entry => <blockquote key={entry.quote}>
    <Rich text={entry.quote}/><cite>{entry.source}{entry.page ? ` · 第 ${entry.page} 页` : ''}</cite>
  </blockquote>
  return <div className="study-layout">
    <aside className="study-side">
      <div className="study-contents-head">
        <h3>专题目录</h3>

      </div>
      {menu}
    </aside>
    <section className="study-article" aria-label="当前考点">
      <header className="study-head" ref={titleRef}>
        <div className="study-context"><span>{parent && <><ListTree size={15}/>{parent.title} <ChevronRight size={13}/></>}</span>
          <button type="button" className="study-menu-open" onClick={() => setDrawer(true)} aria-haspopup="dialog"><ListTree size={17}/>专题目录</button>
        </div>
        <div className="study-title"><h2>{node.title}</h2><span className={`study-priority weight-${node.priority}`}>{weights[node.priority]}考点</span></div>
        {node.focus && <p className="lesson-focus">{node.focus}</p>}
        {questions.length > 0 && <button className="topic-start" onClick={() => startTopic(questions[0])}>本专题练习 · {questions.length} 题 <ArrowRight size={15}/></button>}
      </header>
      <div key={active?.id || node.id} className="study-content">
        <Modules manifest={manifest} node={node} position="before"/>
        {active&&!active.term&&!active.lesson&&<Recall item={active} {...{progress,setPool,features}}/>}
        {active?.term && <Concept item={active} {...{courseId, progress, setPool,features}}/>}
        {quoteList.length > 0 && <aside className="study-quotes">
          <div className="study-quote-label"><MessageSquareQuote size={16}/>{courseId === 'finalsprint-demo' ? '讲义提示' : '教师原话'}</div>
          {quote(quoteList[0])}
          {quoteList.length > 1 && <section><h4 className="g-label">其余 {quoteList.length-1} 条原话</h4>{quoteList.slice(1).map(quote)}</section>}
        </aside>}
        {active?.dimensions && <Contrast item={active} {...{courseId, progress, setPool,features}}/>}
        {active?.steps && <section className="study-card study-template">
          <CardHeading label="推演模板" icon={Layers3} item={active} {...{progress,setPool}}/>
          {active.lesson && <Lesson item={active} {...{courseId,progress,setPool,features}}/>}
          <Template hideExample item={active} {...{course,progress,pin}}/><Figures images={active.images} courseId={courseId}/>
        </section>}
        {!active && !!tree.children.get(node.id)?.length &&
          <div className="study-child-list"><h3>本章考点</h3>{tree.children.get(node.id).map(child =>
            <button type="button" key={child.id} onClick={() => choose(child.id)}>{child.title}<ArrowRight size={15}/></button>)}</div>}
        {!active && !tree.children.get(node.id)?.length &&
          <p className="study-note">本考点暂无讲义卡片。</p>}
        <Modules manifest={manifest} node={node} position="after"/>
        <nav className="study-turn" aria-label="切换考点">
          {prev && <button type="button" onClick={() => turn(prev)}><ArrowLeft size={17}/><span>{prev.node_id?'上一知识点':'上一专题'}<strong>{prev.term || prev.title}</strong></span></button>}
          {next && <button type="button" className="next" onClick={() => turn(next)}><span>{next.node_id?'下一知识点':'下一专题'}<strong>{next.term || next.title}</strong></span><ArrowRight size={17}/></button>}
        </nav>
      </div>
    </section>

    {drawer && <Dialog className="study-drawer" label="专题目录" onClose={() => setDrawer(false)}>
      <div className="study-contents-head"><ListTree size={18}/><h3>专题目录</h3><button aria-label="关闭目录" onClick={() => setDrawer(false)}><X size={18}/></button></div>{menu}
    </Dialog>}
  </div>
}
