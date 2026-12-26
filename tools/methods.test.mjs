import test from 'node:test'
import assert from 'node:assert/strict'
import {methodCatalogue,methodLocation} from '../src/methods.js'
import {collect} from '../src/exam.js'
import {inPeak,sprintPlan,codeRecall} from '../src/sprint.js'
import {mergeProgress,selectPeak,saveQuestion,validateProgress} from '../src/progress.js'

const template={id:'m',node_id:'a',title:'轮转',track:'compute',steps:[{}],pseudocode:'t ← 0',lesson:{example:'给定一个进程\n答案',quiz_ids:['q','z','mis','choice','exa'],goals:[{action:'求值',check:'求时间',answer:'2',criterion:'代入'}]}}
const q=(id,meta={})=>({id,node_id:'b',track:'compute',q_type:'calculation',linked_template_id:'m',stem:'修改题设 '+id,answer:'5',...meta})
const quiz_items=[q('q'),q('z',{task_kind:'pseudocode',q_type:'short_answer'}),q('mis',{linked_template_id:'n'}),q('choice',{track:'memory'}),q('exa',{stem:'给定一个进程'}),q('exam',{source_ref:'模拟卷 A',explanation:'过程'})]
const course={outline_nodes:[{id:'a',parent_id:null,order:1},{id:'b',parent_id:null,order:2}],concept_cards:[],contrast_matrices:[],derivation_chains:[template],quiz_items,mock_papers:[{id:'p',questions:[{quiz_id:'exam',points:1}],total:1}]}
const blank=()=>({schema_version:1,course_id:'course',device_id:'a',sprint_pool:{},template_mastery:{},attempts:[]})

test('离线双方分别添加备注与同题错题、考前收藏，合并不丢失',()=>{
 for(const [noteTime,poolTime] of [[10,20],[20,10],[20,20]]){
   const a=blank(),b=blank()
   saveQuestion(a,'q',false,'先同步时间',noteTime)
   selectPeak(a,'q','q',true,noteTime)
   saveQuestion(b,'q',true,'',poolTime)
   const r=mergeProgress(a,b)
   assert.equal(r.sprint_pool.q.note,'先同步时间')
   assert.equal(r.sprint_pool.q.in_pool,true)
   assert.equal(inPeak(r,'q','q'),true)
   assert.deepEqual(r,mergeProgress(b,a))
   assert.deepEqual(r,mergeProgress(r,r))
 }
})

test('清空备注与移除错题各自保留删除时间，旧文件不可复活',()=>{
 const old=blank()
 old.sprint_pool.q={note:'原笔记',updated_at:5,in_pool:true,peak:true}
 const a=structuredClone(old),b=structuredClone(old)
 saveQuestion(a,'q',true,'',7)
 saveQuestion(b,'q',false,undefined,6)
 const r=mergeProgress(a,b)
 assert.deepEqual(r,mergeProgress(b,a))
 assert.deepEqual(r,mergeProgress(r,old))
 assert.deepEqual(r,mergeProgress(a,mergeProgress(old,b)))
 assert.equal(r.sprint_pool.q.in_pool,false)
 assert.equal(r.sprint_pool.q.note,'')
 assert.equal(inPeak(r,'q','q'),true)
})

test('模拟卷批量加入和远端单独更改备注同时发生',()=>{
 const a=blank(),b=blank()
 saveQuestion(a,'q',false,'采分点',8)
 collect(b,['q','q'],20)
 const r=mergeProgress(a,b)
 assert.equal(r.sprint_pool.q.in_pool,true)
 assert.equal(r.sprint_pool.q.note,'采分点')
 for(const field of ['note_updated_at','pool_updated_at']){
   for(const n of [-1,'a',21,0.5]){
     const invalid=structuredClone(r)
     invalid.sprint_pool.q[field]=n
     assert.throws(()=>validateProgress(invalid))
   }
 }
})


