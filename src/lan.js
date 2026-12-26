import {getProgress,db} from './store.js'
import {mergeIntoCourse,mergeProgress,validateProgress} from './progress.js'
import {registerPlugin,Capacitor} from '@capacitor/core'

const native=registerPlugin('SprintFiles')
const utf=s=>new TextEncoder().encode(s)
const bytes=b=>new Uint8Array(b)
const hex=b=>Array.from(bytes(b),v=>v.toString(16).padStart(2,'0')).join('')
const hash=async s=>bytes(await crypto.subtle.digest('SHA-256',utf(s)))
const random=n=>crypto.getRandomValues(new Uint8Array(n))
function encode(a){
 let s=''
 for(let i=0;i<a.length;i+=16384)s+=String.fromCharCode(...a.subarray(i,i+16384))
 return btoa(s)
}
export function privateIP(ip){
 if(!/^(0|[1-9]\d{0,2})(\.(0|[1-9]\d{0,2})){3}$/.test(ip))return false
 const [a,b,...rest]=ip.split('.').map(Number)
 return [a,b,...rest].every(v=>v<256)&&(ip==='127.0.0.1'||a===10||a===192&&b===168||a===172&&b>=16&&b<=31)
}
export async function localPairing(host,address,code){
 const key=host?.code||code
 if(!host&&!/^[a-f0-9]{32}$/.test(key))throw Error('请粘贴电脑同步窗口中的配对码。')
 const auth=await crypto.subtle.importKey('raw',await hash('auth:'+key),{name:'HMAC',hash:'SHA-256'},false,['sign'])
 const call=channel('127.0.0.1','0'.repeat(64),async s=>hex(await crypto.subtle.sign('HMAC',auth,utf(s))),!!host)
 const [,value]=await call(host?-6:-7,host?address:'')
 if(host){
  if(value==='different')throw Error('同步已在另一网络开启，请选用同步窗口中的地址。')
  if(!/^[a-f0-9]{32}$/.test(value))throw Error('无法开启同步，请检查电脑网络或重启期末速通。')
  code=value
 }else address=value
 if(!privateIP(address)||address==='127.0.0.1')throw Error('请在电脑同步窗口选择与手机同网的地址，再开启同步。')
 return {address,code}
}
async function send(ip,body,temporary=false,small=false){
 if(body.length>8388608)throw Error('进度超过局域网传输限制，请改用进度文件。')
 try{
  if(Capacitor.isNativePlatform()){
   const {encoded}=await native.lan({ip,body,temporary,small})
   return atob(encoded.replaceAll('-','+').replaceAll('_','/'))
  }
  const abort=new AbortController(),timer=setTimeout(()=>abort.abort(),10000)
  try{
   const r=await fetch('http://'+ip+(temporary?':47832/sync':':47831/sync'),{method:'POST',body,credentials:'omit',cache:'no-store',redirect:'error',signal:abort.signal})
   if(r.status===403)return 'denied'
   if(!r.ok||Number(r.headers.get('Content-Length'))>8389000)throw Error()
   return await r.text()
  }finally{clearTimeout(timer)}
 }catch{throw Object.assign(Error('未连上电脑。请检查同步窗口、地址、同一局域网及防火墙。'),{offline:true})}
}
export async function syncLAN(id,{ip,code}){
 if(!privateIP(ip)||(Capacitor.isNativePlatform()&&ip==='127.0.0.1')||!/^([0-9a-f]{32})$/.test(code))throw Error('请填写电脑的局域网 IPv4 地址和 32 位配对码。')
 if(!await db.manifests.get(id))throw Error('请先导入同一课程包。')
 const key=await crypto.subtle.importKey('raw',await hash('data:'+code),'AES-GCM',false,['encrypt','decrypt'])
 const auth=await crypto.subtle.importKey('raw',await hash('auth:'+code),{name:'HMAC',hash:'SHA-256'},false,['sign'])
 const sign=async s=>hex(await crypto.subtle.sign('HMAC',auth,utf(s)))
 const topic=await sign('course:'+id)
 const cipher=(iv,v)=>({name:'AES-GCM',iv,additionalData:utf(topic+':'+v)})
 const request=channel(ip,topic,sign)
 for(let i=0;i<4;i++){
  const [version,data]=await request(-1)
  let progress=await getProgress(id)
  if(version){
   const packed=Uint8Array.from(atob(data),c=>c.charCodeAt(0))
   const plain=await crypto.subtle.decrypt(cipher(packed.slice(0,12),version),key,packed.slice(12))
   const remote=validateProgress(JSON.parse(new TextDecoder().decode(plain)),id)
   progress=await mergeIntoCourse(remote,id)
   const canonical=mergeProgress(remote,remote)
   if(JSON.stringify({...mergeProgress(progress,progress),device_id:canonical.device_id})===JSON.stringify(canonical))return {progress}
  }
  const iv=random(12),encrypted=bytes(await crypto.subtle.encrypt(cipher(iv,version+1),key,utf(JSON.stringify(progress))))
  const packed=new Uint8Array(12+encrypted.length)
  packed.set(iv);packed.set(encrypted,12)
  const [next]=await request(version,encode(packed))
  if(next===version+1)return {progress:await getProgress(id)}
 }
 throw Error('另一台设备正在写入，请稍后重试。')
}
let lastSearch=0
export async function locateHost(code){
 if(!Capacitor.isNativePlatform()||document.hidden||Date.now()-lastSearch<30000)return
 lastSearch=Date.now()
 const nonce=hex(random(16))
 const auth=await crypto.subtle.importKey('raw',await hash('auth:'+code),{name:'HMAC',hash:'SHA-256'},false,['sign'])
 const sign=async s=>hex(await crypto.subtle.sign('HMAC',auth,utf(s)))
 const challenge='FS1:'+nonce+':'+await sign('discover:'+nonce)
 const {replies}=await native.discover({challenge})
 for(const {ip,proof} of replies)
  if(privateIP(ip)&&ip!=='127.0.0.1'&&proof===await sign('host:FS1:'+nonce+':'+ip))return ip
}

function channel(ip,topic,sign,temporary=false){
 return async function request(version,payload=''){
  const nonce=hex(random(16)),msg=[Date.now(),nonce,topic,version,payload].join('\n')
  const response=await send(ip,await sign('request:'+msg)+'\n'+msg,temporary)
  if(response==='denied')throw Error('配对失败。请检查配对码和两台设备的系统时间。')
  const [signature,v,data='']=response.split('\n')
  if(signature!==await sign('reply:'+nonce+':'+v+':'+data)||!Number.isSafeInteger(+v))throw Error('电脑响应校验失败，已保留本机进度。')
  return [+v,data]
 }
}
export {send,channel,hex,encode,random,hash,utf,bytes}
