import React,{useEffect,useRef,useState} from 'react'
import {createRoot} from 'react-dom/client'
import {Download, Play, X} from 'lucide-react'
import '@fontsource-variable/inter'
import './style.css'
import Charts from './Charts'
import {useStream} from './live'
import {api,download,formatTime,number,band,rate,before,unpack} from './data'

function Metrics({data, replay, cursor}) {
  const frames=data.frames, last=frames.at(-1), hz=rate(frames)
  const metrics=[
    ['Receiver','ESP32-C5'],['Port',replay?'Playback':data.port || '—'],
    ['Channel',band(last?.ch??data.channel)],['RSSI',last?String(last.r).replace('-','−')+' dBm':'—'],
    ['Rate',hz==null?'—':hz.toFixed(1)+' Hz'],['Frames',number(replay?cursor+1:data.count||0)]]
  return <dl className="metrics">{metrics.map(([k,v])=><div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
}

function Library({onOpen,close}){
  const [files,setFiles]=useState(null), [error,setError]=useState(''), [busy,setBusy]=useState(false)
  const ref=useRef()
  useEffect(()=>{
    ref.current.showModal()
    api('recordings').then(setFiles).catch(()=>setError('Could not read the recordings.'))
  },[])
  async function handle(fn) {
    setBusy(true);setError('')
    try {await fn()}catch{setError('Could not load this recording.')}finally{setBusy(false)}
  }
  return <dialog ref={ref} onClose={close} aria-label="Recordings">
    <div className="title-row"><h2>Recordings</h2><button className="icon" aria-label="Close recordings" onClick={close}><X/></button></div>
    {error && <p role="alert">{error}</p>}
    {!files && !error && <p>Loading recordings…</p>}
    {files?.length===0 && <p>Press Record on the live screen, then Stop to save a session on this computer.</p>}
    {files?.map(f=><div className="file" key={f.name}>
      <div><b>{formatTime(f.name)}</b><small>{(f.bytes/1024).toFixed(0)} KB · ESP32-C5</small></div>
      <button disabled={busy} onClick={()=>handle(()=>onOpen(f.name))}><Play size={16}/> Replay</button>
      {['csv','h5'].map(ext=><button key={ext} disabled={busy} onClick={()=>handle(()=>download(f.name,ext))}><Download size={15}/>{ext==='h5'?'HDF5':'CSV'}</button>)}
    </div>)}
  </dialog>
}

function App(){
  const s=useStream(), [freeze,setFreeze]=useState(null), [library,setLibrary]=useState(false)
  const [clip,setClip]=useState(null),[playing,setPlaying]=useState(false),[elapsed,setElapsed]=useState(0)
  const [busy,setBusy]=useState(false), [error,setError]=useState('')
  const iqRef=useRef(null)
  const [inIQ,setInIQ]=useState(false)
  useEffect(()=>{
    const io=new IntersectionObserver(([entry])=>setInIQ(entry.isIntersecting),{threshold:.35})
    io.observe(iqRef.current)
    return ()=>io.disconnect()
  },[])
  const duration=clip?clip.frames.at(-1).t-clip.frames[0].t:0
  useEffect(()=>{
    if(!playing || !clip) return
    const base=performance.now()/1000-elapsed
    const id=setInterval(()=>{
      const pos=performance.now()/1000-base
      setElapsed(Math.min(pos,duration))
      if(pos>=duration)setPlaying(false)
    },60)
    return ()=>clearInterval(id)
  },[playing,clip,duration])
  const end=clip ? clip.frames[0].t+elapsed : (freeze||s).frames.at(-1)?.t||0
  const cursor=clip ? (elapsed===duration ? clip.frames.length-1 : before(clip.frames,end)) : 0
  const data=clip ? {frames:clip.frames.slice(Math.max(0,before(clip.frames,end-62)),cursor+1),
     missed:Math.max(0,clip.frames[cursor].n-clip.frames[0].n-cursor)} : (freeze||s)
  const streaming=s.status==='Streaming', paused=clip?!playing:!!freeze
  const state=clip?'Replay':freeze?'Paused':s.status
  function goLive(){setClip(null);setFreeze(null);setPlaying(false);window.scrollTo(0,0)}
  function toggle(){
    if (clip) {
      if(!playing && elapsed===duration)setElapsed(0)
      setPlaying(!playing)
    } else setFreeze(freeze?null:s)
  }
  async function openClip(name) {
    const frames=(await api('replay?name='+encodeURIComponent(name))).map(unpack)
    if(!frames.length)throw Error('Empty')
    setLibrary(false);setFreeze(null);setClip({name,frames});setElapsed(0);setPlaying(true);window.scrollTo(0,0)
  }
  async function record(){
    setBusy(true);setError('')
    try { await api(s.recording?'stop':'record','POST') }
    catch {setError('Unable to change recording. Check the live stream and available disk space.')}
    finally {setTimeout(()=>setBusy(false),320)}
  }
  return <main>
    <header>
      <h1><img src="/icon.svg" width="46" height="36" alt=""/>CSI Monitor</h1>
      <nav aria-label="Views">
        <button className={!clip&&!inIQ?'selected':''} onClick={goLive}>Live</button>
        <button className={inIQ?'selected':''} onClick={()=>iqRef.current?.scrollIntoView({block:'start'})}>I/Q</button>
        <button className={clip&&!inIQ?'selected':''} onClick={()=>setLibrary(true)}>Recordings</button>
      </nav>
      <div className="actions">
        <span className={'state '+(streaming&&!freeze&&!clip?'online':'')} role="status"><i/>{state.length>24?'Offline':state}</span>
        <button disabled={!clip&&!freeze&&!s.frames.length} onClick={toggle}>{paused?(clip?'Play':'Resume'):'Pause'}</button>
        <button disabled={busy||(!s.recording&&(!streaming||!!clip||!!freeze))} className={'record '+(s.recording?'hot':'')} onClick={record}>
          <i/>{s.recording?'Stop · '+number(s.rows):'Record'}
        </button>
      </div>
    </header>
    {(error||s.error)&&<p role="alert">{error||s.error}</p>}
    {clip&&<div className="playback">
      <b>{formatTime(clip.name)}</b>
      <input aria-label="Replay position" type="range" min="0" max={duration} value={elapsed} step="0.001" onChange={ev=>{setPlaying(false);setElapsed(Number(ev.target.value))}}/>
      <span>{elapsed.toFixed(1)} / {duration.toFixed(1)} s</span>
      <button onClick={goLive}>Back to live</button>
    </div>}
    <Metrics data={data} replay={clip} cursor={cursor}/>
    <Charts frames={data.frames} end={end} isReplay={!!clip} empty={s.status}
      dropped={data.missed||0} bad={data.bad||0} rejected={data.rejected||0} iqRef={iqRef}/>
    {library&&<Library onOpen={openClip} close={()=>setLibrary(false)}/>}
  </main>
}
createRoot(document.getElementById('root')).render(<App/>)
