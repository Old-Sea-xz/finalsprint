import test from 'node:test'
import assert from 'node:assert/strict'
import {examCount,sprintPlan,orderedCards,selfTest,courseFeatures} from '../src/sprint.js'

test('同场重复与教师说明不增加历史频次',()=>{
  const item={teacher_focus:{quote:'重点'},exam_refs:[{exam_id:'A',source:'卷1'},{exam_id:' a ',source:'卷2'}]}
  assert.equal(examCount(item),1)
  item.exam_refs.push({exam_id:'B',source:'卷3'})
  assert.equal(examCount(item),2)
  assert.equal(examCount({priority:'high'}),0)
})

test('收藏按考纲排序，关联题只出现一次，模板图钉不等于收藏',()=>{
  const card=(id,node_id,track='memory')=>({id,node_id,track})
  const c={outline_nodes:[{id:'b',order:2,parent_id:null},{id:'a',order:1,parent_id:null}],
    concept_cards:['b','a'].map(id=>({...card(id,id),recall:['定义'],check_ids:{判断:'test-'+id},lesson:{quiz_ids:['m'],goals:[{action:'判断',check:'哪一项？',answer:'甲'}]}})),
    contrast_matrices:[],derivation_chains:['t','u','v'].map(id=>card(id,'a','compute')),
    quiz_items:[card('m','a'),{...card('q','a','compute'),linked_template_id:'u'}]}
  const progress={sprint_pool:Object.fromEntries(['b','m','a','q','v','test-b','test-a'].map(id=>[id,{in_pool:true}])),template_mastery:{t:{pinned:true}}}
  const plan=sprintPlan(c,progress)
  assert.deepEqual(plan.memory.map(x=>x.id),['b','a'])
  assert.deepEqual(plan.selected,[])
  progress.sprint_pool.q.peak=true
  progress.sprint_pool.m.peak=true
  assert.deepEqual(sprintPlan(c,progress).selected.map(q=>q.id),['m','q'])
  assert.deepEqual(plan.pool.map(q=>q.id),['test-a','m','q','test-b'])
  assert.deepEqual(plan.legacy.map(c=>c.id),['v'])
  assert.equal(plan.pool.length,4)
  progress.sprint_pool.b.in_pool=false
  assert.equal(sprintPlan(c,progress).memory.length,1)
})

test('跨类型按前置排列，旧包保留原顺序',()=>{
  const make=(id,position,requires=[])=>({id,track:'memory',node_id:'n',sequence:{position,requires}})
  const c={outline_nodes:[{id:'n',order:1,parent_id:null}],quiz_items:[],
    concept_cards:[make('application',3,['method'])],contrast_matrices:[make('terms',1)],
    derivation_chains:[make('method',2,['terms'])]}
  const progress={sprint_pool:Object.fromEntries(['terms','application','method'].map(k=>[k,{in_pool:true}]))}
  assert.deepEqual(sprintPlan(c,progress).legacy.map(x=>x.id),['terms','method','application'])
  c.contrast_matrices[0].sequence.requires=['application']
  assert.throws(()=>orderedCards(c))
  for(const g of [c.concept_cards,c.contrast_matrices,c.derivation_chains]) delete g[0].sequence
  assert.deepEqual(orderedCards(c).map(x=>x.id),['application','terms','method'])
})

test('仅按课程包和材料显示功能，忽略遗留偏好，自测 ID 不受顺序影响',()=>{
 const point={id:'a',node_id:'n',track:'memory',definition:'教材',recall:['教材'],lesson:{goals:[{action:'甲'},{action:'乙'}]}}
 const c={concept_cards:[point],contrast_matrices:[],derivation_chains:[],quiz_items:[]}
 const m={player:{compute:true,flashcards:false,favorites:true}}
 const current=courseFeatures(c,m,{flashcards:true,favorites:false})
 assert.equal(current.compute,false)
 assert.equal(current.favorites,true)
 assert.equal(current.flashcards,false)
 assert.equal(courseFeatures(c,m).flashcards,false)
 const id=selfTest(point,point.lesson.goals[0]).id
 point.lesson.goals.reverse()
 assert.equal(selfTest(point,point.lesson.goals[1]).id,id)
})
