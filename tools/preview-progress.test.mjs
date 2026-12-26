import 'fake-indexeddb/auto'
import {test} from 'node:test'
import assert from 'node:assert/strict'
import {compatible,matchingProgress} from '../src/previewProgress.js'

const course={outline_nodes:[{id:'n',title:'章'}],concept_cards:[],contrast_matrices:[],derivation_chains:[],
  quiz_items:['甲','乙'].map((stem,i)=>({stem,id:'q'+i,node_id:'n',q_type:'short_answer'}))}
const draft={course,manifest:{course_id:'preview-0123456789abcdefabcd',title:'练习（试用·待复核）'}}
const final={course,manifest:{course_id:'official',title:'练习'}}
test('试用课可单向转正式，同名不同正式课不合并',()=>{
  assert.ok(compatible(draft,final))
  assert.ok(!compatible(final,draft))
  assert.ok(!compatible(final,{...final,manifest:{...final.manifest,course_id:'new'}}))
})
test('同名课部分重合，仅相同题号、题意及选项继承个人数据',()=>{
  const changed=structuredClone(course)
  changed.quiz_items[1].stem='丙'
  const profile={sprint_pool:{q0:{note:'保留'},q1:{note:'隔离'}},question_grades:{q1:{level:'低'}},
    peak_items:{'q:q1':{selected:true}},attempts:[{item_id:'q0'},{item_id:'q1'}]}
  for(const other of [changed,{...course,quiz_items:[course.quiz_items[0],{...course.quiz_items[1],options:['替换']}]}]){
    const result=matchingProgress(profile,course,other)
    assert.deepEqual(result.sprint_pool,{q0:{note:'保留'}})
    assert.deepEqual(result.attempts,[{item_id:'q0'}])
    assert.deepEqual(result.question_grades,{})
    assert.deepEqual(result.peak_items,{})
  }
  assert.equal(profile.attempts.length,2)
})
