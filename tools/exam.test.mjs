import {test} from 'node:test'
import assert from 'node:assert/strict'
import {examIds,regular,collect,mark} from '../src/exam.js'
import {mergeProgress} from '../src/progress.js'
import {sprintPlan} from '../src/sprint.js'

function load(){
 const ids=Array.from({length:4},(_,i)=>'mock-a'+(i+1))
 const questions=ids.map(quiz_id=>({quiz_id,points:2}))
 const items=[...Array.from({length:7},(_,i)=>'q'+i),...ids]
 return {outline_nodes:[{id:'n',title:'T',parent_id:null,order:1}],concept_cards:[],contrast_matrices:[],derivation_chains:[],
  mock_papers:[{id:'mock',total:8,questions}],
  quiz_items:items.map(id=>({id,node_id:'n',q_type:'calculation',answer:'1',explanation:'x',source_ref:ids.includes(id)?'模拟卷':'练习'}))}
}
test('原题和模拟题互斥，旧课不改变',()=>{
 const c=load()
 assert.equal(examIds(c).size,4)
 assert.equal(regular(c).quiz_items.length,7)
 const old={...regular(c),mock_papers:undefined}
 assert.equal(regular(old),old)
})
test('拒绝缺题、跨卷重复、总分不符、来源不明和漏挂',()=>{
 for(const change of [
  (p)=>p.total++,
  (p)=>p.questions[0].quiz_id='missing',
  (p)=>p.questions[0].quiz_id=p.questions[1].quiz_id,
  (p,c)=>c.quiz_items.at(-1).source_ref='原题',
  (p,c)=>c.quiz_items.at(-1).options=['A','B'],
  (p)=>p.total-=p.questions.pop().points]){
    const c=load()
    change(c.mock_papers[0],c)
    assert.throws(()=>examIds(c))
 }
})
test('整卷交卷只判选择题',()=>{
 const q={q_type:'mcq_multi',answer:['A','C']}
 assert.equal(mark(q,['C','A']),true)
 assert.equal(mark(q,['A']),false)
 assert.equal(mark(q,[]),null)
 assert.equal(mark({q_type:'calculation'},'6'),null)
})
test('模拟卷批量收藏保留备注和考前状态，进度合并后仍可在错题本访问',()=>{
 const p={schema_version:1,course_id:'demo',device_id:'a',template_mastery:{},attempts:[],sprint_pool:{}}
 const r=structuredClone(p);r.device_id='b'
 p.sprint_pool['mock-a1']={updated_at:2,note:'旧备注',in_pool:true,peak:true}
 p.sprint_pool['mock-a3']={updated_at:3,note:'本题备注',in_pool:false}
 collect(p,['mock-a1','mock-a3','mock-a3'],4)
 const merged=mergeProgress(p,r)
 assert.equal(merged.sprint_pool['mock-a3'].note,'本题备注')
 const {pool,selected}=sprintPlan(load(),merged)
 assert.equal(pool.length,2)
 assert.deepEqual(selected.map(x=>x.id),['mock-a1'])
})
