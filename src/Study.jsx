import React, {useEffect, useMemo, useRef, useState} from 'react'
import {ArrowLeft, ArrowRight, BookOpen, Calculator, CodeXml, ChevronRight, GitCompareArrows, Layers3, ListTree, Presentation, PanelLeftClose, PanelLeftOpen, MessageSquareQuote, X} from 'lucide-react'
import {Dialog, Figures, Rich, Template} from './Reader'
import './study.css'
import Perception from './Perception'

const weights = {high: '重点', mid: '常规', low: '拓展'}

import {PoolControl} from './Practice'
import {collectOutline,orderedCards,selfTest} from './sprint.js'

function Outline({tree, selected, choose, cards, active}) {
  const list=useRef(null)
  const path=useMemo(()=>{
    const ids=new Set()
    for(let n=tree.byId.get(selected); n; n=tree.byId.get(n.parent_id)) ids.add(n.id)
    return ids
  },[tree,selected])
  const [expanded,expand]=useState(path)
  useEffect(()=>{expand(path)},[path,active])
  useEffect(()=>{
    if(expanded!==path)return
    const entry=list.current?.querySelector('[aria-current="page"]') || list.current?.querySelector('[aria-current="location"]')
    const pane=list.current?.closest('.study-side,.study-drawer')
    if(!entry || !pane)return
    const frame=requestAnimationFrame(()=>{
      pane.scrollTop+=entry.getBoundingClientRect().top-pane.getBoundingClientRect().top-pane.clientHeight/3
    })
    return ()=>cancelAnimationFrame(frame)
  },[active,selected,path,expanded])
  function branch(parent) {
    return <ul>{(tree.children.get(parent) || []).map(node => {
      const entries = cards.get(node.id) || []
      const children=tree.children.has(node.id)
      const sub=entries.filter((item,i)=>i>0 || (entries.length>1 && (item.term||item.title)!==node.title))
      const kids = children || sub.length>0
      const open = expanded.has(node.id)
      return <li key={node.id}>
        <div className={`study-leaf ${selected === node.id && !sub.some(c=>c.id===active) ? 'selected' : ''}`}>

          {kids?<button className="study-expand" aria-label={(open?'收起':'展开')+node.title} aria-expanded={open} onClick={()=>{
            const next=new Set(expanded)
            if(open)next.delete(node.id)
            else next.add(node.id)
            expand(next)
          }}><ChevronRight size={15} className={open?'turned':''}/></button>:<span className="study-terminal"/>}
          <button type="button" className="study-jump" aria-current={selected === node.id ? 'location' : undefined}
            onClick={() => {if(kids)expand(new Set([...expanded,node.id]));choose(node.id, null, kids&&!entries.length)}}><span>{node.title}</span>
            <small className={`study-weight weight-${node.priority}`}>{weights[node.priority]}</small>
          </button>
        </div>
        {open && sub.length > 0 && <ul className="study-items">{sub.map((item,i) =>
          <li key={item.id}>{sub.length>1 && item.lesson && sub[i-1]?.lesson?.stage !== item.lesson.stage && <small className="lesson-stage">{item.lesson.stage}</small>}<button aria-current={active === item.id ? 'page' : undefined}
            onClick={() => choose(node.id,item.id)}>{item.term || item.title}</button></li>)}</ul>}
        {open && tree.children.has(node.id) && branch(node.id)}
      </li>
    })}</ul>
  }
  return <nav ref={list} className="study-tree" aria-label="考纲知识树">{branch(null)}</nav>
}

function CardHeading({label, icon: Icon}) {
  return <div className="study-card-tools"><span><Icon size={15} strokeWidth={1.7}/>{label}</span></div>
}

export function Goal({goal,index,card,progress,setPool,setPeak,features}) {
  const question=selfTest(card,goal)
  const saved=progress.sprint_pool?.[question.id]
  const [attempt,setAttempt]=useState(false)
  const [shown,show]=useState(false)
  return <section className="goal">
    <h4 className="g-label">即时自测 {index+1}　{goal.action}</h4>
    <Rich text={goal.check}/>
    <textarea rows="2" placeholder="写下思路，或先默答" aria-label={'自测草稿 '+(index+1)} onChange={e=>setAttempt(!!e.target.value.trim())}/>
    <button aria-expanded={shown} onClick={()=>show(!shown)}>{shown?'收起参考':attempt?'查看参考答案':'已默答，查看参考答案'}</button>
    <PoolControl key={question.id} item={question} saved={saved} features={features} setPool={setPool}/>
    {shown && <div className="check-answer"><strong>参考答案</strong><Rich text={goal.answer}/><small>核对标准　{goal.criterion}</small></div>}
  </section>
}

