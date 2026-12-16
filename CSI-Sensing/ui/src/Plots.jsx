import React,{useEffect,useRef,useState} from 'react'
import {clock,multiplier} from './feed'
const seq=n=>Array.from({length:n},(_,i)=>i)
function useSize(){
  const ref=useRef(),[dim,setDim]=useState([800,210])
  useEffect(()=>{
    const observer=new ResizeObserver(([entry])=>{
      const {width,height}=entry.contentRect
      if(width>0)setDim([Math.round(width),Math.round(height)])
    })
    observer.observe(ref.current)
    return ()=>observer.disconnect()
  },[])
  return [ref,...dim]
}
export function Timeline({data,seconds,focus}){
  const [ref,w,h]=useSize(), [hover,setHover]=useState(null)
  const l=w<510?30:49,r=w-22,top=14,y0=h-31
  const stop=data.now
  if (data.trial) seconds=30
  const start=data.trial?data.origin+15:stop-seconds
  const pts=data.points.filter(p=>p.t>=start && p.t<=stop)
  const threshold=data.motion_on ?? 1 // Earlier session files used a 1× trigger.
  const max=Math.max(2,threshold*1.25,...pts.map(p=>p.score||0))
  const step=Math.max(1,Math.ceil(max/4)), high=step*4, ticks=data.trial ? (w>500?6:3) : (w>1100?12:w>700?6:w>480?5:3)
  const x=t=>l+(r-l)*(t-start)/seconds, y=v=>y0-(y0-top)*v/high
  let groups=[],g=[]
  for(const p of pts){
    if(p.score==null || (g.length && p.t-g.at(-1).t>.5)){
      if(g.length)groups.push(g)
      g=[]
    }
    if(p.score!=null)g.push(p)
  }
  if(g.length)groups.push(g)
  const hit=hover!=null&&pts.length?pts.reduce((a,b)=>Math.abs(x(a.t)-hover)<Math.abs(x(b.t)-hover)?a:b):null
  const name=stop>0 && data.saved_utc?'End':'Now'
  return <div ref={ref} className="timeline">
    <svg role="img" aria-label={"Motion score over time with a "+threshold+"× threshold"} width="100%" height="100%"
      onPointerMove={e=>setHover(e.clientX-e.currentTarget.getBoundingClientRect().left)} onPointerLeave={()=>setHover(null)}>
      <defs><linearGradient id="wash" x1="0" x2="0" y1="0" y2="1"><stop stopColor="#0d58f6" stopOpacity=".23"/><stop offset="1" stopColor="#155aff" stopOpacity=".075"/></linearGradient></defs>
      {data.events.filter(e=>(e.end??stop)>start && e.start<stop).map(e=><rect key={e.start} x={x(Math.max(start,e.start))} width={Math.max(1,x(Math.min(e.end??stop,start+seconds))-x(Math.max(start,e.start)))} y={top} height={y0-top} fill={focus===e.start?'#ffd4af':'#fff0e3'}/>)}
      {data.trial && data.cues.filter(c=>c[2]==='wave').map(c=><g key={c[0]}>
        <rect x={x(data.origin+c[0])} width={(r-l)*(c[1]-c[0])/seconds} y={top-9} height="6" rx="2" fill="#009d93"/>
        {[c[0],c[1]].map(v=><line key={v} x1={x(data.origin+v)} x2={x(data.origin+v)} y1={top} y2={y0} stroke="#009d93" strokeDasharray="2 4"/>)}
      </g>)}
      {seq(5).map(i=><g key={i}>
        <line x1={l} x2={r} y1={y(i*step)} y2={y(i*step)} stroke="#d3dae4"/>
        <text x={l-9} y={y(i*step)} dominantBaseline="middle" textAnchor="end">{i*step}×</text>
      </g>)}
      {groups.map((segment,i)=>{
        const d=segment.map((p,j)=>(j?'L':'M')+x(p.t).toFixed(1)+' '+y(p.score).toFixed(1)).join('')
        return <g key={i}><path d={d+' L'+x(segment.at(-1).t)+' '+y0+' L'+x(segment[0].t)+' '+y0+'Z'} fill="url(#wash)"/>
         <path d={d} fill="none" stroke="#075bff" strokeWidth="2.6" strokeLinejoin="round" strokeLinecap="round"/></g>
      })}
      <line x1={l} x2={r} y1={y(threshold)} y2={y(threshold)} stroke="#f68215" strokeDasharray="9 6" strokeWidth="2"/>
      <path d={'M'+l+' '+top+'V'+y0+'H'+r} stroke="#253451" fill="none"/>
      {seq(ticks+1).map(i=><g key={i} transform={'translate('+(l+(r-l)*i/ticks)+' '+y0+')'}><path d="M0 0v5" stroke="#253451"/><text y="23" textAnchor="middle">{data.trial? (15+i*seconds/ticks)+'s' : (i===ticks?name:'−'+Number((seconds*(1-i/ticks)).toFixed(1))+'s')}</text></g>)}
      {hit && hit.score!=null && Math.abs(x(hit.t)-hover)<18 && <g>
        <line x1={x(hit.t)} x2={x(hit.t)} y1={top} y2={y0} stroke="#0a214c" opacity=".42"/>
        <circle cx={x(hit.t)} cy={y(hit.score)} r={4.5} fill="#075bff" stroke="white" strokeWidth="2"/>
        <g transform={'translate('+Math.max(l,Math.min(x(hit.t)-85,r-171))+' '+(top+6)+')'}>
          <rect fill="#0b1939" width="170" height="32" rx="6"/><text x="85" y="21" textAnchor="middle" style={{fill:'white',fontSize:14}}>{data.trial?(hit.t-data.origin).toFixed(1)+' s':clock(hit.t+data.offset)} · {multiplier(hit.score)}</text>
        </g></g>}
    </svg>
    {!groups.length&&<div className="empty-chart">{data.mode?'Measuring the quiet baseline':data.online?'Building a baseline…':'Waiting for the CSI Monitor'}</div>}
  </div>
}
export function Tones({tones}){
  const [ref,w,h]=useSize(),[hover,setHover]=useState(null)
  const l=w<480?36:55,r=w-9,y0=h-33,top=14
  const peak=Math.max(4,...tones)
  const step=peak>20?Math.ceil(peak/20)*5:Math.ceil(peak/4)
  const unit=(r-l)/53, y=v=>y0-v*(y0-top)/(4*step)
  return <div className="bars" ref={ref}>
    <svg role="img" aria-label="Per-subcarrier amplitude spread as a percentage of the packet mean" width="100%" height="100%" onPointerLeave={()=>setHover(null)}>
      {seq(5).map(n=><g key={n}><text textAnchor="end" x={l-8} y={y(n*step)} dominantBaseline="middle">{n*step}%</text>
        <line x1={l} x2={r} y1={y(n*step)} y2={y(n*step)} stroke="#e1e6f0"/></g>)}
      {tones.map((v,i)=>{
        const k=i>=26?i-25:i-26
        return <g key={i} onPointerEnter={()=>setHover(i)}>
         <rect x={l+(26+k)*unit} width={unit} y={top} height={y0-top} fill="transparent"/>
         <rect x={l+(26+k+.14)*unit} width={unit*.72} y={y(v)} height={Math.max(0,y0-y(v))} fill={hover===i?'#00af9f':'#1266ff'}/>
        </g>
      })}
      <path d={'M'+l+' '+top+'V'+y0+'H'+r} stroke="#253451" fill="none"/>
      {(w>790?seq(14).map(i=>4*i-26):[-26,-18,-10,0,10,18,26]).map(n=>
       <text key={n} x={l+(26.5+n)*unit} y={y0+22} textAnchor="middle">{n>0?'+'+n:String(n).replace('-','−')}</text>)}
    </svg>
    {hover!=null && tones[hover]!=null&&<div className="hover-bin">Bin {hover>=26?'+'+(hover-25):hover-26} · {tones[hover].toFixed(2)}%</div>}
  </div>
}
