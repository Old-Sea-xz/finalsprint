import {regular} from './exam'
import Exams from './Exams'
import {FileText} from 'lucide-react'
import brandIcon from './brand.png?inline'
import {SendCourse,ReceiveCourse} from './CourseShare'
import {isAndroid} from './native'
import React, {useCallback,useEffect,useMemo,useRef,useState} from 'react'
import {createRoot} from 'react-dom/client'
import {ArrowRight, BookOpen, Check, ChevronDown, ChevronRight, CircleCheck, FileArchive, FileUp, FolderOpen, Layers3, ListChecks, PanelLeft, Bookmark, RefreshCw, RotateCw, X, Zap} from 'lucide-react'
import {courseFeatures,sprintPlan} from './sprint.js'
import Study,{Flashcards} from './Study'
import {Practice,Pool,Peak} from './Practice'
import {Dialog} from './Reader'
import {deleteCourse,importCourse,listCourses,loadCourse,getProgress,changeProgress,getSetting,setSetting} from './store'
import SyncPanel,{useAutoSync} from './Sync'
import {mergeIntoCourse,validateProgress} from './progress'
import {listenIncoming} from './native'
import {checkAppUpdate} from './release'
import './app.css'

const builtIn = import.meta.env.VITE_BUNDLED_COURSE
const sections = [
  {key:'study',name:'考纲学习',icon:BookOpen},
  {key:'practice',name:'双轨刷题',icon:ListChecks},
  {key:'exam',name:'模拟考试',icon:FileText},
  {key:'pool',name:'错题本',icon:Bookmark},
  {key:'flash',name:'闪卡',icon:Layers3},
  {key:'peak',name:'考前30min',icon:Zap},
]
function Brand(){
  return <div className="brand"><img className="brand-mark" src={brandIcon} alt=""/><span>期末速通</span></div>
}
function App(){
  const [deleting,setDeleting]=useState(null)
  const [ready,setReady]=useState(false)
  const [library,setLibrary]=useState([]),[bundle,setBundle]=useState(null),[progress,setProgress]=useState(null)
  const [topic,setTopic]=useState('')
  const [card,setCard]=useState("")
  const [view,setView]=useState('study'),[nodeId,setNodeId]=useState(''),[quizId,setQuizId]=useState(''),[quizFilter,setQuizFilter]=useState('all')
  const [panel,setPanel]=useState(''),[busy,setBusy]=useState(''),[error,setError]=useState(''),[toast,setToast]=useState('')
  const [online,setOnline]=useState(navigator.onLine),[swReady,setSwReady]=useState(!!navigator.serviceWorker?.controller)
  const [release,setRelease]=useState(null)
  const current=useRef(''),switchSeq=useRef(0),filePicker=useRef(null),notifyTimer=useRef(null),parentView=useRef('study')
  const manifest=bundle?.manifest,course=bundle?.course,id=manifest?.course_id
  const notify=useCallback(message=>{clearTimeout(notifyTimer.current);setToast(message);notifyTimer.current=setTimeout(()=>setToast(''),3000)},[])
  const onMerged=useCallback(p=>{if(p?.course_id===current.current)setProgress(p)},[])
  const notifyChanged=useAutoSync({courseId:id,onMerged,notify})
  const choose=useCallback(async(next,loaded)=>{
    const seq=++switchSeq.current
    const [data,record,node,quiz,savedCard]=await Promise.all([loaded||loadCourse(next),getProgress(next),getSetting('node:'+next),getSetting('quiz:'+next),getSetting('card:'+next)])
    if(seq!==switchSeq.current || !data) return
    current.current=next
    setCard(savedCard || "")
    setBundle(data);setProgress(record);setNodeId(data.course.outline_nodes.some(n=>n.id===node)?node:data.course.outline_nodes[0].id)
    const last=typeof quiz==='string'?quiz:quiz?.id
    setQuizId(regular(data.course).quiz_items.some(q=>q.id===last)?last:'')
    setQuizFilter(quiz?.filter||'all')
    setTopic(regular(data.course).quiz_items.some(q=>q.node_id===quiz?.topic)?quiz.topic:'')
    setPanel('');setView('study');setError('')
    await setSetting('current-course',next)
  },[])
  const start=useCallback(async()=>{
    setError('');setBusy('正在打开课程')
    try{
      let items=await listCourses()
      const installed=items.find(m=>m.course_id===builtIn)
      if(!(await getSetting('library-managed')) && (builtIn ? !installed : !items.length)){
        const fileName=builtIn ? 'vehicle.frev' : 'demo.frev'
        const response=await fetch(window.finalSprintDemo||'./'+fileName)
        if(!response.ok) throw Error('内置课程读取失败，请重新打开播放器。')
        await importCourse(new File([await response.blob()],fileName))
        items=await listCourses()
      }
      setLibrary(items)
      if(!items.length)return
      const prior=await getSetting('current-course')
      const firstLaunch=builtIn && !await getSetting('opened:'+builtIn)
      const next=firstLaunch && items.some(m=>m.course_id===builtIn) ? builtIn : items.some(m=>m.course_id===prior) ? prior : items[0].course_id
      await choose(next)
      if(firstLaunch && next===builtIn){
        setView('practice')
        if(firstLaunch) await setSetting('opened:'+builtIn,true)
      }
    }catch(err){setError(err.message||'打开课程失败')}finally{setBusy('');setReady(true)}
  },[choose])
  useEffect(()=>{start()},[start])
  useEffect(()=>{checkAppUpdate().then(setRelease)},[])
  useEffect(()=>{
    const connection=()=>setOnline(navigator.onLine),ready=()=>setSwReady(true)
    window.addEventListener('online',connection);window.addEventListener('offline',connection)
    navigator.serviceWorker?.addEventListener('controllerchange',ready)
    if(window.Capacitor?.isNativePlatform?.()) ready()
    else if(import.meta.env.PROD && 'serviceWorker' in navigator) navigator.serviceWorker.ready.then(ready).catch(()=>{})
    return ()=>{window.removeEventListener('online',connection);window.removeEventListener('offline',connection);navigator.serviceWorker?.removeEventListener('controllerchange',ready)}
  },[])
  const go=next=>{
    if(next==='peak'&&view!=='peak') parentView.current=view
    setView(next);setPanel('');window.scrollTo({top:0,behavior:'instant'})
  }
  const onFile=async (file,guard)=>{
    if(!file)return false
    setBusy('正在检查并导入课程');setError('')
    try{
      if(file.name.toLowerCase().endsWith('.frev-sync')){
        const remote=JSON.parse(await file.text())
        validateProgress(remote)
        const target=remote.course_id
        if(!(await listCourses()).some(m=>m.course_id===target)) throw Error('请先导入这份进度对应的课程包。')
        const merged=await mergeIntoCourse(remote,target,true)
        if(current.current!==target) await choose(target)
        onMerged(merged);notifyChanged(target);setPanel('');notify('已合并课程进度')
        return true
      }
      const result=await importCourse(file,guard)
      setLibrary(await listCourses());await choose(result.manifest.course_id,result)
      notify('已导入「'+result.manifest.title+'」')
      return true
    }catch(err){setError('导入失败。'+err.message);setPanel('library');return err.invalidZip ? 'invalid-zip' : false}
    finally{setBusy('');if(filePicker.current)filePicker.current.value=''}
  }
  const incoming=useRef(null)
  incoming.current=onFile
  const initialized=ready
  useEffect(()=>{
    if(!initialized)return
    let stopped=false,off
    listenIncoming(f=>incoming.current(f),err=>{setPanel('library');setError(err?.message||String(err))})
      .then(stop=>{if(stopped)stop?.();else off=stop}).catch(err=>setError(err.message))
    return ()=>{stopped=true;off?.()}
  },[initialized])
  const update=async fn=>{
    const editing=id
    try{const next=await changeProgress(editing,fn,true);if(current.current===editing)setProgress(next);notifyChanged(editing);return next}
    catch(err){setError('进度保存失败。'+err.message);throw err}
  }
  const setPool=(item,inPool,note,selected)=>update(p=>{
    const old=p.sprint_pool[item]
    p.sprint_pool[item]={in_pool:inPool,peak:inPool&&(selected??old?.peak??false),note:[...(note??old?.note??'')].slice(0,300).join(''),updated_at:Math.max(Date.now(),(old?.updated_at||0)+1)}
  }).then(result=>{notify(note!==undefined&&!inPool&&note?'已保存':'已更新');return result})
  const rate=(item,level)=>update(p=>{
    p.grades??={}
    p.grades[item]={level,updated_at:Math.max(Date.now(),(p.grades[item]?.updated_at||0)+1)}
  })
  const pin=(item,pinned)=>update(p=>{
    p.template_mastery[item]={pinned,updated_at:Math.max(Date.now(),(p.template_mastery[item]?.updated_at||0)+1)}
  })
  const submitAttempt=attempt=>update(p=>{p.attempts.push({...attempt,attempt_id:crypto.randomUUID(),submitted_at:Date.now()})})
  const selectNode=(next,point)=>{
    setNodeId(next);setCard(point)
    Promise.all([setSetting('node:'+id,next),setSetting('card:'+id,point)]).catch(err=>setError(err.message))
  }
  const onPosition=useCallback((next,filter='all',topic='')=>{
    setQuizId(next);setQuizFilter(filter);setTopic(topic)
    if(current.current)setSetting('quiz:'+current.current,{id:next,filter,topic}).catch(err=>setError(err.message))
  },[])
  const features=useMemo(()=>course?courseFeatures(course,manifest):{},[course,manifest])
  const poolCount=useMemo(()=>progress&&course?sprintPlan(course,progress).pool.length:0,[progress,course])
  const ordinary=useMemo(()=>regular(course),[course])
  const visible=sections.filter(({key})=>key==='study'||(key==='exam'&&course?.mock_papers?.length)||(key==='practice'&&ordinary?.quiz_items.length)||
    (key==='pool'&&features.favorites)||(key==='flash'&&features.flashcards)||
    key==='peak')
    .map(s=>s.key==='practice'&&!features.compute?{...s,name:'刷题'}:s)
  const section=visible.find(s=>s.key===view)
  const props={course,manifest,progress,rate,setPool,pin,features,submitAttempt,initialTopic:topic,initialQuiz:quizId,initialFilter:quizFilter,onPosition}
  async function remove(){
    const target=deleting.course_id
    setBusy('正在删除')
    try {
      await deleteCourse(target)
      const remaining=await listCourses()
      setLibrary(remaining)
      if(current.current===target){
        ++switchSeq.current
        current.current=''
        setBundle(null);setProgress(null);setView('study')
        if(remaining.length)await choose(remaining[0].course_id)
      }
      setPanel('library');notify('已删除课程内容，个人进度已保留')
    }catch(err){setError(err.message)}
    finally{setDeleting(null);setBusy('')}
  }
  const opening=()=>{setPanel('library');setError('')}
  const nav=mobile=><nav style={mobile?{gridTemplateColumns:'repeat('+visible.length+',minmax(0,1fr))'}:undefined} className={mobile?'bottom-nav':'side-nav'} aria-label={mobile?'移动导航':'主导航'}>
    {visible.map(({key,name,icon:Icon})=><button key={key} disabled={!bundle||!progress} aria-current={view===key?'page':undefined} onClick={()=>go(key)} className={key==='peak'?'peak-link':''}>
      <Icon size={19} strokeWidth={1.65}/><span>{name}</span>{key==='pool'&&!mobile&&poolCount>0&&<small>{poolCount}</small>}
    </button>)}</nav>
  return <>
    <input ref={filePicker} type="file" hidden aria-label="选择课程包" accept={isAndroid()?'*/*':'.frev,.frev-sync'} onChange={e=>onFile(e.target.files[0])}/>
    {view==='peak'&&bundle&&progress?<Peak key={id} {...props} onPool={()=>go('pool')} onStudy={()=>go('study')} onExit={()=>go(parentView.current)}/>:
    <div className="shell"><aside className="rail"><Brand/>
      <button className="course-switch" onClick={opening}><div className="course-symbol"><Layers3 size={19}/></div><span><small>当前课程</small><b>{manifest?.title||'课程库'}</b></span><ChevronDown size={15}/></button>
      <div className="nav-group-title">复习工作台</div>{nav(false)}
      <div className="rail-foot"><button className="rail-action" disabled={!manifest} onClick={()=>setPanel('sync')}><RefreshCw size={17}/> 进度同步</button><button className="rail-action" onClick={opening}><FolderOpen size={18}/> 课程管理</button>
      <span className="rail-version"><span className="status-dot"/> 本地工作区 <small>V1.5</small></span></div>
    </aside><div className="workspace"><header className="topbar"><div className="breadcrumb"><PanelLeft size={17}/><span>复习工作台</span><ChevronRight size={13}/><b>{section?.name}</b></div>
      <div className="mobile-brand"><Brand/></div>
      <div className="top-actions"><span className="offline-state"><span className="status-dot"/>{!online?'离线模式':swReady?'离线就绪':'本地学习'}</span>
      <button className="mobile-sync icon-btn" disabled={!manifest} aria-label="进度同步" onClick={()=>setPanel('sync')}><RefreshCw size={16}/></button>
      {manifest&&window.finalSprintHost&&<button className="top-import" onClick={()=>setPanel('share')}>生成课程二维码</button>}
      <button className="top-import" onClick={opening}><FileUp size={15}/><span>导入课程</span></button></div></header>
      <main className="page">
        {(!bundle||!progress)?<div className="startup"><BookOpen size={28}/><h2>{error?'课程暂时无法打开':ready&&!busy?'课程库为空':'正在打开课程'}</h2>{ready&&!busy&&!error&&<button className="primary" onClick={opening}>导入课程包</button>}{error&&<><p>{error}</p><button onClick={start}><RotateCw size={16}/> 重新打开</button></>}</div>:<>
          <div className="course-header"><div><div className="course-kicker"><span className="kicker-line"/>{id==='finalsprint-demo'?'内置示例课程':id===builtIn?'内置课程':'本地课程'}</div>
          <h1>{view==='study'?manifest.title:section?.name}</h1><div className="course-meta">{view==='study'?<><span><Layers3 size={14}/> {course.outline_nodes.length} 个专题</span>{features.compute&&course.derivation_chains.length>0&&<><i/><span>{course.derivation_chains.length} 个计算模板</span></>}<i/><span>{ordinary.quiz_items.length} 道练习{course.mock_papers?.length?' · '+course.mock_papers.length+' 套模拟卷':''}</span></>:<span><BookOpen size={14}/> {manifest.title}</span>}</div></div>
          {view==='study'&&ordinary.quiz_items.length>0&&<button className="primary hero-cta" onClick={()=>go('practice')}>{quizId?'继续刷题':'开始刷题'}<ArrowRight size={16}/></button>}
          </div>
          {error&&!panel&&<div className="form-error" role="alert">{error}<button onClick={()=>setError('')} aria-label="关闭提示"><X size={14}/></button></div>}
          {view==='study'&&<Study initialCard={card} key={id} {...props} course={ordinary} nodeId={nodeId} setNodeId={selectNode} startTopic={q=>{onPosition(q.id,'all',q.node_id);go('practice')}}/>}
          {view==='flash'&&<Flashcards key={id} {...props}/>}
          {view==='practice'&&<Practice key={id} {...props} course={ordinary}/>}
          {view==='exam'&&<Exams key={id} {...props} update={update} notify={notify}/>}
          {view==='pool'&&<Pool key={id} {...props} onPeak={()=>go('peak')}/>}
        </>}
      </main>{nav(true)}
    </div></div>}
    {panel==='share'&&manifest&&<Dialog label="发送课程" className="sync-panel" onClose={()=>setPanel('')}>
      <header className="dialog-header"><h2>{manifest.title}</h2><button className="icon-btn" aria-label="关闭分享" onClick={()=>setPanel('')}><X/></button></header>
      <SendCourse manifest={manifest} host={window.finalSprintHost}/>
    </Dialog>}
    {panel==='library'&&<Dialog label="课程管理" onClose={()=>{if(!busy)setPanel('')}}><div className="dialog-header"><div><div className="course-kicker">本地工作区</div><h2>课程管理</h2></div><button className="icon-btn" onClick={()=>setPanel('')} aria-label="关闭课程管理"><X/></button></div>
      <div className="library-items">{library.map(m=><div className="course-entry" key={m.course_id}><button className="library-row" disabled={!!busy} onClick={()=>choose(m.course_id).catch(err=>setError(err.message))}><span className="course-symbol"><BookOpen size={19}/></span><span><b>{m.title}</b><small>{m.counts.quizzes} 道练习 · 版本 {m.version}</small></span>{id===m.course_id?<Check size={17}/>:<ChevronRight size={17}/>}</button>
        <button disabled={!!busy} className="remove-course" aria-label={'删除课程包 '+m.title} onClick={()=>setDeleting(m)}>删除</button></div>)}</div>
      <ReceiveCourse onFile={onFile} busy={busy}/>
      <button className="drop-import" disabled={!!busy} onClick={()=>filePicker.current.click()} onDragOver={e=>e.preventDefault()} onDrop={e=>{e.preventDefault();if(!busy)onFile(e.dataTransfer.files[0])}}><FileArchive size={26}/><b>{busy||'选择或拖入课程包'}</b><small>.frev　·　同一课程更新时保留个人进度</small></button>{error&&<p className="form-error" role="alert">{error}</p>}
    </Dialog>}
    {deleting&&<Dialog label="确认删除课程包" onClose={()=>{if(!busy)setDeleting(null)}}>
      <h2>删除《{deleting.title}》？</h2><p>只移除本机课程内容和图片。保留答题记录、收藏和备注，重新导入同一课程即可恢复。</p>
      <div className="delete-actions"><button className="practice-plain" disabled={!!busy} onClick={()=>setDeleting(null)}>取消</button><button className="remove-course" disabled={!!busy} onClick={remove}>确认删除</button></div>
    </Dialog>}
    {panel==='sync'&&manifest&&<SyncPanel manifest={manifest} onClose={()=>setPanel('')} onMerged={onMerged} notify={notify}/>}
    {release&&view!=='peak'&&<aside className="update-notice" role="status"><div><b>新版 {release.versionName} 可用</b><p>{release.notes}</p></div><a href={release.downloadUrl} target="_blank" rel="noreferrer">下载更新</a><button className="icon-btn" aria-label="稍后更新" onClick={()=>setRelease(null)}><X size={15}/></button></aside>}
    {toast&&<div className="toast" role="status"><CircleCheck size={17}/>{toast}</div>}
  </>
}
createRoot(document.getElementById('root')).render(<App/>)