function Lesson({item,courseId,progress,setPool,setPeak,features,children,method=false}) {
  const l=item.lesson
  return <div className="lesson">
    <div className="lesson-body">
      <h4>{item.prompt || l.question}</h4>
      {item.recall?.length ? <Recall {...{item,progress,setPool,setPeak,features}}/> : item.term && <Rich text={item.definition}/>}
      {item.prompt && item.prompt!==l.question && <h4>{l.question}</h4>}
      {l.principle.split('\n').every(line=>line.includes('｜')) ? l.principle.split('\n').map((line,i)=>{
        const [name,detail]=line.split(/｜(.*)/s)
        return <div key={i}><b>{name}</b><Rich text={detail}/></div>
      }) : <section className="explain"><Rich text={l.principle}/></section>
      }
      {item.id==='card_v2_3' && courseId==='dlut-vehicle-nav' && <Perception item={item} compact/>}
      {children}
      {!method && <div><b>例子</b><Rich text={l.example}/></div>}
      <div><b>易混点</b><Rich text={l.boundary}/></div>
    </div>
    {l.goals.map((g,i)=><Goal goal={g} index={i} key={g.action} card={item} {...{progress,setPool,setPeak,features}}/>)}
  </div>
}

function Concept({nodeTitle,item, courseId, progress, setPool,setPeak,features}) {
  const points = item.key_points || []
  const brief = points.filter(point => point.length <= 180)
  const more = points.filter(point => point.length > 180)
  return <article className="study-card">
    <CardHeading label={item.lesson?.kind || "概念卡"} icon={BookOpen}/>
    {item.term!==nodeTitle && <h3>{item.term}</h3>}
    {item.lesson ? <Lesson {...{item,courseId,progress,setPool,setPeak,features}}/> : courseId === 'dlut-vehicle-nav' && item.id === 'card_v2_3' ? <Perception item={item}/> : <>
    {item.prompt&&<h4 className="intro-question">{item.prompt}</h4>}
    {item.recall?.length?<Recall {...{item,progress,setPool,setPeak,features}}/>:<Rich text={item.definition}/>}
    {brief.length > 0 && <ul className="study-points">{brief.map(point => <li key={point}><Rich text={point}/></li>)}</ul>}
    {more.length > 0 && <section className="study-details"><h4 className="g-label">完整讲解</h4>{more.map(point => <Rich key={point} text={point}/>)}</section>}
    </>}
  </article>
}

function Contrast({item, courseId, progress, setPool,setPeak,features}) {
  return <article className="study-card">
    <CardHeading label="辨析卡" icon={GitCompareArrows} {...{item, progress, setPool}}/>
    <h3>{item.title}</h3>
    {item.lesson && <Lesson {...{item,courseId,progress,setPool,setPeak,features}}/>}
    {item.dimensions.map((dim,i) => <section className="study-contrast" key={i}>
      <h4>{dim.heading}</h4>
      <dl>{dim.items.map((entry,j) => <div key={j}><dt>{entry.name}</dt><dd><Rich text={entry.diff_point}/></dd></div>)}</dl>
    </section>)}
    {item.summary && <div className="study-summary"><Rich text={item.summary}/></div>}
  </article>
}

const outlineBlock = section => !/^method:(code|calc):./.test(section.id)
const isReference = section => /^(课件摘录|课件原图|参考资料|原文摘录)/.test(section.title)
export function Modules({manifest,node,position,reference=false}) {
  const blocks = (manifest.player?.sections||[]).filter(s=>outlineBlock(s)&&isReference(s)===reference&&s.position===position&&(!s.node_id||s.node_id===node.id))
  return blocks.map(section=><section key={section.id} className="course-module">
    <h4 className="g-label">{section.title}</h4>
    <SectionBlocks blocks={section.blocks}/>
  </section>)
}

