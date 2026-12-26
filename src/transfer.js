import {zipSync} from 'fflate'
import {db} from './store.js'
import {privateIP,send,channel,hex,encode,random,hash,utf,bytes} from './lan.js'

const size=1024*1024
const digest=async data=>hex(await crypto.subtle.digest('SHA-256',data))
const pack=JSON.stringify
function describe(m){return [m.course_id,m.title,m.version,m.counts.quizzes]}
export function compareVersion(a,b){
 const parse=v=>{
  if(!/^\d+(?:\.\d+){0,3}$/.test(v)||v.split('.').some(x=>!Number.isSafeInteger(+x)))throw Error('版本号无法比较，请用文件导入。')
  return v.split('.').map(Number)
 }
 const x=parse(a),y=parse(b)
 for(let i=0;i<4;i++)if((x[i]||0)!==(y[i]||0))return (x[i]||0)-(y[i]||0)
 return 0
}
async function seal(secret,temporary=false){
 const id=hex(await hash('read:'+secret))
 const key=await crypto.subtle.importKey('raw',await hash('frev:'+secret),'AES-GCM',false,['encrypt','decrypt'])
 const settings=(iv,i)=>({name:'AES-GCM',iv,additionalData:utf(id+':'+i)})
 return {id,async encrypt(i,data){
  const iv=random(12),cipher=await crypto.subtle.encrypt(settings(iv,i),key,data)
  const output=new Uint8Array(cipher.byteLength+12);output.set(iv);output.set(bytes(cipher),12)
  return encode(output)
 },async read(i,ip,small=false){
  const result=await send(ip,id+':read:'+i,temporary,small)
  if(result==='denied')throw Error('课程码已过期或分享已结束，请让电脑重新生成。')
  if(result.length>1500000)throw Error('分块过大。')
  if(!/^[A-Za-z0-9+/]+=*$/.test(result)||result.length%4!==0)throw Error('课程分块传输不完整，请重新接收。')
  const raw=atob(result),block=new Uint8Array(raw.length)
  for(let j=0;j<raw.length;j++)block[j]=raw.charCodeAt(j)
  return bytes(await crypto.subtle.decrypt(settings(block.slice(0,12),i),key,block.slice(12)))
 }}
}
export async function exportCourse(manifest,signal){
  const id=manifest.course_id
  const [m,stored,images]=await db.transaction('r',db.manifests,db.courses,db.assets,()=>Promise.all([
   db.manifests.get(id),db.courses.get(id),db.assets.where('courseId').equals(id).toArray()
  ]))
  if(!m||pack(manifest)!==pack(m)||!stored)throw Error('课程已变化，请重新打开本课后分享。')
  const {course}=stored
  const json=utf(pack(course))
  m.files['course.json']=await digest(json)
  const files={'manifest.json':[utf(pack(m)),{level:4}],'course.json':[json,{level:4}]}

  for(const image of images){
   signal.throwIfAborted()
   files[image.path]=bytes(await image.blob.arrayBuffer())
  }
  const zip=zipSync(files,{level:0})
  if(zip.length>128*size)throw Error('分享上限为 128 MiB，请用文件传输。')
  return {zip,m}
}
export async function shareCourse(manifest,config,signal,report){
 if(config?.ip!=='127.0.0.1')throw Error('请先在本机打开 EXE，并用 127.0.0.1 配对。')
 const secret=hex(random(16)),box=await seal(secret)
 const auth=await crypto.subtle.importKey('raw',await hash('auth:'+config.code),{name:'HMAC',hash:'SHA-256'},false,['sign'])
 const request=channel(config.ip,box.id,async s=>hex(await crypto.subtle.sign('HMAC',auth,utf(s))),!!config.address)
 const [,ip]=await request(-3,config.address||"")
 const cancel=()=>request(-5).catch(()=>{})
 signal.addEventListener('abort',cancel,{once:true})
 try{
  signal.throwIfAborted()
  if(!privateIP(ip)||ip==='127.0.0.1')throw Error('请在电脑选择和手机相同的局域网地址。')
  const {zip,m}=await exportCourse(manifest,signal)
  const total=Math.ceil(zip.length/size)
  for(let i=1;i<=total;i++){
   signal.throwIfAborted()
   await request(-4,i+':'+await box.encrypt(i,zip.subarray((i-1)*size,i*size)))
   report('准备课程 '+i+' / '+total)
  }
  const info={course:describe(m),length:zip.length,sha:await digest(zip)}
  await request(-4,'0:'+await box.encrypt(0,utf(pack(info))))
  return (config.address?'FSC2:':'FSC1:')+ip+':'+secret
 }catch(e){await cancel();throw e}
}
export async function readTicket(ticket){
 const match=/^FSC[12]:([0-9.]{7,15}):([a-f0-9]{32})$/.exec(ticket.trim())
 if(!match||!privateIP(match[1])||match[1]==='127.0.0.1')throw Error('请使用电脑上生成的课程码，进度配对码不能导入课程。')
 const ip=match[1],box=await seal(match[2],ticket.trim().startsWith("FSC2:"))
 const info=JSON.parse(new TextDecoder().decode(await box.read(0,ip)))
 const {course,length,sha}=info
 if(!Array.isArray(course)||course.length!==4||!course.slice(0,3).every(x=>typeof x==='string'&&x.length&&x.length<=300)||!Number.isSafeInteger(course[3])||course[3]<0||!Number.isSafeInteger(length)||length<1||length>128*size||!(/^[a-f0-9]{64}$/).test(sha))throw Error('课程信息无效。')
 const [id,title,version,count]=course
 const previous=await db.manifests.get(id)
 const order=previous?compareVersion(version,previous.version):1
 if(order<0)throw Error('本机课程版本更高，已保留原课程。')
 return {title,version,count,previous,order,ip,
  guard(m,current){
   if(pack(describe(m))!==pack(course)||pack(current)!==pack(previous))throw Error('课程与确认时不同，请重新扫码。')
  },
  async download(signal,report){
   const total=Math.ceil(length/size),zip=new Uint8Array(length)
   for(let i=1;i<=total;i++){
    signal.throwIfAborted()
    const part=await receivePart(box,i,ip,signal,report)
    if(part.length!==Math.min(size,length-(i-1)*size))throw Error('课程分块不完整。')
    zip.set(part,(i-1)*size);report('正在接收 '+i+' / '+total)
   }
   if(await digest(zip)!==sha)throw Error('课程传输校验失败。')
   signal.throwIfAborted()
   return new File([zip],'received.frev')
  }
 }
}

// Only retry a failed transport read. Authentication and integrity failures are final.
export async function receivePart(box,index,ip,signal,report){
 for(let attempt=0;attempt<4;attempt++){
  signal.throwIfAborted()
  try{
   const part=await box.read(index,ip,attempt>0)
   signal.throwIfAborted()
   return part
  }catch(err){
   signal.throwIfAborted()
   if(!err.offline)throw err
   if(attempt===3)throw Error('课程接收中断，已保留原课程和进度。请检查同网连接后重新扫码。')
   report('连接中断，正在重试第 '+index+' 块（'+(attempt+1)+'/3）')
   await new Promise(resolve=>setTimeout(resolve,150*2**attempt))
  }
 }
}
