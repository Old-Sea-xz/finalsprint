import {test} from 'node:test'
import assert from 'node:assert/strict'
import {drawingTask,timelines,isPaper} from '../src/diagramRules.js'
test('题图与卷页使用不同入口',()=>{
 assert(isPaper({caption:'试卷原图 1',path:'assets/page.png'}))
 assert(!isPaper({caption:'原题资源分配图',path:'assets/graph.png'}))
})
test('连续时间片保留边界，不给不完整路径补数',()=>{
 const item={stem:'画出甘特图',explanation:'RR：P1[0–2]、P2[2–4]、P2[4–5]。'}
 assert.equal(timelines(item)[0].parts.length,3)
 assert.equal(timelines({...item,explanation:'甲 0–2，乙 4–5。'}).length,0)
 assert.equal(timelines({...item,solution_images:[{}]}).length,0)
 assert.equal(drawingTask({stem:'界面线程画进度条，存在哪些竞争？'}),false)
 assert.equal(drawingTask({...item,drawing:false}),false)
})
test('时间轴兼容起止在前或在后',()=>{
 for(const explanation of ['甲 0–1，乙 1–5。','时间轴为 0～1 甲、1～5 乙（3 分）。']){
   assert.deepEqual(timelines({stem:'列出时间轴',explanation})[0].parts.map(p=>p.to),[1,5])
 }
})
