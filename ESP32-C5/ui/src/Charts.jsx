import React,{useEffect,useLayoutEffect,useRef,useState,useMemo} from 'react'
import {ChevronDown, Info} from 'lucide-react'
import {before,sign,indices} from './data'
import {scales,hues,draw,inspect} from './plots'

function Plot(props) {
  const {kind, onCarrier} = props
  const ref = useRef(), store=useRef(), current=useRef()
  const [tip,setTip]=useState(null)
  useLayoutEffect(()=>{
    current.current=props
    store.current ??= document.createElement('canvas')
    draw(ref.current,store.current,props)
  },[props])
  useEffect(()=>{
    const paint=()=>ref.current && draw(ref.current,store.current,current.current)
    const observer=new ResizeObserver(paint)
    observer.observe(ref.current)
    document.fonts.ready.then(paint)
    return ()=>observer.disconnect()
  },[])
  const handlers=kind==='heat'?{
    onPointerMove:e=>setTip(inspect(ref.current,e,props)),
    onPointerLeave:()=>setTip(null),
    onClick:e=>{
      const hit=inspect(ref.current,e,props)
      if(hit){onCarrier(hit.k);setTip(hit)}
    }}:{}
  const label={heat:'CSI history by time and subcarrier',frame:'Latest measurement by subcarrier',
    rssi:'Received signal strength over time',components:'In-phase and quadrature time series',plane:'Complex channel estimates'}[kind]
  return <div className={'plot '+kind}>
    <canvas aria-label={label} role="img" ref={ref} {...handlers}/>
    {kind==='heat'&&!props.frames.length&&<div className="waiting" role="status">{props.empty}</div>}
    {tip&&<div className="tooltip" style={{left:Math.max(4,Math.min(tip.left+12,ref.current.clientWidth-226)),top:Math.max(0,tip.top-105)}}>
      <b>Frame {tip.n} · bin {sign(tip.k)}</b><span>I {tip.a}　 Q {tip.b}　 {tip.r} dBm</span>
      <span>{tip.amp?.toFixed(2)??'−∞'} dB　 {tip.phase?.toFixed(1)??'—'}°</span>
    </div>}
  </div>
}

function Legend({mode,range}){
  const n=mode==='phase'?4:5
  const [a,b]=range
  return <div className="legend" aria-label="Color scale"><div className="bar" style={{background:'linear-gradient(to right,'+hues[mode].join(',')+')'}}>
    {Array.from({length:n+1},(_,i)=><span key={i} style={{left:i*100/n+'%'}}>{+(a+(b-a)*i/n).toFixed(1)}</span>)}
  </div><span>{{amplitude:'|H| (dB)',phase:'φ (°)',i:'I',q:'Q'}[mode]}</span></div>
}

function Pick({label, value, set, choices,format}){
  return <div className="pick"><select aria-label={label} value={value} onChange={ev=>set(Number(ev.target.value))}>
    {choices.map(v=><option key={v} value={v}>{format(v)}</option>)}
  </select><ChevronDown size={17} aria-hidden="true"/></div>
}

export default function Charts({frames, end, isReplay, empty, dropped, bad, rejected, iqRef}) {
  const [mode,setMode]=useState('amplitude'), [seconds,setSeconds]=useState(30)
  const [carrier,setCarrier]=useState(8), [help,setHelp]=useState(false)
  const visible=useMemo(()=>frames.slice(before(frames,end-seconds)+1,before(frames,end)+1),[frames,end,seconds])
  const ranges=useMemo(()=>scales(visible),[visible])
  const props={frames:visible,end,mode,seconds,carrier,isReplay,ranges}
  const pair=visible.at(-1)?.iq[indices.indexOf(carrier)]
  return <>
    <section className="history" aria-label="Channel history">
      <div className="title-row">
        <h2>Channel history <button className="icon" aria-label="About these measurements" aria-expanded={help} onClick={()=>setHelp(!help)}><Info/></button></h2>
        <div className="tools">
          <div className="seg" role="group" aria-label="Channel measurement">
            {Object.entries({amplitude:'Amplitude',phase:'Phase',i:'I',q:'Q'}).map(([m,name])=>
             <button key={m} aria-pressed={mode===m} onClick={()=>setMode(m)}>{name}</button>)}
          </div>
          <Legend mode={mode} range={ranges[mode]}/>
          <Pick label="Time window" value={seconds} set={setSeconds} choices={[1,2,5,10,30,60]} format={v=>v+' s'}/>
        </div>
      </div>
      {help&&<div className="explanation">Each column shows the channel estimated from a frame sent by your access point. Select a bin in the heatmap, then open I/Q to inspect it. The white center is the unused DC bin. Amplitude is 20 log₁₀ |I + jQ| relative to one device count. Phase is uncalibrated. Gray indicates a missing value. The color scale clips extremes and adjusts to the visible window. RSSI is measured separately in dBm. Pause freezes the view while recording continues.</div>}
      <Plot kind="heat" {...props} onCarrier={setCarrier} empty={empty}/>
    </section>
    <div className="pair">
      <section><h2>Current frame</h2><Plot {...props} kind="frame"/></section>
      <section><h2>Signal strength</h2><Plot {...props} kind="rssi"/></section>
    </div>
    <div className="foot"><span>20 MHz　·　L-LTF　·　52 subcarriers</span><span>{bad>0?bad+' CRC errors　':''}{rejected>0?rejected+' rejected　':''}{dropped} dropped</span></div>
    <section className="iq" id="iq" ref={iqRef} aria-label="Complex CSI">
      <div className="title-row"><h2>I/Q data</h2>
        <div className="tools">
          <span className="key"><i/>I {pair?.[0]??'—'}</span><span className="key q"><i/>Q {pair?.[1]??'—'}</span>
          <Pick label="I/Q time window" value={seconds} set={setSeconds} choices={[1,2,5,10,30,60]} format={v=>v+' s'}/>
          <Pick label="I/Q subcarrier" value={carrier} set={setCarrier} choices={indices} format={n=>'Subcarrier '+sign(n)}/>
        </div>
      </div>
      <div className="pair">
        <section><h2>In-phase and quadrature</h2><Plot {...props} kind="components"/></section>
        <section><h2>Complex plane</h2><Plot {...props} kind="plane"/></section>
      </div>
      <div className="foot"><span>Signed 8-bit CSI · Device counts</span><span>Orange point = latest sample</span></div>
    </section>
  </>
}
