import {collectOutline, orderedCards, codeRecall} from './sprint.js'
import {regular} from './exam.js'

// 旧包没有 task_kind。只把明确要求写、改、执行代码的题作为代码练习。
export function asksForCode(q) {
  if(q.task_kind) return q.task_kind==='pseudocode'
  if(q.drawing || q.q_type.startsWith('mcq_')) return false
  const text=q.stem.replace(/\s+/g,'')
  return /(?:写出?|设计|实现|补全|补写|改正|编制|跟踪|执行|编写|补充|填写)[^。；？！]{0,20}(?:伪代码|PV操作|P[、,，/]V操作|同步代码|程序段)|(?:用|以|利用)伪代码(?:实现|描述|表示|写出|完成)|伪代码中[^。；？！]{0,15}(?:填空|补全|错误)/i.test(text)
}

// 题型标识跨普通练习、错题本和考前筛选共用。旧包的判断题编码为单选。
export function questionKind(q){
  if(!q.q_type || q.q_type==='self_test')return q.q_type
  if(asksForCode(q))return 'pseudocode'
  const ref=q.source_ref||''
  if(q.q_type==='mcq_single' && (q.legacy?.type==='true_false' || /(?:^|[\s·])判断题(?:第|\s|$)/.test(ref)
    || (q.options?.length===2 && q.options.every(s=>/^(正确|错误|对|错|√|×)$/.test(s.replace(/^\s*[A-Z][.．、]\s*/,'').trim())))))return 'true_false'
  if(q.q_type==='short_answer' && /(?:^|[\s·])综合(?:问题)?分析题(?:第|\s|$)/.test(ref))return 'analysis'
  return q.q_type
}

const usable=q=>q?.track==='compute' && q.answer!=null && q.answer_status!=='unavailable' && q.legacy?.verification_status!=='reference_only'
const clean=s=>String(s||'').replace(/\s+/g,'')

// 单个方法可同时出现在两个目录。题目按模板而非章节归属，禁止引用卷题。
export function methodCatalogue(course) {
  const {quiz_items}=regular(course)
  const bank=new Map(quiz_items.filter(usable).map(q=>[q.id,q]))
  const direct=new Map()
  for(const q of bank.values()){
    const key=q.linked_template_id
    if(!key)continue
    if(!direct.has(key))direct.set(key,[])
    direct.get(key).push(q)
  }
  const nodes=collectOutline(course.outline_nodes).flat
  const ranks=new Map(nodes.map((n,i)=>[n.id,i]))
  const templates=orderedCards(course).filter(item=>item.steps).sort((a,b)=>ranks.get(a.node_id)-ranks.get(b.node_id))
  const result={calc:[],code:[]}
  for(const item of templates){
    const lesson=item.lesson
    const code=!!item.pseudocode?.trim()
    const ref=bank.get(item.worked_example_ref)
    const example=ref && (!ref.linked_template_id||ref.linked_template_id===item.id) ? ref : null
    const questions=new Map((direct.get(item.id)||[]).map(q=>[q.id,q]))
    for(const id of lesson?.quiz_ids||[]){
      const q=bank.get(id)
      if(q&&!q.linked_template_id)questions.set(id,q)
    }
    for(const key of ['calc','code']){
      const programming=key==='code'
      if(programming&&!code)continue
      const matches=q=>asksForCode(q)===programming
      const demo=example&&matches(example)&&!lesson?.example?example:null
      const list=Array.from(questions.values()).filter(q=>matches(q)&&q!==demo&&
        !(lesson?.example && clean(lesson.example).startsWith(clean(q.stem))))
      if(!programming && code && !list.length && !demo && !(example && !asksForCode(example)))continue
      // 旧包缺代码练习时只用本模板做默写，不重复考纲自测。
      if(!list.length&&programming)list.push(codeRecall(item))
      result[key].push({item,example:demo,questions:list,node:nodes[ranks.get(item.node_id)]})
    }
  }
  return result
}

export function methodLocation(catalogue,value) {
  const kind=['calc','code'].includes(value?.kind)&&catalogue[value.kind].length ? value.kind : catalogue.calc.length?'calc':'code'
  const list=catalogue[kind]
  const entry=list.find(row=>row.item.id===value?.id)||list[0]
  const same=entry&&entry.item.id===value?.id&&kind===value?.kind
  const step=same&&value.step==='practice'&&entry.questions.length?'practice':'example'
  const position=same?Math.max(0,entry.questions.findIndex(q=>q.id===value.question)):0
  return {kind,entry,list,step,position}
}
