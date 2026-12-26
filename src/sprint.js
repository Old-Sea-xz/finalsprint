export function collectOutline(nodes) {
  const children = new Map()
  const byId = new Map(nodes.map(node => [node.id, node]))
  for (const node of nodes) {
    if (!children.has(node.parent_id)) children.set(node.parent_id, [])
    children.get(node.parent_id).push(node)
  }
  for (const group of children.values()) group.sort((a,b) => a.order - b.order)
  const flat = []
  function visit(parent) {
    for (const node of children.get(parent) || []) {
      flat.push(node)
      visit(node.id)
    }
  }
  visit(null)
  return {children, byId, flat}
}

export function examCount(item) {
  return new Set((item.exam_refs || []).filter(r=>r.source.trim()).map(r=>r.exam_id.trim().toLowerCase()).filter(Boolean)).size
}

export function orderedCards(course) {
  const cards = [...course.concept_cards,...course.contrast_matrices,...course.derivation_chains]
  if (!cards.some(c=>c.sequence)) return cards
  cards.sort((a,b)=>a.sequence?.position-b.sequence?.position)
  const rank = new Map(collectOutline(course.outline_nodes).flat.map((n,i)=>[n.id,i]))
  const done = new Set()
  let last = -1
  for(const c of cards) {
    const current = rank.get(c.node_id)
    if (c.sequence?.position !== done.size+1 || current == null || current < last ||
        c.sequence.requires.some(id=>!done.has(id))) throw Error('知识点排序或前置关系有误：'+c.id)
    last = current
    done.add(c.id)
  }
  return cards
}

export function selfTest(card,goal) {
  // v1.2 未记录自测编号，按原目标生成可重复的编号，显示顺序变化不影响已有备注。
  const fallback = ()=>'check:'+card.id+':'+Array.from(goal.action,ch=>ch.codePointAt(0).toString(16)).join('.')
  return {id:card.check_ids?.[goal.action] || fallback(),node_id:card.node_id,
    q_type:'self_test',stem:goal.check,answer:goal.answer,explanation:goal.criterion,
    track:card.track,linked_template_id:card.steps?card.id:card.linked_template_id,
    source_ref:card.term||card.title}
}

// 兼容旧包只有伪代码讲解的专题，默写题随模板 ID 一起同步。
export function codeRecall(card) {
  return {id:'method:code:'+card.id,node_id:card.node_id,q_type:'short_answer',
    stem:'默写「'+card.title+'」的伪代码，写清初值、关键操作和执行顺序。',
    answer:card.pseudocode,explanation:card.lesson?.boundary,track:'compute',
    task_kind:'pseudocode',linked_template_id:card.id,source_ref:card.title}
}

export function courseFeatures(course,manifest) {
  const enabled=(key,fallback)=>manifest?.player?.[key]??fallback
  const cards=orderedCards(course)
  const canFlash=cards.some(c=>c.recall?.length)
  const canCompute=!!course.derivation_chains.length || course.quiz_items.some(q=>q.track==='compute')
  const canRemember=course.quiz_items.some(q=>q.track==='memory')||cards.some(c=>c.track==='memory'&&c.lesson?.goals?.length)
  const compute=canCompute && enabled('compute',true)
  const canFavorite=canFlash||!!course.quiz_items.length || cards.some(c=>c.lesson?.goals?.length||c.pseudocode?.trim())
  const favorites=canFavorite && (!!course.mock_papers?.length || enabled('favorites',true))
  return {canFlash,canFavorite,canCompute,canRemember,compute,favorites,flashcards:canFlash && enabled('flashcards',false)}
}

export function inPeak(progress,kind,id){
  return progress.peak_items?.[kind+':'+id]?.selected??(kind==='q'&&!!progress.sprint_pool?.[id]?.peak)
}

export function sprintPlan(course, progress) {
  const saved = x=>!!progress.sprint_pool?.[x.id]?.in_pool
  const questions = new Map(course.quiz_items.map(q=>[q.id,q]))
  const cards = orderedCards(course)
  const ordered = new Map(), legacy = []
  function add(item) { if(item && (saved(item)||inPeak(progress,'q',item.id))) ordered.set(item.id,item) }
  for(const node of collectOutline(course.outline_nodes).flat) {
    for(const card of cards) {
      if(card.node_id !== node.id) continue
      if(saved(card)&&!card.recall?.length)legacy.push(card)
      if(card.pseudocode?.trim())add(codeRecall(card))
      for(const g of card.lesson?.goals || []) add(selfTest(card,g))
      for(const id of card.lesson?.quiz_ids || []) add(questions.get(id))
    }
    for(const q of course.quiz_items) if(q.node_id === node.id) add(q)
  }
  const pool = [...ordered.values()].filter(saved)
  const memory = cards.filter(c=>c.recall?.length&&saved(c))
  const selected = [...ordered.values()].filter(q=>inPeak(progress,'q',q.id))
  const flows=cards.filter(c=>c.steps).flatMap(item=>['calc','code'].filter(kind=>
    (kind!=='code'||item.pseudocode?.trim())&&inPeak(progress,kind,item.id)).map(kind=>({kind,item})))
  return {pool,memory,selected,legacy,flows}
}
