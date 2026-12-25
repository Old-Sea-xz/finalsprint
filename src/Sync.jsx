import {SendCourse} from './CourseShare'
import {isAndroid} from './native'
import React, {useCallback, useEffect, useMemo, useRef, useState} from 'react'
import {liveQuery} from 'dexie'
import {ArrowDownToLine, ArrowUpFromLine, CheckCircle2, Laptop, FileJson, RefreshCw, Share2, X} from 'lucide-react'
import {Dialog} from './Reader'
import {db, getSetting, setSetting} from './store'
import {mergeIntoCourse} from './progress'
import PairScan from './PairScan'
import {locateHost,syncLAN} from './lan'
import {shareProgress} from './native'
import './sync.css'

const CONFIG = 'lan-config'
const PREFIX = 'sync-pending:'
const STATUS = 'finalsprint-sync-status'
const CHANGED = 'finalsprint-progress-changed'
const CONNECTED = 'finalsprint-cloud-connected'
const jobs = new Map()
const statusByCourse = new Map()
function report(id, kind, text) {
  const value = {kind, text}
  statusByCourse.set(id, value)
  window.dispatchEvent(new CustomEvent(STATUS, {detail:{id, value}}))
}

// 同一课程串行同步。上传期间又有编辑时，新修订号会留在本地等待下一次传输。
function syncCourse(id) {
  const earlier = jobs.get(id) || Promise.resolve()
  const task = earlier.catch(() => {}).then(async () => {
    const config = await getSetting(CONFIG)
    if (!config) return null
    const pendingKey = PREFIX + id
    const revision = await getSetting(pendingKey)
    report(id, 'working', '正在与电脑合并进度…')
    try {
      let result
      try{result=await syncLAN(id,config)}catch(err){
        const ip=err.offline&&await locateHost(config.code).catch(()=>null)
        if(!ip||ip===config.ip||(await getSetting(CONFIG))?.code!==config.code)throw err
        result=await syncLAN(id,{...config,ip})
        await db.transaction('rw',db.settings,async()=>{
          const saved=await getSetting(CONFIG)
          if(saved?.code===config.code&&saved.ip===config.ip)await setSetting(CONFIG,{...config,ip})
        })
      }
      if (revision) await db.transaction('rw', db.settings, async () => {
          if ((await getSetting(pendingKey)) === revision) await db.settings.delete(pendingKey)
        })
      report(id, 'done', '最近同步　' + new Date().toLocaleTimeString('zh-CN', {hour:'2-digit', minute:'2-digit'}))
      return result
    } catch (error) {
      report(id, 'error', error.message)
      throw error
    }
  })
  jobs.set(id, task)
  task.finally(() => {if (jobs.get(id) === task) jobs.delete(id)}).catch(() => {})
  return task
}

export function useAutoSync({courseId, onMerged, notify}) {
  const latest = useRef({})
  latest.current = {courseId, onMerged, notify}
  const timers = useRef(new Map())
  const retries = useRef(new Map())
  const running = useRef(new Set())
  const again = useRef(new Set())
  const alive = useRef(true)
  const submit = useCallback(async id => {
    if (!id || !alive.current) return
    if (running.current.has(id)) {again.current.add(id); return}
    running.current.add(id)
    try {
      const result = await syncCourse(id)
      if (alive.current && result) {
        if (latest.current.courseId === id) latest.current.onMerged?.(result.progress)
        retries.current.delete(id)
      }
    } catch {
      if (alive.current && navigator.onLine && !timers.current.has(id) && await getSetting(PREFIX + id)) {
        const wait = Math.min(300000,(retries.current.get(id) || 15000) * 2)
        retries.current.set(id,wait)
        timers.current.set(id,setTimeout(() => {timers.current.delete(id); submit(id)},wait))
      }
    } finally {
      running.current.delete(id)
      if (again.current.delete(id) && alive.current) submit(id)
    }
  }, [])
  const notifyChanged = useCallback(id => {
    if (!id) return
    clearTimeout(timers.current.get(id))
    timers.current.set(id, setTimeout(() => {timers.current.delete(id); submit(id)},5000))
  },[submit])
  useEffect(() => {
    alive.current = true
    let lastWake = 0
    const wake = async () => {
      if (document.visibilityState === 'hidden' || Date.now()-lastWake < 500) return
      lastWake = Date.now()
      const current = latest.current.courseId
      if(!await getSetting(CONFIG))return
      const rows = await db.manifests.toCollection().primaryKeys()
      if (!alive.current) return
      const ids = new Set([current,...rows])
      for (const id of ids) if (id) {
        clearTimeout(timers.current.get(id)); timers.current.delete(id)
        submit(id)
      }
    }
    const changed = event => notifyChanged(event.detail)
    const reconnect = () => {lastWake = 0; wake().catch(() => {})}
    const foreground = () => {wake().catch(() => {})}
    window.addEventListener(CHANGED,changed)
    window.addEventListener(CONNECTED,reconnect)
    window.addEventListener('online',reconnect)
    window.addEventListener('focus',foreground)
    document.addEventListener('visibilitychange',foreground)
    foreground()
    const poll=setInterval(()=>{if(!running.current.size&&!timers.current.has(latest.current.courseId)&&!document.hidden)foreground()},25000)
    return () => {
      clearInterval(poll);alive.current = false
      for (const timer of timers.current.values()) clearTimeout(timer)
      timers.current.clear()
      window.removeEventListener(CHANGED,changed)
      window.removeEventListener(CONNECTED,reconnect)
      window.removeEventListener('online',reconnect)
      window.removeEventListener('focus',foreground)
      document.removeEventListener('visibilitychange',foreground)
    }
  },[notifyChanged,submit])
  useEffect(() => {if (courseId) submit(courseId)},[courseId,submit])
  return notifyChanged
}

