import 'fake-indexeddb/auto'
import test from 'node:test'
import assert from 'node:assert/strict'
import {db,getProgress,changeProgress,deleteCourse,loadCourse} from '../src/store.js'
import {mergeProgress,mergeIntoCourse,validateProgress} from '../src/progress.js'
import {testWebDAV,syncWebDAV} from '../src/webdav.js'
import worker from '../worker/index.js'

const cfg = {proxyUrl:'https://sync.example.test',account:'demo@example.test',password:'demo'}
const blank = (course_id,device_id) => ({schema_version:1,course_id,device_id,sprint_pool:{},template_mastery:{},attempts:[]})
const att = (attempt_id, submitted_at = 1) => ({attempt_id,item_id:'q1',selected:'A',is_correct:true,submitted_at})
const remoteResponse = (p, etag) => new Response(JSON.stringify(p),{headers:etag ? {ETag:etag} : {}})

test('双向合并可交换、可重复且结合，时间相同保留移出', () => {
  const a = blank('os','A'), b = blank('os','B'), c = blank('os','C')
  a.attempts = [att('one'),att('shared')]
  b.attempts = [att('two'),{...att('shared'),selected:'B'}]
  c.attempts = [{...att('shared',2),selected:'C',is_correct:false}]
  a.sprint_pool.q = {updated_at:2, in_pool:true, note:'旧'}
  b.sprint_pool.q = {updated_at:2, in_pool:false, note:'移出'}
  c.sprint_pool.q = {updated_at:1, in_pool:true, note:'更旧'}
  a.template_mastery.t = {updated_at:1,pinned:false}
  b.template_mastery.t = {updated_at:2,pinned:true}
  const old = structuredClone(a)
  const both = mergeProgress(a,b)
  assert.deepEqual(a,old)
  assert.deepEqual(both,mergeProgress(b,a))
  assert.deepEqual(both,mergeProgress(both,both))
  assert.deepEqual(mergeProgress(both,c),mergeProgress(a,mergeProgress(b,c)))
  assert.equal(both.sprint_pool.q.in_pool,false)
  assert.equal(both.template_mastery.t.pinned,true)
  assert.deepEqual(both.attempts.map(x=>x.attempt_id),['one','shared','two'])
  assert.throws(()=>validateProgress({...a,schema_version:2}))
  assert.throws(()=>validateProgress({...a,attempts:[{...att('bad'),is_correct:'yes'}]}))
  assert.throws(()=>mergeProgress(a,blank('other','B')))
})

test('本地合并与答题并发写入，保留本机身份和两条记录', async () => {
  const id='transactions'
  await db.manifests.add({course_id:id})
  const prior=await getProgress(id)
  const r=blank(id,'another');r.attempts.push(att('remote'))
  await Promise.all([changeProgress(id,p=>p.attempts.push(att('local'))),mergeIntoCourse(r,id)])
  await mergeIntoCourse(r,id)
  const p=await getProgress(id)
  assert.equal(p.device_id,prior.device_id)
  assert.deepEqual(p.attempts.map(x=>x.attempt_id),['local','remote'])
  assert.throws(()=>mergeIntoCourse(r,'wrong'))
  await assert.rejects(mergeIntoCourse(blank('missing','dev'),'missing'))
})

test('已有文件抢写后重新拉取，合并三次修改；再次同步没有多余 PUT', async t => {
  const id='races', remote=blank(id,'phone')
  await db.manifests.add({course_id:id})
  await changeProgress(id,p=>{p.attempts.push(att('a'));p.sprint_pool.q={in_pool:true,note:'旧',updated_at:2}})
  let gets=0,puts=0,saved=remote,etag='"1"'
  t.mock.method(globalThis,'fetch',async (_url,req)=>{
    if(req.method==='GET') {gets++; return remoteResponse(saved,etag)}
    assert.equal(req.method,'PUT')
    assert.equal(req.headers['If-Match'],etag)
    puts++
    if (puts===1) {
      saved={...remote,attempts:[att('b')],sprint_pool:{q:{in_pool:false,note:'已移出',updated_at:4}}}
      await changeProgress(id,p=>p.attempts.push(att('c')))
      etag='"2"'
      return new Response(null,{status:412})
    }
    saved=JSON.parse(req.body)
    etag='"3"'
    return new Response(null,{status:204})
  })
  const result=await syncWebDAV(id,cfg)
  assert.equal(result.reason,'uploaded')
  assert.equal(gets,2)
  assert.deepEqual(saved.attempts.map(x=>x.attempt_id),['a','b','c'])
  assert.equal(saved.sprint_pool.q.in_pool,false)
  assert.equal((await syncWebDAV(id,cfg)).reason,'up-to-date')
  assert.equal(puts,2)
})

test('首次创建遇到异端先写入，保留异端作答',async t=>{
  const id='first-write'
  await db.manifests.add({course_id:id})
  await changeProgress(id,p=>p.attempts.push(att('my')))
  const remote=blank(id,'remote');remote.attempts.push(att('theirs'))
  const calls=[]
  t.mock.method(globalThis,'fetch',async(_url,req)=>{
    calls.push(req.method)
    if(req.method==='GET') return calls.length === 1 ? new Response(null,{status:404}) : remoteResponse(remote,'"created"')
    if(req.method==='MKCOL') return new Response(null,{status:405})
    if(calls.length===3) {assert.equal(req.headers['If-None-Match'],'*');return new Response(null,{status:412})}
    assert.equal(req.headers['If-Match'],'"created"')
    assert.deepEqual(JSON.parse(req.body).attempts.map(x=>x.attempt_id),['my','theirs'])
    return new Response(null,{status:204})
  })
  assert.equal((await syncWebDAV(id,cfg)).reason,'uploaded')
  assert.deepEqual(calls,['GET','MKCOL','PUT','GET','PUT'])
})

