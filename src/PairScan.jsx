import React,{useEffect,useRef} from 'react'
import jsQR from 'jsqr' // cozmo/jsQR 1.4.0 (Apache-2.0)
import {privateIP} from './lan'

export default function PairScan({onDone,course=false}){
 const ref=useRef(null),callback=useRef(onDone)
 callback.current=onDone
 useEffect(()=>{
  let stream,timer,stopped=false
  const video=ref.current,canvas=document.createElement('canvas'),ctx=canvas.getContext('2d',{willReadFrequently:true})
  function stop(){stopped=true;clearTimeout(timer);stream?.getTracks().forEach(t=>t.stop())}
  function finish(value){stop();callback.current(value)}
  function frame(){
   if(stopped)return
   if(video.videoWidth&&video.readyState>=2){
    canvas.width=Math.min(720,video.videoWidth)
    canvas.height=Math.round(canvas.width*video.videoHeight/video.videoWidth)
    ctx.drawImage(video,0,0,canvas.width,canvas.height)
    const qr=jsQR(ctx.getImageData(0,0,canvas.width,canvas.height).data,canvas.width,canvas.height,{inversionAttempts:'dontInvert'})
    if(qr){
     if(course)return finish({ticket:qr.data})
     const match=/^FS1:([0-9.]{7,15}):([a-f0-9]{32})$/.exec(qr.data)
     return finish(match&&privateIP(match[1])&&match[1]!=='127.0.0.1'?{ip:match[1],code:match[2]}:{error:'请扫描电脑同步窗口上的 FinalSprint 配对码。'})
    }
   }
   timer=setTimeout(frame,180)
  }
  async function start(){
   try{
    stream=await navigator.mediaDevices.getUserMedia({video:{facingMode:{ideal:'environment'}},audio:false})
    if(stopped)return stop()
    video.srcObject=stream;await video.play();frame()
   }catch{if(!stopped)finish({error:'相机不可用，请允许相机权限或手动配对。'})}
  }
  start()
  function hide(){if(document.hidden)finish({error:'已停止扫码。'})}
  document.addEventListener('visibilitychange',hide)
  return ()=>{stop();document.removeEventListener('visibilitychange',hide)}
 },[])
 return <video ref={ref} playsInline muted style={{width:'100%',maxHeight:240,background:'#111',borderRadius:12}}/>
}
