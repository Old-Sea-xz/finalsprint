import React,{useEffect,useRef,useState} from 'react'
import {ArrowLeft,ArrowRight,BookOpen,Calculator,CodeXml,ListTree,PanelLeftClose,PanelLeftOpen,Pin,X} from 'lucide-react'
import {Dialog,Figures,Rich} from './Reader'
import {SectionBlocks} from './Study'
import {Question} from './Practice'
import {isPaper} from './diagramRules.js'
import {methodLocation} from './methods.js'
import {PeakMark} from './Review'
import './methods.css'

const names={calc:'计算专题',code:'伪代码专题'}
function Directory({list,active,onPick}){
  const ref=useRef(null)
  useEffect(()=>{
    const elem=ref.current?.querySelector('[aria-current]')
    const box=ref.current?.closest('.study-side,.study-drawer')
    if(elem&&box)box.scrollTop+=elem.getBoundingClientRect().top-box.getBoundingClientRect().top-box.clientHeight/3
  },[active])
  return <nav ref={ref} aria-label="专项目录" className="study-items method-menu">
    {list.map((row,i)=><React.Fragment key={row.item.id}>
      {row.node!==list[i-1]?.node && <h4>{row.node.title}</h4>}
      <button aria-current={active===row?'page':undefined} onClick={()=>onPick(row)}>{row.item.title}</button>
    </React.Fragment>)}
  </nav>
}

function Guide({item,kind,study,variables}){
  const code=kind==='code'
  return <aside className="method-guide">
    <h3>{variables && study?'变量与初值':'适用条件'}</h3>
    {variables && study?<SectionBlocks blocks={[variables]}/>:<>
      {study && item.lesson?.principle && <Rich text={item.lesson.principle}/>}
      <ul>{item.trigger_signals.map((s,i)=><li key={i}><Rich text={s}/></li>)}</ul>
    </>}
    <h3>{code?'执行流程':'解题步骤'}</h3>
    <ol>{item.steps.map(s=><li key={s.step_no}>
      <strong>{s.label}</strong>
      {study&&s.formula_or_rule!==s.label&&<Rich text={s.formula_or_rule}/>}
      {study&&s.trap_note&&<div className="method-trap"><Rich text={s.trap_note}/></div>}
    </li>)}</ol>
  </aside>
}

// 只在表头、行分隔符与列数都明确时分栏。分数中的斜线不作为分隔符。
function Walkthrough({value}){
  const lines=value.split('\n')
  const heading=lines.findIndex(x=>x.includes('　')&&x.includes(' / '))
  const cells=x=>x.split(/　| \/ /)
  const table=[]
  if(heading>=0){
    const length=cells(lines[heading]).length
    for(let idx=heading;idx<lines.length&&cells(lines[idx]).length===length;idx++)table.push(cells(lines[idx]))
  }
  if(table.length<2)return <Rich text={value}/>
  return <>
    <Rich text={lines.slice(0,heading).join('\n')}/>
    <div className="method-table" tabIndex={0} aria-label="计算过程表">
      <table><thead><tr>{table[0].map((v,i)=><th key={i}>{v}</th>)}</tr></thead>
        <tbody>{table.slice(1).map((row,i)=><tr key={i}>{row.map((v,j)=><td key={j}>{v}</td>)}</tr>)}</tbody>
      </table></div>
    <Rich text={lines.slice(heading+table.length).join('\n')}/>
  </>
}

function Example({entry,code,courseId,practice,trace}){
  const {item,example}=entry
  const l=item.lesson
  const value=l?.example
  const images=(item.images||[]).filter(pic=>!isPaper(pic)&&!/\.pptx?\b|幻灯片|课件第/i.test(pic.caption))
  const tracedCode=code&&trace.length===4&&trace[1].kind==='table'&&trace[3].kind==='text'
  const warning=tracedCode?trace[3].text:l?.boundary
  return <section className="method-example">
    {code&&<><h3>伪代码</h3><pre className="method-code" tabIndex={0}><code>{item.pseudocode}</code></pre></>}
    {(trace.length>0||value||example)&&<h3>{code?'运行示例':'演算示例'}</h3>}
    {!!images.length&&<Figures courseId={courseId} images={images}/>}
    {trace.length?<SectionBlocks blocks={tracedCode?trace.slice(0,-1):trace}/>:value?<Walkthrough value={value}/>:example&&<>
      <Rich text={example.stem}/>{example.options?.map((x,i)=><Rich key={i} text={x}/>)}
      <Figures courseId={courseId} images={example.images}/>
      <Rich text={Array.isArray(example.answer)?example.answer.join('、'):example.answer}/>
      {example.explanation!==example.answer&&<Rich text={example.explanation}/>}
      <Figures courseId={courseId} images={example.solution_images}/>
    </>}
    {warning&&<section className="method-boundary"><h4>易错提醒</h4><Rich text={warning}/></section>}
    {practice&&<button className="method-start" onClick={practice}>开始练习 <ArrowRight size={16}/></button>}
  </section>
}