export function SectionBlocks({blocks}) {
  return blocks.map((b,i)=>{
      if(b.kind==='text') return <Rich key={i} text={b.text}/>
      if(b.kind==='qa') return <section key={i}><b>{b.question}</b><Rich text={b.answer}/></section>
      if(b.kind==='table') return <div key={i} className="module-table"><table>
        <thead><tr>{b.headers.map((h,k)=><th key={k}>{h}</th>)}</tr></thead>
        <tbody>{b.rows.map((r,k)=><tr key={k}>{r.map((cell,j)=><td key={j}><Rich text={cell}/></td>)}</tr>)}</tbody>
      </table></div>
      const List=b.kind==='steps'?'ol':'ul'
      return <List key={i}>{b.items.map((x,k)=><li key={k}><Rich text={x}/></li>)}</List>
    })
}

export {Flashcards} from './Review'
import {Recall} from './Review'
export default function Study({course, manifest, initialCard, nodeId, setNodeId, startTopic, progress, setPool, setPeak, pin,features,methods,openMethod}) {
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
  const [compact, setCompact] = useState(false)
  const [drawer, setDrawer] = useState(false)
  const titleRef = useRef(null)
  const oldNode = useRef(null)
  const courseId = manifest.course_id
  const questions = course.quiz_items.filter(q => q.node_id === node.id)
  const pages=tree.flat.flatMap(n=>cards.get(n.id)||[n])
  const paths=active?.steps&&methods?['calc','code'].filter(k=>methods[k].some(r=>r.item.id===active.id)):[]
  const index = pages.indexOf(active||node)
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
  const directory='专题目录'
  const menu=<Outline cards={cards} active={active?.id} tree={tree} selected={node.id} choose={choose}/>
  const prev = pages[index-1]
  const next = pages[index+1]
  const turn = item => choose(item.node_id || item.id,item.node_id ? item.id : null)
  const [references,setReferences]=useState(false)
  const quoteList = node.teacher_quotes || []
  const ownImages=active?.images||[]
  const related=ownImages.length?ownImages:entries.flatMap(entry=>entry.images||[])
  const slides=Array.from(new Map(related.map(image=>[image.path,image])).values())
  const hasPpt=slides.some(image=>/\.pptx?\b|幻灯片|课件第/i.test(image.caption))
  const hasReferences = slides.length || active?.source_ref || quoteList.length ||
    manifest.player?.sections?.some(s=>outlineBlock(s)&&isReference(s)&&(!s.node_id||s.node_id===node.id))
  const quote = entry => <blockquote key={entry.quote}>
    <Rich text={entry.quote}/><cite>{entry.source}{entry.page ? ` · 第 ${entry.page} 页` : ''}</cite>
  </blockquote>
  return <>
    <div className={compact?"study-layout compact":"study-layout"}>
    <aside className="study-side">
      <div className="study-contents-head">
        {!compact&&<h3>{directory}</h3>}
        <button type="button" className="icon-btn" aria-expanded={!compact} title={(compact?'展开':'收起')+directory} aria-label={(compact?'展开':'收起')+directory} onClick={()=>setCompact(!compact)}>{compact?<PanelLeftOpen size={18}/>:<PanelLeftClose size={18}/>}</button>
      </div>
      {!compact&&menu}
    </aside>
    <section className="study-article" aria-label="当前考点">
      <header className="study-head" ref={titleRef}>
        <div className="study-context"><span>{parent && <><ListTree size={15}/>{parent.title} <ChevronRight size={13}/></>}</span>
          <button type="button" className="study-menu-open" onClick={() => setDrawer(true)} aria-haspopup="dialog"><ListTree size={17}/>{directory}</button>
        </div>
        <div className="study-title-row">
        <div className="study-title"><h2>{node.title}</h2><span className={`study-priority weight-${node.priority}`}>{weights[node.priority]}考点</span></div>
        {!!hasReferences && <button className="reference-open slide-open" aria-haspopup="dialog" onClick={()=>setReferences(true)}><Presentation size={16}/>{hasPpt?'相关 PPT':'课件参考'}</button>}
        </div>
        {node.focus && node.focus!==active?.prompt && node.focus!==active?.lesson?.question && <p className="lesson-focus">{node.focus}</p>}
        <div className="study-actions">
        {paths.length?paths.map(k=><button key={k} className="topic-start" onClick={()=>openMethod(k,active)}>
          {k==='code'?<CodeXml size={16}/>:<Calculator size={16}/>}{k==='code'?'伪代码专题':'计算专题'}<ArrowRight size={15}/>
        </button>):questions.length > 0 && <button className="topic-start" onClick={() => startTopic(questions[0])}>本专题练习 · {questions.length} 题 <ArrowRight size={15}/></button>}
        </div>
      </header>
      <div key={active?.id || node.id} className="study-content">
        <Modules manifest={manifest} node={node} position="before"/>
        {active&&!active.term&&!active.lesson&&<Recall item={active} {...{progress,setPool,setPeak,features}}/>}
        {active?.term && <Concept nodeTitle={node.title} item={active} {...{courseId, progress, setPool,setPeak,features}}/>}
        {active?.dimensions && <Contrast item={active} {...{courseId, progress, setPool,setPeak,features}}/>}
        {active?.steps && <section className="study-card study-template">
          <CardHeading label={paths.length?'方法原理':'推演模板'} icon={Layers3}/>
          {paths.length?<>{active.title!==node.title&&<h3>{active.title}</h3>}
            {active.lesson?<Lesson item={active} method {...{courseId,progress,setPool,setPeak,features}}/>:
              <Rich text={active.trigger_signals.join(' · ')}/>}</>:
            active.lesson?<Lesson item={active} {...{courseId,progress,setPool,setPeak,features}}><Template hideExample item={active} {...{course,progress,pin}}/></Lesson>:
              <Template hideExample item={active} {...{course,progress,pin}}/>}
        </section>}
        {!active && !!tree.children.get(node.id)?.length &&
          <div className="study-child-list"><h3>本章考点</h3>{tree.children.get(node.id).map(child =>
            <button type="button" key={child.id} onClick={() => choose(child.id)}>{child.title}<ArrowRight size={15}/></button>)}</div>}
        {!active && !tree.children.get(node.id)?.length &&
          <p className="study-note">本考点暂无讲义卡片。</p>}
        <Modules manifest={manifest} node={node} position="after"/>
        <nav className="study-turn" aria-label="切换考点">
          {prev && <button type="button" onClick={() => turn(prev)}><ArrowLeft size={17}/><span>{prev.node_id===node.id?'上一知识点':'上一专题'}<strong>{prev.term || prev.title}</strong></span></button>}
          {next && <button type="button" className="next" onClick={() => turn(next)}><span>{next.node_id===node.id?'下一知识点':'下一专题'}<strong>{next.term || next.title}</strong></span><ArrowRight size={17}/></button>}
        </nav>
      </div>
    </section>

    {references && <Dialog className="reference-drawer slide-drawer" label="课件参考" onClose={()=>setReferences(false)}>
      <div className="dialog-header"><h2>{hasPpt?'相关 PPT':'课件参考'}</h2><button className="icon-btn" aria-label="关闭课件参考" onClick={()=>setReferences(false)}><X size={18}/></button></div>
      <h3>{active?.term||active?.title||node.title}</h3>
      {active?.source_ref&&<small className="study-source">{active.source_ref}</small>}
      <Figures key={active?.id} strip images={slides} courseId={courseId}/>
        {quoteList.length > 0 && <aside className="study-quotes">
          <div className="study-quote-label"><MessageSquareQuote size={16}/>{courseId === 'finalsprint-demo' ? '讲义提示' : '教师原话'}</div>
          {quote(quoteList[0])}
          {quoteList.length > 1 && <section><h4 className="g-label">其余 {quoteList.length-1} 条原话</h4>{quoteList.slice(1).map(quote)}</section>}
        </aside>}
      <Modules manifest={manifest} node={node} position="before" reference/>
      <Modules manifest={manifest} node={node} position="after" reference/>
    </Dialog>}
    {drawer && <Dialog className="study-drawer" label={directory} onClose={() => setDrawer(false)}>
      <div className="study-contents-head"><ListTree size={18}/><h3>{directory}</h3><button aria-label="关闭目录" onClick={() => setDrawer(false)}><X size={18}/></button></div>{menu}
    </Dialog>}
  </div></>
}