export default function SyncPanel({manifest,onClose,onMerged,notify}) {
  const id=manifest.course_id
  const [state,setState]=useState(statusByCourse.get(id))
  const [progress,setProgress]=useState(null)
  const [stored,setStored]=useState(null)
  const [loading,setLoading]=useState(true)
  const [edit,setEdit]=useState(false)
  const [scan,setScan]=useState(false)
  const [hint,setHint]=useState('')
  const [ip,setIP]=useState(isAndroid()?'':'127.0.0.1')
  const [code,setCode]=useState('')
  const [busy,setBusy]=useState('')
  const [feedback,setFeedback]=useState('')
  const input=useRef(null)
  useEffect(() => {
    let active=true
    const subscription=liveQuery(() => db.progress.get(id)).subscribe({
      next: value => {if(active) setProgress(value)}, error: error => {if(active) setFeedback(error.message)}
    })
    getSetting(CONFIG).then(saved=>{
      if (!active) return
      setStored(saved || null)
      if(saved)setIP(saved.ip)
    }).catch(error => {if(active) setFeedback(error.message)}).finally(() => {if(active) setLoading(false)})
    const status=e => {if(e.detail.id===id) setState(e.detail.value)}
    const pairing=liveQuery(()=>getSetting(CONFIG)).subscribe(v=>{if(active){setStored(v||null);if(v)setIP(v.ip)}})
    window.addEventListener(STATUS,status)
    return () => {active=false;subscription.unsubscribe();pairing.unsubscribe();window.removeEventListener(STATUS,status)}
  },[id])
  const file=useMemo(() => progress ? new File([JSON.stringify(progress)],`progress_${id}.frev-sync`,{type:'application/json'}) : null,[progress,id])
  const native=Boolean(window.Capacitor?.isNativePlatform?.())
  const canShare=!native && file && navigator.canShare?.({files:[file]})
  const formatKB=bytes => (bytes/1024).toLocaleString('zh-CN',{maximumFractionDigits:2}) + ' KB'
  async function action(key,task) {
    setBusy(key);setFeedback('')
    try {await task()} catch (error) {
      if(error.name!=='AbortError') setFeedback(error.message || '操作未完成，请重试。')
    } finally {setBusy('')}
  }
  function importFile(selected) {
    if (!selected) return
    action('import',async () => {
      let record
      try {record=JSON.parse(await selected.text())} catch {throw Error('无法读取进度文件，请选择导出的 .frev-sync 文件。')}
      const merged=await mergeIntoCourse(record,id,true)
      onMerged(merged)
      window.dispatchEvent(new CustomEvent(CHANGED,{detail:id}))
      notify('已合并本课程进度'); setFeedback('进度已合并，当前共 '+merged.attempts.length+' 条作答记录。')
    })
    if(input.current) input.current.value=''
  }
  function connect(event) {
    event.preventDefault()
    action('connect',async () => {
      setScan(false);setHint('')
      const config={ip:ip.trim(),code:code.trim().toLowerCase()||stored?.code||''}
      const result=await syncLAN(id,config)
      onMerged(result.progress)
      await setSetting(CONFIG,config);setStored(config);setCode('');setEdit(false)
      notify('已配对并合并本课进度')
      window.dispatchEvent(new Event(CONNECTED))
    })
  }
  function disconnect() {
    action('disconnect',async () => {
      await db.settings.delete(CONFIG);setStored(null);setEdit(false);setCode('');setState(null);statusByCourse.delete(id)
      notify('已断开局域网同步')
    })
  }
  return <Dialog label="进度同步" className="sync-panel" onClose={onClose}>
    <header className="dialog-header"><div><div className="course-kicker">当前课程</div><h2>进度同步</h2></div>
      <button className="icon-btn" onClick={onClose} aria-label="关闭进度同步"><X size={18}/></button></header>
    <div className="sync-course"><FileJson size={17}/><strong>{manifest.title}</strong></div>
    <section className="sync-section"><h3><Laptop size={18}/>局域网自动同步</h3>
      {stored&&!edit ? <>
        <p className="sync-account"><CheckCircle2 size={15}/>{stored.ip}　已配对</p>
        {state&&<p className={'sync-status '+state.kind} role="status">{state.text}</p>}
        <div className="sync-actions"><button disabled={!!busy} onClick={()=>action('now',async()=>{const r=await syncCourse(id);if(r)onMerged(r.progress)})}><RefreshCw size={15}/>立即同步</button><button onClick={()=>setEdit(true)} disabled={!!busy}>连接设置</button></div>
      </> : !loading && <form onSubmit={connect}>
        <p>在 Windows 打开 FinalSprint.exe，选择可信的家庭网络或个人热点，点「开启同步」。电脑本机用 127.0.0.1，手机填窗口里的电脑地址。只需首次配对，以后自动同步。只扫自己的电脑。配对适用于本设备所有课程，确认后将自动合并各课进度。</p>
        <div className="sync-actions"><button type="button" disabled={!!busy} onClick={()=>{setHint('');setScan(!scan)}}>{scan?'关闭相机':'扫描电脑二维码'}</button></div>
        {scan&&<PairScan onDone={v=>{setScan(false);if(v.error)return setHint(v.error);setIP(v.ip);setCode(v.code);setHint('已识别，请确认地址后点「配对并同步」。')}}/>}
        {hint&&<p role="status">{hint}</p>}
        <label>电脑地址<input value={ip} onChange={e=>setIP(e.target.value)} placeholder="192.168.1.5" required/></label>
        <label>配对码<input type="password" value={code} onChange={e=>setCode(e.target.value)} autoComplete="off" placeholder={stored?'留空沿用配对码':'从电脑同步窗口复制'} required={!stored}/></label>
        <div className="sync-actions"><button className="primary" disabled={!!busy}>{busy?'连接中…':'配对并同步'}</button>
          {stored&&<><button type="button" disabled={!!busy} onClick={()=>{setIP(stored.ip);setCode('');setEdit(false)}}>取消</button><button type="button" disabled={!!busy} onClick={disconnect}>断开配对</button></>}
        </div>
      </form>}
      <p>仅同步进度，课程包需分别导入。切课、回到前台或停止编辑 5 秒后合并，前台每 25 秒检查。请保持电脑同步窗口开启。</p>
    </section>
    {!window.finalSprintHost&&!native&&stored?.ip==='127.0.0.1'&&!edit&&<SendCourse manifest={manifest} config={stored}/>}
    <section className="sync-section"><h3>进度文件</h3>
      <p>含作答、错题、备注、考前选择、模板标记和闪卡熟练度。两端先导入同一课程包。</p>
      <div className="sync-actions"><button disabled={!file||!!busy} onClick={() => action('export',async () => {await shareProgress(file);notify(native?'已打开系统分享':'已导出进度文件')})}><ArrowDownToLine size={16}/>导出进度文件</button>
        <button disabled={!!busy} onClick={() => input.current?.click()}><ArrowUpFromLine size={16}/>导入合并</button>
        {canShare && <button aria-label="分享进度文件" disabled={!!busy} onClick={() => action('share',() => navigator.share({files:[file]}))}><Share2 size={16}/></button>}
        <input ref={input} type="file" aria-label="选择进度文件" accept={isAndroid()?'*/*':'.frev-sync,application/json'} hidden onChange={event => importFile(event.target.files?.[0])}/>
      </div>
      {file && <small className="sync-file-meta">{formatKB(file.size)}　·　{progress.attempts.length} 条作答记录</small>}
    </section>
    {feedback && <p className="sync-feedback" role="status">{feedback}</p>}
  </Dialog>
}
