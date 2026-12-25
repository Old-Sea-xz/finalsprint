import test from 'node:test'
import assert from 'node:assert/strict'
import {receivePart} from '../src/transfer.js'
const offline=Object.assign(Error('offline'),{offline:true})
function run(read,ctrl=new AbortController(),report=()=>{}){
 return receivePart({read},17,'10.0.0.1',ctrl.signal,report)
}
test('resume same course part with smaller window',async()=>{
 const calls=[]
 assert.equal(await run((i,ip,small)=>{calls.push([i,small]);if(!small)throw offline;return 'ok'}),'ok')
 assert.deepEqual(calls,[[17,false],[17,true]])
})
test('four reads total on sustained outage',async()=>{
 let n=0
 await assert.rejects(run(()=>{n++;throw offline}),/重新扫码/)
 assert.equal(n,4)
})
test('stop on cancellation during read or delay',async()=>{
 for(const during of [true,false]){
  let n=0
  const c=new AbortController()
  await assert.rejects(run(()=>{n++;if(during)c.abort();throw offline},c,()=>c.abort()),{name:'AbortError'})
  assert.equal(n,1)
 }
})
test('expired or invalid course never retried',async()=>{
 for(const reason of ['expired','invalid']){
  let n=0
  await assert.rejects(run(()=>{n++;throw Error(reason)}),new RegExp(reason))
  assert.equal(n,1)
 }
})