test('弱 ETag、缺 ETag 和持续争用时保留本地记录',async t=>{
  const id='conditions'
  await db.manifests.add({course_id:id})
  await changeProgress(id,p=>p.attempts.push(att('mine')))
  const other=blank(id,'remote');other.attempts.push(att('theirs'))
  let tag='W/"1"',puts=0
  t.mock.method(globalThis,'fetch',async(_url,req)=>{
    if(req.method==='GET') return remoteResponse(other,tag)
    puts++;return new Response(null,{status:412})
  })
  for(const value of ['W/"1"',null]) {
    tag=value
    assert.equal((await syncWebDAV(id,cfg)).reason,'read-only')
  }
  assert.equal(puts,0)
  tag='"strong"'
  await assert.rejects(syncWebDAV(id,cfg),/另一台设备/)
  assert.equal(puts,4)
  assert.equal((await getProgress(id)).attempts.length,2)
})

test('Worker 仅转发固定路径，保留认证、CORS、条件头并拒绝重定向',async t=>{
  const url='https://sync.example.test/dav/FinalSprint/progress_os.json'
  const auth='Basic ZGVtbzpkZW1v'
  let seen=[],status=200
  t.mock.method(globalThis,'fetch',async(target,init)=>{
    seen.push({target,init})
    return new Response('ok',{status,headers:{ETag:'"2"',Location:'https://example.test/else','Set-Cookie':'unused'}})
  })
  const invoke=(method,target=url,extra={})=>worker.fetch(new Request(target,{method,headers:{Authorization:auth,...extra}}))
  assert.equal((await invoke('OPTIONS')).status,204)
  assert.equal((await invoke('GET','https://sync.example.test/?target=https://example.test/')).status,403)
  assert.equal((await invoke('PROPFIND','https://sync.example.test/dav/',{Depth:'1'})).status,403)
  assert.equal((await invoke('GET','https://sync.example.test/dav/')).status,403)
  assert.equal((await invoke('PUT',url,{'If-Match':'W/"1"'})).status,428)
  assert.equal(seen.length,0)
  const res=await invoke('PUT',url,{'If-Match':'"1"'})
  assert.equal(res.headers.get('ETag'),'"2"')
  assert.equal(res.headers.get('Access-Control-Allow-Origin'),'*')
  assert.equal(res.headers.get('Set-Cookie'),null)
  assert.equal(seen[0].init.headers.get('Authorization'),auth)
  assert.equal(seen[0].init.headers.get('If-Match'),'"1"')
  assert.equal(seen[0].target,'https://dav.jianguoyun.com/dav/FinalSprint/progress_os.json')
  for(const [method,target] of [['PROPFIND','https://sync.example.test/dav/'],['MKCOL','https://sync.example.test/dav/FinalSprint/'],['HEAD',url]]) {
    assert.equal((await invoke(method,target)).status,200)
  }
  const previous=seen.length
  status=302
  assert.equal((await invoke('GET')).status,502)
  assert.equal(seen.length,previous+1)
  assert.equal(seen.at(-1).init.redirect,'manual')
})

test('测试连接使用按零级深度查询，不上传进度',async t=>{
  t.mock.method(globalThis,'fetch',async(url,init)=>{
    assert.equal(url,cfg.proxyUrl + '/dav/')
    assert.equal(init.method,'PROPFIND')
    assert.equal(init.headers.Depth,'0')
    return new Response('<multistatus/>',{status:207})
  })
  assert.equal(await testWebDAV(cfg),true)
})

test('删除课程仅移除该课内容，保留独立备注和收藏',async()=>{
 const id='delete-example'
 await db.manifests.put({course_id:id})
 await db.courses.put({id,course:{}})
 await db.assets.bulkPut([{courseId:id,path:'img'},{courseId:'other',path:'img'}])
 await changeProgress(id,p=>{p.sprint_pool.q={note:'备注',in_pool:false,updated_at:2}})
 await deleteCourse(id)
 assert.equal(await loadCourse(id),undefined)
 assert.equal(await db.assets.get([id,'img']),undefined)
 assert.ok(await db.assets.get(['other','img']))
 assert.equal((await getProgress(id)).sprint_pool.q.note,'备注')
})

test('熟练度可与旧进度双向合并且不改变书签',()=>{
 const a=blank('os','A'), b=blank('os','B')
 a.grades={c:{level:'低',updated_at:1}}
 b.sprint_pool.c={in_pool:true,note:'保留',updated_at:2}
 assert.deepEqual(mergeProgress(a,b).grades,a.grades)
 b.grades={c:{level:'中',updated_at:2}}
 assert.deepEqual(mergeProgress(a,b),mergeProgress(b,a))
 assert.equal(mergeProgress(a,b).grades.c.level,'中')
 assert.equal(mergeProgress(a,b).sprint_pool.c.note,'保留')
 b.grades.c.level='X'
 assert.throws(()=>validateProgress(b))
})
test('考前选题跨设备同步，退出考前仍保留错题本，移出错题本不复活',()=>{
 const a=blank('os','A'),b=blank('os','B')
 a.sprint_pool.q={in_pool:true,peak:true,note:'核对',updated_at:5}
 assert.equal(mergeProgress(a,b).sprint_pool.q.peak,true)
 b.sprint_pool.q={in_pool:true,note:'核对',updated_at:6}
 assert.equal(mergeProgress(a,b).sprint_pool.q.in_pool,true)
 assert(!mergeProgress(a,b).sprint_pool.q.peak)
 b.sprint_pool.q.in_pool=false
 assert(!mergeProgress(a,b).sprint_pool.q.in_pool)
 b.sprint_pool.q.peak=true
 assert.throws(()=>validateProgress(b))
})