export default function Methods({catalogue,location,change,showKnowledge,...props}){
  const [compact,collapse]=useState(false)
  const [drawer,open]=useState(false)
  const [last,setLast]=useState({})
  const {list,kind,entry,step,position}=methodLocation(catalogue,location)
  const {item,node,questions}=entry
  const {manifest,progress,pin}=props
  const code=kind==='code',study=step==='example'
  const blocks=manifest.player?.sections?.find(s=>s.id==='method:'+kind+':'+item.id && s.node_id===item.node_id)?.blocks||[]
  const variables=code&&blocks[0]?.kind==='list'?blocks[0]:null
  const trace=variables?blocks.slice(1):blocks
  const index=list.indexOf(entry)
  const pinned=!!progress.template_mastery?.[item.id]?.pinned
  const heading=useRef(null),toolbar=useRef(null)
  function alignTopic(){
    requestAnimationFrame(()=>{
      heading.current?.focus({preventScroll:true})
      const top=toolbar.current?.getBoundingClientRect().top
      if(top<55||top>window.innerHeight/3)toolbar.current?.scrollIntoView({block:'start'})
    })
  }
  function pick(row,target=kind){
    open(false)
    change({kind:target,id:row.item.id,step:'example'})
    alignTopic()
  }
  function switchKind(key){
    if(kind===key)return
    setLast({...last,[kind]:item.id})
    const options=catalogue[key]
    pick(options.find(x=>x.item.id===last[key])||options.find(x=>x.item.id===item.id)||options[0],key)
  }
  function toStep(next,i=position){
    if(next===step && i===position)return
    change({kind,id:item.id,step:next,question:questions[i]?.id})
    alignTopic()
  }
  const directory=<Directory list={list} active={entry} onPick={row=>pick(row)}/>
  const hasBoth=catalogue.calc.length>0&&catalogue.code.length>0
  return <section className="method-study" aria-label="专项学习">
    <div className="method-toolbar" ref={toolbar}>
      {hasBoth&&<nav className="method-kinds" aria-label="专题类别">
        {Object.entries(names).map(([key,name])=><button key={key} aria-pressed={key===kind} onClick={()=>switchKind(key)}>
          {key==='calc'?<Calculator size={17}/>:<CodeXml size={18}/>}{name}<small>{catalogue[key].length}</small>
        </button>)}
      </nav>}
      <button className="method-mobile-menu" onClick={()=>open(true)} aria-label="打开专项目录" aria-haspopup="dialog"><ListTree size={17}/>目录</button>
    </div>
    <div className={'study-layout'+(compact?' compact':'')}>
      <aside className="study-side">
        <div className="study-contents-head">{!compact&&<h3>专题目录</h3>}
          <button className="icon-btn" aria-expanded={!compact} aria-label={compact?'展开专题目录':'收起专题目录'} onClick={()=>collapse(!compact)}>
            {compact?<PanelLeftOpen size={18}/>:<PanelLeftClose size={18}/>}
          </button></div>
        {!compact&&directory}
      </aside>
      <article className="method-article">
        <header ref={heading} tabIndex={-1}>
          <div className="method-topic"><span>{node.title}　{index+1} / {list.length}</span>
            <button className="method-back" onClick={()=>showKnowledge(item)}><BookOpen size={15}/>考纲原理</button></div>
          <div className="method-title"><h2>{item.title}</h2>
            <button className={'icon-btn '+(pinned?'marked':'')} aria-pressed={pinned} aria-label={pinned?'取消重点模板':'标为重点模板'} onClick={()=>pin(item.id,!pinned)}><Pin size={17}/></button>
            <PeakMark item={item} kind={kind} {...props}/>
          </div>
          <nav className="method-steps-nav" aria-label="学习步骤">
            <button aria-pressed={study} onClick={()=>toStep('example')}>示例讲解</button>
            {questions.length>0&&<button aria-pressed={!study} onClick={()=>toStep('practice')}>动手练习</button>}
          </nav>
        </header>
        <div className={'method-workbook'+(study?'':' solving')+(code?' programming':'')} key={kind+':'+item.id}>
          <Guide {...{kind,item,study,variables}}/>
          <div className="method-work">
            {study&&<Example trace={trace} entry={entry} code={code} courseId={manifest.course_id}
              practice={questions.length?()=>toStep('practice'):null}/>}
            <div hidden={study} className="practice-view">
              {questions.length>0&&<Question {...props} key={questions[position].id} guided={kind} item={questions[position]} position={position} count={questions.length} move={i=>toStep('practice',i)}/>}
            </div>
          </div>
        </div>
        <nav className="study-turn" aria-label="切换专项">
          {index>0&&<button onClick={()=>pick(list[index-1])}><ArrowLeft size={16}/><span>上一个专题<strong>{list[index-1].item.title}</strong></span></button>}
          {index<list.length-1&&<button className="next" onClick={()=>pick(list[index+1])}><span>下一个专题<strong>{list[index+1].item.title}</strong></span><ArrowRight size={16}/></button>}
        </nav>
      </article>
    </div>
    {drawer&&<Dialog label="专项目录" className="study-drawer" onClose={()=>open(false)}>
      <div className="study-contents-head"><ListTree size={18}/><h3>{names[kind]}</h3><button aria-label="关闭目录" onClick={()=>open(false)}><X size={18}/></button></div>
      {directory}
    </Dialog>}
  </section>
}
