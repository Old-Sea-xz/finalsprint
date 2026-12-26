import React,{useEffect,useState,useSyncExternalStore} from 'react'
import QRCode from 'qrcode'
import {snapshot,subscribe,sendCurrent,forget,useAddress,cancelPending} from './direct'
import {isAndroid} from './native'

export function DirectStatus({id,send=false}){
 const state=useSyncExternalStore(subscribe,snapshot)
 const [ip,input]=useState(''),[error,warn]=useState(''),[image,setImage]=useState('')
 const code=state.code
 useEffect(()=>{
  let valid=true
  setImage('')
  if(code)QRCode.toDataURL(code,{width:244,errorCorrectionLevel:'M'}).then(src=>{if(valid)setImage(src)}).catch(()=>warn('生成二维码失败，请重新打开。'))
  return ()=>{valid=false}
 },[code])
 if(!state.id||id&&id!==state.id)return null
 return <div className="sync-section">
  {send&&image&&code&&<div style={{textAlign:'center'}}><img alt="课程与进度二维码" src={image} width="244" style={{maxWidth:'100%'}}/><p>仅供本人扫码，有效期 10 分钟。</p></div>}
  {!send&&state.title&&<strong>{state.title}</strong>}
  <p role="status">{state.status}</p>
  {isAndroid()&&state.ip&&<p>手机地址　{state.ip}</p>}
  {!isAndroid()&&state.failed&&<details className="sync-guide"><summary>未发现手机？输入手机地址</summary>
   <div className="sync-actions"><input aria-label="手机地址" style={{width:'60%'}} placeholder="手机显示的 IPv4" value={ip} onChange={e=>input(e.target.value)}/>
   <button onClick={()=>{try{useAddress(ip.trim());warn('')}catch(e){warn(e.message)}}}>连接</button></div>
  </details>}
  {error&&<p role="alert">{error}</p>}
  {state.pending&&isAndroid()&&<button onClick={cancelPending}>取消接收</button>}
  {state.linked&&!send&&<button onClick={()=>{if(confirm('断开这台设备的直连？已导入的课程和记录会保留。'))forget()}}>断开直连</button>}
 </div>
}

export default function DirectPanel({manifest}){
 const state=useSyncExternalStore(subscribe,snapshot)
 useEffect(()=>{
  sendCurrent(manifest)
  return cancelPending
 },[manifest])
 return <section className="sync-section">
  <h3>传课程并同步进度</h3>
  <p>电脑与手机连同一 Wi-Fi 或热点。用新版 APK 扫一次，自动合并本课的作答、错题、备注、考前选择和闪卡熟练度。</p>
  <DirectStatus id={manifest.course_id} send/>
  {state.failed&&!state.code&&<button onClick={()=>sendCurrent(manifest,true)}>重新生成二维码</button>}
  {state.linked&&<><p>可以关闭面板。两端打开时自动同步，切换到其他课程配对会替换本次连接。</p>
    {!state.failed&&<button onClick={()=>sendCurrent(manifest,true)}>换手机扫码</button>}</>}
 </section>
}
