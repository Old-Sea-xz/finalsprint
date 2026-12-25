import React,{useState} from 'react'
const tasks = [
  ['检测','在哪里？','框出车和行人的位置，输出目标框或三维坐标。','目标框只圈出大致范围，框内也可能有路面。'],
  ['分类','是什么？','给选定目标贴上类别标签，例如轿车、行人。','分类关注目标的类别。检测器也常同时输出类别和位置。'],
  ['跟踪','往哪走？','把连续几帧里的同一辆车关联起来，输出编号、轨迹和速度。','题干提到跨帧、同一目标或持续编号，优先想到跟踪。'],
  ['语义分割','哪些像素？','逐个像素判断类别，得到道路、车辆和行人的区域。','同类车辆可共用一种颜色。要区分每一辆车，还需要实例信息。']
]
export default function Perception({item,compact}){
  const [mode,setMode]=useState(0)
  const task=tasks[mode]
  return <div className="scene">
    <p>一辆轿车正驶向斑马线，行人刚走上路面。看同一段路口视频，四种任务分别要交出什么结果？</p>
    <div role="group" aria-label="切换感知任务">{tasks.map(([title],i)=><button key={title} aria-pressed={i===mode} onClick={()=>setMode(i)}>{title}</button>)}</div>
    <svg viewBox="0 0 560 172" role="img" aria-label={task[2]}>
      <rect width="560" height="172" fill="#f4f5f7"/>
      <path d="M0 22H560V150H0Z" fill={mode===3?'#c4dffb':'#e2e5ea'}/>
      <path d="M0 86H350M460 86H560" stroke="white" strokeWidth="4" strokeDasharray="28 16"/>
      {Array.from({length:8},(_,i)=><rect key={i} x="370" width="74" height="9" y={28+i*15} fill="white"/>)}
      <g fill={mode===3?'#086ad5':'#4287d7'}>
        <rect x="214" y="99" width="83" height="37" rx="12"/>
        {mode!==3&&<><path d="M232 102H267L273 133H232Z" fill="#20446d"/><rect x="238" y="102" width="23" height="31" rx="3"/><path d="M293 106v6m0 11v6" stroke="white" strokeWidth="4"/></>}
      </g>
      <g transform="translate(408 55)" fill="#c06a28"><rect x="-16" y="-6" width="32" height="13" rx="6"/><circle r="10" fill={mode===3?'#c06a28':'#624434'}/></g>
      {mode===0&&<g fill="none" stroke="#075cb8" strokeWidth="2.5"><rect x="206" y="92" width="99" height="51" rx="3"/><rect x="385" y="37" width="46" height="36" rx="3"/></g>}
      {mode===1&&<g fontSize="19" fontWeight="600" fill="#182d46"><text x="234" y="80">轿车</text><text x="451" y="60">行人</text></g>}
      {mode===2&&<g stroke="#115ea8" fill="none" strokeWidth="3"><path d="M28 117H205" strokeDasharray="5 5"/><path d="M183 107L205 117L183 127"/><text x="73" y="102" stroke="none" fill="#194574" fontSize="18">车辆 07</text><path d="M408 8V40M399 30L408 40L417 30" stroke="#a35110"/></g>}
      {mode===3&&<text x="42" y="63" fontSize="19" fill="#1c4f86">道路</text>}
    </svg>
    <div aria-live="polite"><b>{task[1]}</b> {task[2]}<p>{task[3]}</p></div>
    {!compact && <section><h4 className="g-label">简答题怎么写 · 5 个采分点</h4><ol>{[item.definition,...item.key_points].map(t=><li key={t}>{t}</li>)}</ol></section>}
  </div>
}
