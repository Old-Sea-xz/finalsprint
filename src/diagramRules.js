export function drawingTask(q){
 return !q.q_type?.startsWith('mcq_') && (q.drawing ?? /(?:画出|绘制|作出|绘出|画执行|列出)[^。？；\n]{0,24}(?:图|时间轴|时间线|曲线)/.test(q.stem))
}
export function isPaper(image){
 return /试卷原图|原卷扫描|整卷照片/.test(image.caption) || /^assets\/paper-[a-f0-9]{32}\./i.test(image.path)
}
// Legacy worked solutions use three explicit interval notations. Never infer a missing step.
export function timelines(q){
 if(!drawingTask(q)||q.solution_images?.length||!/(甘特图|时间轴|时间线)/.test(q.stem))return []
 const result=[]
 for(const sentence of (q.explanation||'').split(/[。\n]/)){
   const label=sentence.match(/^(FCFS|SRTN?|RR|SJF)[:：]/)?.[1]||''
   const tokens=sentence.replace(/^(?:FCFS|SRTN?|RR|SJF)[:：]|^时间轴为\s*/,'').split(/[，、]/)
   if(tokens.length<2||tokens.length>80)continue
   const parts=[]
   for(const token of tokens){
     const text=token.split('（')[0].trim()
     const a=text.match(/^(P\d{1,2}|[甲乙丙丁戊己庚辛壬癸])(?:\[|\s+)(\d{1,5})[～–-](\d{1,5})\]?$/)
     const b=text.match(/^(\d{1,5})[～–-](\d{1,5})\s*([甲乙丙丁戊己庚辛壬癸])$/)
     if(!a&&!b)break
     const [name,from,to]=a?[a[1],+a[2],+a[3]]:[b[3],+b[1],+b[2]]
     if(to<=from||(parts.length&&parts.at(-1).to!==from))break
     parts.push({name,from,to})
   }
   if(parts.length===tokens.length&&parts.at(-1).to-parts[0].from<=100)result.push({label,parts})
 }
 return result
}
