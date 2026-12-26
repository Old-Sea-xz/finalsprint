import React,{useEffect,useRef,useState} from 'react'
import {DirectStatus} from './DirectPanel'
import {scanDirect} from './direct'
import QRCode from 'qrcode' // soldair/node-qrcode 1.5.4 (MIT)
import {readTicket,shareCourse} from './transfer'
import PairScan from './PairScan'
import {isAndroid} from './native'

export function phoneClient(){
 return !window.finalSprintHost&&(isAndroid()||/Android|iPhone|iPad|iPod|HarmonyOS/i.test(navigator.userAgent)||(navigator.platform==='MacIntel'&&navigator.maxTouchPoints>1))
}

function message(err){return err.name==='OperationError'?'课程校验失败，已保留原课程。':err.message}
export function SendCourse({manifest,config,host}){
 const [address,pick]=useState(host?.ips[0]||'')
 const started=useRef(false)
 useEffect(()=>{
  if(host?.ips.length===1&&!started.current){started.current=true;start()}
 },[])
 const [share,setShare]=useState(null),[status,setStatus]=useState('')
 const task=useRef()
 function stop(){task.current?.abort();task.current=null;setShare(null);setStatus('')}
 useEffect(()=>()=>task.current?.abort(),[])
 async function start(){
  const ctrl=task.current=new AbortController()
  setStatus('正在准备课程…')
  const report=t=>{if(!ctrl.signal.aborted)setStatus(t)}
  try{
   const ticket=await shareCourse(manifest,host?{ip:"127.0.0.1",code:host.code,address}:config,ctrl.signal,report)
   const src=await QRCode.toDataURL(ticket,{width:220})
   if(ctrl.signal.aborted)return
   setShare({src,ticket});setStatus('')
   const timer=setTimeout(()=>{stop();setStatus('课程码已过期，请重新生成。')},9*60*1000)
   ctrl.signal.addEventListener('abort',()=>clearTimeout(timer),{once:true})
  }catch(e){if(!ctrl.signal.aborted){stop();setStatus(message(e))}}
 }
 if(host&&!host.ips.length)return <p>请连接电脑和手机所在的局域网，再重新打开 EXE。</p>
 return <section className="sync-section"><h3>发送当前课程到手机</h3>
  {host?.ips.length>1&&<label>选择与手机同网的电脑地址 <select disabled={!!task.current} value={address} onChange={e=>pick(e.target.value)}>{host.ips.map(ip=><option key={ip}>{ip}</option>)}</select></label>}
  <p>仅分享课程内容，不含个人进度。手机进入「课程与同步」扫码接收。</p>
  {share&&<div style={{textAlign:'center'}}><img alt="课程二维码" width="220" src={share.src}/><p>仅供本人使用，最多 10 分钟有效。关闭此面板即结束分享。</p><button onClick={async()=>{try{await navigator.clipboard.writeText(share.ticket);setStatus('课程码已复制')}catch{setStatus(share.ticket)}}}>复制课程码</button></div>}
  {status&&<p style={{overflowWrap:'anywhere'}} role="status">{status}</p>}
  <div className="sync-actions">{task.current?<button onClick={stop}>结束分享</button>:<button onClick={start}>生成课程二维码</button>}</div>
 </section>
}

export function ReceiveCourse({onFile,busy}){
 const [scan,setScan]=useState(false),[ticket,setTicket]=useState(''),[info,show]=useState(null),[status,say]=useState('')
 const task=useRef()
 useEffect(()=>()=>task.current?.abort(),[])
 function reset(){task.current?.abort();task.current=null;show(null);setScan(false);setTicket('');say('')}
 async function check(text){
  reset()
  const ctrl=task.current=new AbortController()
  say('正在获取课程信息…')
  try{
   if(text.trim().startsWith('FS3:')){await scanDirect(text);task.current=null;say('');return}
   const data=await readTicket(text)
   if(!ctrl.signal.aborted){task.current=null;show(data);say('')}
  }catch(e){if(!ctrl.signal.aborted){task.current=null;say(message(e))}}
 }
 async function load(){
  const ctrl=task.current=new AbortController()
  try{
   say('准备接收…')
   const file=await info.download(ctrl.signal,t=>{if(!ctrl.signal.aborted)say(t)})
   say('正在验证课程…')
   await onFile(file,info.guard)
   reset()
  }catch(e){if(!ctrl.signal.aborted){reset();say(message(e))}}
 }
 return <section className="sync-section">
  <p>只扫自己的电脑。接收课程后自动同步本课进度，替换上一次直连。</p>
  {info?<><h3>{info.title}</h3><p>来自电脑 {info.ip}</p><p>{info.previous?'本机 v'+info.previous.version+' · '+info.previous.counts.quizzes+' 题 → ':'新增课程 '}v{info.version} · {info.count} 题</p>
   <p>{info.order===0?'同版本将覆盖现有内容。':''}保留相同题号的作答记录、备注和收藏。只接收可信电脑的课程。</p>
   {!task.current&&<button className="primary" onClick={load}>{info.previous?'确认更新':'确认导入'}</button>}</>:!task.current&&<>
   <button disabled={busy} className="primary" onClick={()=>{reset();setScan(true)}}>扫码接收课程</button>
   {scan?<PairScan course onDone={v=>{if(v.error){reset();say(v.error)}else check(v.ticket)}}/>:<div className="sync-actions"><input aria-label="课程码" type="password" autoComplete="off" style={{maxWidth:'60%',minWidth:0}} value={ticket} placeholder="或粘贴课程码" onChange={e=>setTicket(e.target.value)}/><button disabled={busy||!ticket} onClick={()=>check(ticket)}>读取课程</button></div>}
  </>}
  {(scan||info||task.current)&&<button disabled={busy} onClick={reset}>取消</button>}
  {status&&<p role="status">{status}</p>}
  <DirectStatus/>
 </section>
}
