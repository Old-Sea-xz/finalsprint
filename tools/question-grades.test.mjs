import 'fake-indexeddb/auto'
import {test} from 'node:test'
import assert from 'node:assert/strict'
import {mergeProgress, validateProgress} from '../src/progress.js'

const progress = device_id => ({
  schema_version: 1, course_id: 'demo', device_id,
  sprint_pool: {}, template_mastery: {}, attempts: []
})

test('同名题目、旧版带前缀的闪卡分别同步，保留未评级题和旧记录', () => {
  const desktop = progress('desktop')
  const phone = progress('phone')
  desktop.grades = {'q:q-sjf': {level:'高', updated_at:8}, 'q-sjf': {level:'低', updated_at:3}}
  phone.question_grades = {'q-sjf': {level:'中', updated_at:5}}
  const before = structuredClone([desktop,phone])
  const merged = mergeProgress(desktop,phone)
  assert.deepEqual(merged.grades, desktop.grades)
  assert.deepEqual(merged.question_grades, phone.question_grades)
  assert.deepEqual(mergeProgress(phone,desktop), merged)
  assert.deepEqual([desktop,phone], before)
  assert.ok(!('question_grades' in mergeProgress(desktop,desktop)))
})

test('撤销熟练度不被旧端或同一时间的评级覆盖，之后可以重新标记', () => {
  const a=progress('desktop'), b=progress('phone')
  a.question_grades={q:{level:'高',updated_at:10},other:{level:'低',updated_at:5}}
  b.question_grades={q:{level:'中',updated_at:10,cleared:true}}
  const cleared=mergeProgress(a,b)
  assert.deepEqual(cleared.question_grades.q,b.question_grades.q)
  assert.deepEqual(cleared.question_grades.other,a.question_grades.other)
  assert.deepEqual(mergeProgress(cleared,a),cleared)
  assert.deepEqual(mergeProgress(b,a),cleared)
  a.question_grades.q.updated_at=11
  assert.deepEqual(mergeProgress(cleared,a).question_grades.q,a.question_grades.q)
})

test('进度文件拒绝非法熟练度、清除标志和时间', () => {
  for(const invalid of [{level:'熟悉'},{updated_at:-1},{cleared:'false'}]){
    const p=progress('phone')
    p.question_grades={q:{level:'中',updated_at:1,...invalid}}
    assert.throws(()=>validateProgress(p,'demo'))
  }
})
