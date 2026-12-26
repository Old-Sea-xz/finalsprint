import test from 'node:test'
import assert from 'node:assert/strict'
import {questionKind} from '../src/methods.js'
import {source,caption,questionImage} from '../src/sourceLabel.js'
import {compareVersion} from '../src/transfer.js'

test('试卷图片来源可读，保留推算与缺答状态',()=>{
 const raw='ab'.repeat(16)+'.JPG'
 const q={stem:'能否执行？',q_type:'mcq_single',source_ref:raw+' P1（旧库推算参考）',legacy:{year:2022,question_number:2,type:'true_false'},answer:'A'}
 assert.equal(caption(raw,1),'试卷原图 2')
 assert.equal(source(q),'2022 年试卷 第 2 题（推算答案，供参考）')
 assert.match(source({...q,answer:null}),/缺参考答案/)
 assert.equal(caption('有效页表项',0),'有效页表项')
})
test('题图在揭晓前只展示图号，不改动原图注和原图',()=>{
 const image={path:'assets/circuit.png',caption:'漏极开路，必须外接上拉电阻'}
 assert.deepEqual(questionImage(image,1),{path:image.path,caption:'题图 2'})
 assert.match(image.caption,/上拉电阻/)
})
test('来源仅保留可核对的原始出处，兼容含提示的旧标题',()=>{
 for(const prefix of ['单选题　原题 052　D*增量式搜索','单选题　原题 052','简答题　原创练习 002　结论'])
  assert.equal(source({source_ref:prefix+' · 试题 第91段 第7题'}),'试题 第91段 第7题')
})
test('考前区分判断、综合、伪代码、自测和普通单选',()=>{
 const q={stem:'请说明',q_type:'mcq_single'}
 assert.equal(questionKind({...q,source_ref:'单选题　原题 005 · 题库 第87段 判断题第2题'}),'true_false')
 assert.equal(questionKind({...q,options:['A. 错误','B. 正确']}),'true_false')
 assert.equal(questionKind({...q,options:['A. 下午','B. 上午']}),'mcq_single')
 assert.equal(questionKind({...q,q_type:'short_answer',source_ref:'简答题　原题 006 · 题库 第89段 综合问题分析题第3题'}),'analysis')
 assert.equal(questionKind({...q,q_type:'short_answer',task_kind:'pseudocode'}),'pseudocode')
 assert.equal(questionKind({...q,q_type:'self_test',task_kind:'pseudocode'}),'self_test')
})
test('扫码更新按数字比较版本，不能用旧包覆盖高版本',()=>{
 assert(compareVersion('1.10.0','1.4.0')>0)
 assert(compareVersion('1.0.9','1.1.0')<0)
 assert.equal(compareVersion('1.1','1.1.0'),0)
 assert.throws(()=>compareVersion('unknown','1.0.0'))
})
