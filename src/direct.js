import {registerPlugin} from '@capacitor/core'
import {db,getSetting,setSetting,getProgress} from './store.js'
import {mergeIntoCourse,mergeProgress,validateProgress} from './progress.js'
import {exportCourse,compareVersion} from './transfer.js'
import {hash,hex,utf,random,encode,privateIP} from './lan.js'

const native=registerPlugin('DirectLink')
const savedKey='direct-pair-v1', block=384*1024, max=128*1024*1024
const parse=JSON.parse,stringify=JSON.stringify
function from64(s){
 const raw=atob(s),data=new Uint8Array(raw.length)
 for(let i=0;i<raw.length;i++)data[i]=raw.charCodeAt(i)
 return data
}
const digest=async b=>hex(await crypto.subtle.digest('SHA-256',b))
const local=ip=>typeof ip==='string'&&privateIP(ip)&&ip!=='127.0.0.1'
const validId=id=>typeof id==='string'&&/^[\w][\w.:-]{0,199}$/.test(id)
const check=(ok,msg='连接信息无效。')=>{if(!ok)throw Error(msg)}
const callbacks=new Set()
let state={},current,app,ready,serial=0
export const snapshot=()=>state
export function subscribe(f){callbacks.add(f);return ()=>callbacks.delete(f)}
function show(s,next){
 if(current!==s)return
 state={...state,...next}
 callbacks.forEach(fn=>fn())
}
function active(s){check(current===s&&!s.ctrl.signal.aborted,'连接已结束。')}
function replace(s){
 if(current){current.ctrl.abort();clearTimeout(current.timer)}
 current=s;state={};show(s,{})
}
export async function forget(){
 serial++
 replace(null)
 await db.settings.delete(savedKey)
 if(app.phone)await native.end().catch(()=>{})
}
export function cancelPending(){
 serial++
 if(current&&!current.saved){replace(null);if(app.phone)native.end().catch(()=>{});resume()}
}
async function create(config){
 const {secret,id}=config
 check(/^[a-f0-9]{64}$/.test(secret)&&validId(id))
 const key=await crypto.subtle.importKey('raw',await hash('direct:'+secret),'AES-GCM',false,['encrypt','decrypt'])
 const name='fs-'+hex(await hash('name:'+secret)).slice(0,20)
 return {...config,name,key,ctrl:new AbortController(),seen:new Map(),parts:[]}
}
async function seal(s,tag,value){
 const iv=random(12),plain=utf(stringify(value))
 check(plain.length<6250000,'进度过大，请改用进度文件。')
 const bytes=new Uint8Array(await crypto.subtle.encrypt({name:'AES-GCM',iv,additionalData:utf(tag)},s.key,plain))
 return encode(iv)+encode(bytes)
}
async function open(s,tag,text){
 check(typeof text==='string'&&text.length<=8388608)
 const bytes=await crypto.subtle.decrypt({name:'AES-GCM',iv:from64(text.slice(0,16)),additionalData:utf(tag)},s.key,from64(text.slice(16)))
 return parse(new TextDecoder().decode(bytes))
}
async function save(s){
 active(s)
 if(!s.saved||s.savedIP!==s.ip){
  await setSetting(savedKey,{secret:s.secret,id:s.id,ip:s.ip,phone:app.phone})
  s.saved=true;s.savedIP=s.ip
  show(s,{title:(await db.manifests.get(s.id))?.title})
 }
}
function connected(s){
 show(s,{code:'',linked:true,pending:false,failed:false,status:'本课进度已同步 · '+new Date().toLocaleTimeString('zh-CN',{hour:'2-digit',minute:'2-digit'})})
}
async function merge(s,remote){
 active(s)
 validateProgress(remote,s.id)
 const prev=await getProgress(s.id)
 const merged={...mergeProgress(prev,remote),device_id:prev.device_id}
 if(stringify(merged)===stringify(prev))return prev
 active(s)
 const result=await mergeIntoCourse(remote,s.id,true)
 app.onMerged(result)
 return result
}
function later(s,fn,ms){
 clearTimeout(s.timer)
 if(current===s)s.timer=setTimeout(()=>{if(current===s)fn(s)},ms)
}
function expired(s){
 if(!s.saved&&Date.now()>s.until){
  s.ctrl.abort();s.parts=[];s.zip=null
  show(s,{pending:false,failed:true,code:'',status:'扫码已过期，请重新生成二维码。'})
  if(app.phone)native.end().catch(()=>{})
  return true
 }
 return false
}
async function rpc(s,body){
 const nonce=hex(random(16)),req=await seal(s,'request',{...body,nonce,at:Date.now(),id:s.id})
 active(s)
 const host=s.manual||(!s.tryName&&local(s.ip)?s.ip:s.name+'.local')
 const abort=new AbortController()
 const cancel=()=>abort.abort(),timer=setTimeout(cancel,body.type==='finish'?37000:8000)
 s.ctrl.signal.addEventListener('abort',cancel,{once:true})
 try{
  const r=await fetch('http://'+host+':47835/direct',{method:'POST',body:req,credentials:'omit',cache:'no-store',redirect:'error',signal:abort.signal})
  check(r.ok&&Number(r.headers.get('Content-Length'))<=8388608)
  const reply=await open(s,'reply:'+nonce,await r.text())
  active(s)
  if(local(reply.ip))s.ip=reply.ip
  s.manual=''
  s.tryName=false
  if(reply.error)throw Object.assign(Error(reply.error),{peer:true})
  return reply
 }finally{clearTimeout(timer);s.ctrl.signal.removeEventListener('abort',cancel)}
}
async function desktop(s){
 if(s.busy||s.ctrl.signal.aborted||expired(s))return
 s.busy=true
 let delay=5000
 try{
  if(!await db.manifests.get(s.id)){if(current===s)await forget();return}
  if(s.zip){
   const hello=await rpc(s,{type:'offer',...s.meta})
   show(s,{code:'',failed:false,status:'手机已连接，正在传输…'})
   if(!hello.complete){
    let n=hello.next
    check(Number.isInteger(n)&&n>=0&&n<Math.ceil(max/block)+1)
    while(n*block<s.zip.length){
     await rpc(s,{type:'part',n,chunk:encode(s.zip.subarray(n*block,(n+1)*block))})
     show(s,{status:'发送课程 '+Math.min(100,Math.floor(++n*block*100/s.zip.length))+'%'})
    }
    show(s,{status:'手机正在验证课程…'})
    await rpc(s,{type:'finish'})
   }
   s.zip=null
  }
  const p=await getProgress(s.id)
  const reply=await rpc(s,{type:'progress',p})
  await merge(s,reply.p)
  await save(s);connected(s)
 }catch(e){
  if(current!==s||s.ctrl.signal.aborted)return
  if(e.peer){
   s.zip=null;show(s,{failed:true,pending:false,status:e.message,code:''});return
  }
  s.tryName=!s.tryName
  delay=s.saved?6000:1800
  show(s,{failed:true,status:s.saved?'暂未连上，请保持手机应用在前台。':'等待手机连接，请允许浏览器访问本地网络。'})
 }finally{s.busy=false}
 later(s,desktop,delay)
}
export function useAddress(value){
 const s=current
 check(s&&local(value),'请输入手机显示的局域网 IPv4 地址。')
 s.manual=value;s.ip=value;show(s,{status:'正在连接手机…'})
 if(!s.busy)later(s,desktop,0)
}
export async function sendCurrent(m,renew=false){
 const turn=++serial
 const old=await getSetting(savedKey)
 const reuse=!renew&&old&&!old.phone&&old.id===m.course_id
 const s=await create(reuse?old:{id:m.course_id,secret:hex(random(32))})
 if(turn!==serial)return
 replace(s)
 show(s,{id:s.id,pending:true,title:m.title,status:'正在准备课程…'})
 try{
  const {zip,m:manifest}=await exportCourse(m,s.ctrl.signal)
  s.zip=zip
  s.meta={version:manifest.version,length:zip.length,sha:await digest(zip),files:await digest(utf(stringify(manifest.files)))}
  active(s)
  s.until=Date.now()+600000
  const code=reuse?'':'FS3:'+s.secret+':'+s.until+':'+s.id
  show(s,{code,status:reuse?'正在连接已配对手机…':'用手机「课程与同步」扫码，保持两端打开。'})
  desktop(s)
 }catch(e){show(s,{failed:true,pending:false,status:e.message})}
}
async function offer(s,q){
 check(Number.isSafeInteger(q.length)&&q.length>0&&q.length<=max&&/^[a-f0-9]{64}$/.test(q.sha)&&/^[a-f0-9]{64}$/.test(q.files))
 const prior=await db.manifests.get(s.id)
 if(prior){
  check(compareVersion(q.version,prior.version)>=0,'手机课程版本更高，已保留原课程。')
  if(prior.version===q.version&&await digest(utf(stringify(prior.files)))===q.files){
   s.imported=true;s.parts=[]
   return {complete:true}
  }
 }
 if(s.sha!==q.sha){
  if(prior&&!window.confirm('更新《'+prior.title+'》到 v'+q.version+'？将保留相同题号的进度。'))throw Error('已取消课程更新。')
  s.prior=prior;s.sha=q.sha;s.length=q.length;s.version=q.version;s.parts=[];s.imported=false
 }
 return {next:s.parts.length}
}
async function receive(s,q){
 active(s)
 check(q.id===s.id&&Number.isSafeInteger(q.at)&&Math.abs(q.at-Date.now())<120000,'请检查设备时间和课程编号。')
 if(q.type==='offer')return offer(s,q)
 if(q.type==='part'){
  check(s.sha&&q.n===s.parts.length&&q.n*block<s.length&&typeof q.chunk==='string'&&q.chunk.length<=block*4/3)
  const piece=from64(q.chunk)
  check(piece.length===Math.min(block,s.length-q.n*block))
  s.parts.push(piece)
  show(s,{failed:false,status:'接收课程 '+Math.min(100,Math.floor(s.parts.length*block*100/s.length))+'%'})
  return {}
 }
 if(q.type==='finish'){
  check(s.sha&&s.parts.length===Math.ceil(s.length/block))
  const file=new File(s.parts,'direct.frev')
  check(await digest(await file.arrayBuffer())===s.sha,'课程校验失败，已保留原课程。')
  active(s)
  show(s,{status:'正在验证课程…'})
  const ok=await app.importFile(file,(m,before)=>{
   active(s)
   check(m.course_id===s.id&&m.version===s.version&&stringify(before)===stringify(s.prior),'课程已变化，请重新发送。')
  })
  check(ok===true,'手机导入失败，请检查课程。')
  s.parts=[];s.sha=null;s.imported=true
  return {}
 }
 check(q.type==='progress'&&(s.saved||s.imported)&&await db.manifests.get(s.id),'请先传入本课。')
 const p=await merge(s,q.p)
 await save(s);connected(s)
 return {p}
}
async function handle(event){
 const s=current
 let body=''
 try{
  if(!s||s.ctrl.signal.aborted||expired(s))return
  const q=await open(s,'request',event.body)
  const now=Date.now()
  for(const [key,at] of s.seen)if(now-at>245000)s.seen.delete(key)
  check(/^[a-f0-9]{32}$/.test(q.nonce)&&!s.seen.has(q.nonce)&&s.seen.size<4096)
  s.seen.set(q.nonce,now)
  let result
  try{result=await receive(s,q)}catch(e){result={error:e.message};show(s,{status:e.message,failed:true})}
  body=await seal(s,'reply:'+q.nonce,{...result,ip:s.ip})
 }catch{}finally{await native.respond({id:event.id,body}).catch(()=>{})}
}
async function phone(s){
 if(s.ctrl.signal.aborted||expired(s))return
 if(!document.hidden){
  try{
   const r=await native.start({name:s.name})
   check(local(r.ip))
   s.ip=r.ip;show(s,{ip:r.ip})
  }catch(e){show(s,{failed:true,status:e.message})}
 }
 later(s,phone,12000)
}
export async function scanDirect(ticket){
 check(app.phone,'请使用新版期末速通 APK 扫码。')
 const match=/^FS3:([a-f0-9]{64}):(\d{13}):([\w.:-]+)$/.exec(ticket.trim())
 check(match&&Number(match[2])>Date.now()&&Number(match[2])<=Date.now()+720000,'课程码已过期或无效。')
 await ready
 const s=await create({secret:match[1],until:Number(match[2]),id:match[3]})
 serial++;replace(s)
 show(s,{id:s.id,pending:true,status:'等待电脑发送课程…'})
 await phone(s)
}
async function resume(){
 const turn=++serial
 const link=await getSetting(savedKey)
 if(!link||link.phone!==app.phone)return
 const manifest=await db.manifests.get(link.id)
 if(!manifest)return
 const s=await create({...link,saved:true,savedIP:link.ip})
 if(turn!==serial)return
 replace(s)
 show(s,{id:s.id,title:manifest.title,linked:true,status:'等待另一台设备…'})
 if(app.phone)phone(s);else desktop(s)
}
export function startDirect(options){
 app=options
 const wake=()=>{
  if(current&&!document.hidden)later(current,app.phone?phone:desktop,0)
 }
 ready=(async()=>{
  if(app.phone){
   await native.addListener('message',handle)
   await native.addListener('wake',wake)
  }
  document.addEventListener('visibilitychange',wake)
  window.addEventListener('online',wake)
  await resume()
 })()
 ready.catch(()=>{})
}
