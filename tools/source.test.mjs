import test from 'node:test'
import assert from 'node:assert/strict'
import {source,caption} from '../src/sourceLabel.js'
import {compareVersion} from '../src/transfer.js'

test('试卷图片来源可读，保留推算与缺答状态',()=>{
 const raw='ab'.repeat(16)+'.JPG'
 const q={stem:'能否执行？',q_type:'mcq_single',source_ref:raw+' P1（旧库推算参考）',legacy:{year:2022,question_number:2,type:'true_false'},answer:'A'}
 assert.equal(caption(raw,1),'试卷原图 2')
 assert.equal(source(q),'2022 年试卷 第 2 题（推算答案，供参考）')
 assert.match(source({...q,answer:null}),/缺参考答案/)
 assert.equal(caption('有效页表项',0),'有效页表项')
})
test('扫码更新按数字比较版本，不能用旧包覆盖高版本',()=>{
 assert(compareVersion('1.10.0','1.4.0')>0)
 assert(compareVersion('1.0.9','1.1.0')<0)
 assert.equal(compareVersion('1.1','1.1.0'),0)
 assert.throws(()=>compareVersion('unknown','1.0.0'))
})