test('方法只取对应普通题，跨专题取题，排除卷题、记忆、已展示的例题和其他模板的题',()=>{
 const m=methodCatalogue(course)
 assert.deepEqual(m.calc[0].questions.map(q=>q.id),['q'])
 assert.deepEqual(m.code[0].questions.map(q=>q.id),['z'])
 const pos=methodLocation(m,{id:'m',kind:'code',step:'practice',question:'z'})
 assert.equal(pos.entry,m.code[0])
 assert.equal(pos.step,'practice')
 assert.equal(methodLocation(m,{id:'missing',kind:'code',step:'practice'}).step,'example')
 assert.equal(methodLocation(m,null).kind,'calc')
})

test('旧版无代码练习，默写复用原模板，单独收藏可被解析，不能调用考纲目标自测',()=>{
 const old={...course,quiz_items:[],mock_papers:[]}
 const m=methodCatalogue(old)
 const item=codeRecall(template)
 assert.deepEqual(m.code[0].questions,[item])
 assert.equal(m.calc.length,0)
 const p=blank()
 selectPeak(p,'q',item.id,true)
 assert.equal(sprintPlan(old,p).selected[0].id,item.id)
 assert.equal(sprintPlan(old,p).pool.length,0)
 saveQuestion(p,item.id,true,'确认先后')
 assert.equal(sprintPlan(old,p).pool[0].id,item.id)
})

test('同题两处独立收藏与备注，取消、重加和流程均不串联',()=>{
 const p=blank()
 for(const [wrong,peak] of [[false,true],[true,true],[true,false],[false,false],[false,true]]){
   selectPeak(p,'q','q',peak,2)
   saveQuestion(p,'q',wrong,'时间片',2)
   const plan=sprintPlan(course,p)
   assert.equal(plan.pool.length,Number(wrong))
   assert.equal(plan.selected.length,Number(peak))
   assert.equal(p.sprint_pool.q.note,'时间片')
   validateProgress(p)
 }
 selectPeak(p,'calc','m',true,3)
 selectPeak(p,'code','m',true,3)
 assert.deepEqual(sprintPlan(course,p).flows.map(x=>x.kind),['calc','code'])
 selectPeak(p,'calc','m',false,3)
 assert.deepEqual(sprintPlan(course,p).flows.map(x=>x.kind),['code'])
 assert.equal(inPeak(p,'q','q'),true)
 assert.deepEqual(p.template_mastery,{})
})

test('旧选择先迁移，更新备注或错题状态不影响考前，离线两端合并同毫秒移除优先',()=>{
 const a=blank(),b=blank()
 a.sprint_pool.q={in_pool:true,peak:true,note:'分类',updated_at:6}
 b.device_id='b'
 saveQuestion(b,'q',false,'另一设备',9)
 let merged=mergeProgress(a,b)
 assert.equal(inPeak(merged,'q','q'),true)
 assert.equal(merged.sprint_pool.q.note,'另一设备')
 assert.deepEqual(merged,mergeProgress(b,a))
 saveQuestion(a,'q',false,undefined,7)
 assert.equal(inPeak(a,'q','q'),true)
 assert.equal(a.sprint_pool.q.note,'分类')
 selectPeak(a,'q','q',false,11)
 selectPeak(b,'q','q',true,11)
 selectPeak(b,'code','m',true,10)
 merged=mergeProgress(a,b)
 assert.equal(inPeak(merged,'q','q'),false)
 assert.equal(inPeak(merged,'code','m'),true)
 assert.deepEqual(mergeProgress(merged,a),merged)
 assert.deepEqual(mergeProgress(merged,JSON.parse(JSON.stringify(merged))),merged)
 for(const [key,value] of [['q:',true],['q:x',1],['memory:x',true],['calc:x y',false]]){
   assert.throws(()=>validateProgress({...merged,peak_items:{[key]:{selected:value,updated_at:1}}}))
 }
})
