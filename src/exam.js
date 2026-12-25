export function examIds(course){
 const papers=new Set(),used=new Set()
 const bank=new Map(course.quiz_items.map(q=>[q.id,q]))
 for(const p of course.mock_papers||[]){
  if(papers.has(p.id)||p.questions.reduce((a,r)=>a+r.points,0)!==p.total)throw Error('模拟卷编号重复或分值不符')
  papers.add(p.id)
  for(const r of p.questions){
   const q=bank.get(r.quiz_id)
   if(!q||(!q.q_type.startsWith('mcq_')&&q.options?.length)||used.has(q.id)||!q.answer||!q.explanation?.trim()||q.exam_refs?.length||q.answer_status==='unavailable'||q.legacy?.verification_status==='reference_only'||!q.source_ref?.startsWith('模拟卷')) throw Error('模拟卷题目缺失、重复或缺答案解析与模拟来源')
   used.add(q.id)
  }
 }
 if(papers.size&&course.quiz_items.some(q=>q.source_ref?.startsWith('模拟卷')&&!used.has(q.id)))throw Error('存在未编入试卷的模拟题')
 if(course.derivation_chains.some(t=>used.has(t.worked_example_ref)))throw Error('模拟题不能作为考纲例题')
 return used
}
export function regular(course){
 if(!course?.mock_papers?.length)return course
 const ids=examIds(course)
 return {...course,quiz_items:course.quiz_items.filter(q=>!ids.has(q.id))}
}
export function collect(p,ids,now){
 for(const id of new Set(ids)){
  const old=p.sprint_pool[id]
  if(!old?.in_pool)p.sprint_pool[id]={...old,in_pool:true,peak:false,note:old?.note||'',updated_at:Math.max(now,(old?.updated_at||0)+1)}
 }
}
export function mark(q,answer){
 if(!q.q_type.startsWith('mcq_')||!answer?.length)return null
 return [...answer].sort().join('')===[q.answer].flat().sort().join('')
}
