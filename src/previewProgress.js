import Dexie from 'dexie'
import {db,loadCourse} from './store.js'
import {mergeIntoCourse} from './progress.js'
import {orderedCards,selfTest,codeRecall} from './sprint.js'

const draft = id => /^preview-[0-9a-f]{20}$/.test(id)
const title = m => m.title.replace(/（试用·待复核）$/, '').trim()

// 正式课以课程编号为准。旧试用编号只根据课名生成，还要核对题目和考纲。
// 试用转正式只单向继承，不向试用课传播其他正式课的个人数据。
export function compatible(old, current) {
  const a=old.manifest, b=current.manifest
  if (!draft(a.course_id)) return a.course_id===b.course_id
  if (title(a)!==title(b) || (draft(b.course_id)&&a.course_id!==b.course_id)) return false
  const nodes=new Map(old.course.outline_nodes.map(n=>[n.id,n.title]))
  const questions=new Map(old.course.quiz_items.map(q=>[q.id,q]))
  const common=current.course.quiz_items.filter(q=>{
    const prev=questions.get(q.id)
    return prev && prev.node_id===q.node_id && prev.stem===q.stem && prev.q_type===q.q_type
  })
  return common.length>0 && current.course.outline_nodes.some(n=>nodes.get(n.id)===n.title)
}

function identities(course) {
  const nodes=new Map(course.outline_nodes.map(n=>[n.id,n.title]))
  const questions=new Map(), cards=new Map()
  function add(q) {
    questions.set(q.id,JSON.stringify([q.node_id,nodes.get(q.node_id),q.q_type,q.stem,q.options]))
  }
  course.quiz_items.forEach(add)
  for(const c of orderedCards(course)){
    cards.set(c.id,JSON.stringify([c.node_id,nodes.get(c.node_id),c.term||c.title,c.recall,c.steps,c.pseudocode]))
    for(const goal of c.lesson?.goals||[]) add(selfTest(c,goal))
    if(c.pseudocode?.trim()) add(codeRecall(c))
  }
  return {questions,cards}
}

export function matchingProgress(progress,previous,current) {
  const a=identities(previous), b=identities(current)
  const same=(group,id)=>a[group].has(id)&&a[group].get(id)===b[group].get(id)
  const question=id=>same('questions',id)
  const card=id=>same('cards',id)
  const pick=(rows,match)=>Object.fromEntries(Object.entries(rows||{}).filter(([id])=>match(id)))
  return {...progress,
    sprint_pool:pick(progress.sprint_pool,id=>question(id)||card(id)),
    template_mastery:pick(progress.template_mastery,card),
    grades:pick(progress.grades,card),
    question_grades:pick(progress.question_grades,question),
    peak_items:pick(progress.peak_items,key=>{
      const id=key.slice(key.indexOf(':')+1)
      return key.startsWith('q:')?question(id):card(id)
    }),
    attempts:progress.attempts.filter(row=>question(row.item_id))
  }
}

// 保留每份网页自己的正文与图片。逐项核对，避免同号异题继承旧答案。
export async function inheritPreviewProgress(id) {
  const current=await loadCourse(id)
  if (!current) return
  let incomplete=false
  for (const name of await Dexie.getDatabaseNames()) {
    if (name===db.name || !/^FinalSprintPreview(?:[a-f0-9]{20})?$/.test(name)) continue
    const other=new Dexie(name)
    try {
      await other.open()
      const manifests=await other.table('manifests').toArray()
      for (const m of manifests) {
        if (m.course_id!==id && !(draft(m.course_id)&&!draft(id)&&title(m)===title(current.manifest))) continue
        const progress=await other.table('progress').get(m.course_id)
        if (!progress) continue
        const course=(await other.table('courses').get(m.course_id))?.course
        if (!compatible({manifest:m,course},current)) continue
        const matched=matchingProgress(progress,course,current.course)
        await mergeIntoCourse({...matched,course_id:id},id)
      }
    } catch { incomplete=true }
    finally { other.close() }
  }
  return incomplete
}
