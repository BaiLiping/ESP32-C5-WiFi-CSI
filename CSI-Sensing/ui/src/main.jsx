import React,{useEffect,useRef,useState} from 'react'
import {createRoot} from 'react-dom/client'
import {Info,Play,ChevronDown,X,Download} from 'lucide-react'
import '@fontsource-variable/inter'
import './style.css'
import {Timeline,Tones} from './Plots'
import {api,asDate,clock,multiplier,useFeed} from './feed'

function Wave(){
  return <svg viewBox="0 0 84 54" className="wave" aria-hidden="true"><path d="M3 32C12 32 10 20 16 20S23 38 29 38 35 6 42 6 49 46 56 46 61 19 68 19 74 31 81 31" fill="none" stroke="currentColor" strokeWidth="5.6" strokeLinecap="round"/></svg>
}
function Status({data,review}){
  const cue=data.mode && data.cues.find(c=>data.elapsed<c[1])
  const text={Quiet:'No sustained change in the link',Motion:'Sustained change in the link',Calibrating:'Learning the quiet level',Offline:'Check the monitor and USB connection','Low data':'Waiting for enough fresh samples'}
  const name=cue?cue[3]:review?'Saved view':data.state
  const desc=cue?cue[4]:review?asDate(data.name):text[data.state]
  const left=cue?Math.ceil(cue[1]-data.elapsed):Math.ceil(12-data.elapsed)
  return <div className={'summary '+((cue?cue[2]==='wave':data.state==='Motion')?'moving':'')+(cue?' guided':'')}>
    <div className="verdict"><Wave/><div><h2 aria-live="polite">{name}</h2><p>{desc}</p></div></div>
    <dl><dt>{cue?'Time left':'Motion score'}</dt><dd>{cue?left+' s':multiplier(data.score)}</dd></dl>
    <dl><dt>Events</dt><dd>{data.count??'—'}</dd></dl>
    <dl><dt>CSI rate</dt><dd>{data.rate?Math.round(data.rate)+' Hz':'—'}</dd></dl>
    {cue&&<progress value={data.elapsed-cue[0]} max={cue[1]-cue[0]} aria-label="Current cue progress"/>}
  </div>
}
function Events({data,select}){
  const rows=data.events.slice(-10).reverse()
  return <section className="events"><h3>Recent events</h3>
   <div className="scroll"><table><thead><tr><th>Time</th><th>Duration</th><th>Peak</th></tr></thead>
    <tbody>{rows.map(e=><tr key={e.start} onPointerEnter={()=>select(e.start)} onPointerLeave={()=>select(null)}>
      <td>{clock(e.start+data.offset)}</td><td>{e.end==null?(data.online&&!data.saved_utc?'Ongoing':'Open'):((e.end-e.start).toFixed(1)+' s')}{e.interrupted?'*':''}</td>
      <td>{multiplier(e.peak)}</td></tr>)}</tbody>
    </table>{!rows.length&&<p>No motion events yet.</p>}</div>
  </section>
}

function Result({data,close}){
  const r=data.result
  const hits=r.waves.filter(w=>w.hit).length
  return <aside className="result">
    <div><strong>{r.valid?hits+' of 2 movement cues matched':'Inconclusive test'}</strong>
    <p>{!r.valid?'Repeat with a stable link and stay still during calibration. ':''}
    {r.quiet_motion} of {r.quiet_checks} scheduled quiet checks flagged motion. Peaks in the two response windows were {multiplier(r.waves[0].peak)} and {multiplier(r.waves[1].peak)}.</p>
    {r.valid && <p>{r.waves.map((w,i)=>'Cue '+(i+1)+(w.hit?' matched after '+w.delay.toFixed(2)+' s':' missed')).join('　·　')}</p>}
    <small>Timing is relative to each cue. Continued movement and the detector’s settling time can contribute to the quiet count.</small></div>
    {close&&<button className="icon" aria-label="Dismiss result" onClick={close}><X/></button>}
  </aside>
}
function Modal({title,children,close}){
  const ref=useRef()
  useEffect(()=>{ref.current.showModal()},[])
  return <dialog aria-label={title} ref={ref} onClose={close}>
   <div className="row"><h2>{title}</h2><button className="icon" aria-label="Close dialog" onClick={close}><X/></button></div>{children}
  </dialog>
}

function Guide({close,begin,online}){
  return <Modal title="Guided motion test" close={close}>
    <p>Set the board on a stable surface. Keep the antenna in place. Follow two short movement cues over 44 seconds.</p>
    <ol><li><b>Stay still</b> while the receiver measures the quiet link.</li>
    <li><b>Wave your hand</b> about 20–50 cm from the antenna when the orange cue appears.</li>
    <li><b>Stop</b> when the cue changes. Repeat once and stay still for the final check.</li></ol>
    <p>The app saves the scores and cue times on this laptop. Leave this tab visible throughout the test.</p>
    <button className="primary start" disabled={!online} onClick={begin}><Play fill="currentColor"/>{online?'Start 44 s test':'Waiting for live CSI'}</button>
  </Modal>
}

function Library({close,open,allow}){
  const [files,list]=useState(null), [error,setError]=useState('')
  useEffect(()=>{api('sessions').then(list).catch(e=>setError(e.message))},[])
  async function save(){
    try{const x=await api('save','POST');list(a=>[x.saved,...(a||[])])}catch(e){setError(e.message)}
  }
  async function load(name,download=false){
    try{
      const data=await api('session/'+name)
      if(!download){open(data);return}
      const url=URL.createObjectURL(new Blob([JSON.stringify(data)],{type:'application/json'}))
      const a=document.createElement('a');a.href=url;a.download=name;a.click()
      setTimeout(()=>URL.revokeObjectURL(url),4000)
    }catch(e){setError(e.message)}
  }
  return <Modal title="Sessions" close={close}>
    <p>Guided tests save automatically. You can also save up to two minutes of recent scores, subcarrier changes and events.</p>
    <button disabled={!allow} onClick={save}>Save live window</button>
    {error&&<p role="alert">{error}</p>}
    {files?.length===0&&<p>No sessions yet.</p>}
    {files?.map(name=><div className="file" key={name}>
      <div><b>{name.startsWith('trial')?'Guided test':'Live window'}</b><small>{asDate(name)}</small></div>
      <button onClick={()=>load(name)}>Review</button><button aria-label={'Download '+name} onClick={()=>load(name,true)}><Download size={18}/> JSON</button>
    </div>)}
  </Modal>
}

function App(){
 const live=useFeed()
 const [review,setReview]=useState(null), [modal,setModal]=useState(location.hash==='#guide'?'guide':null)
 const [seconds,setSeconds]=useState(60), [help,setHelp]=useState(false),[focus,select]=useState(null)
 const [error,setError]=useState('')
 const d=review||live
 const close=()=>{setModal(null);if(location.hash==='#guide')history.replaceState(null,'','/')}
 const command=async verb=>{
   try{
    await api(verb,'POST');setError('');close();setReview(null)
    if(verb==='trial')setSeconds(60)
   }catch(e){setError(e.message)}
 }
 useEffect(()=>{if(live?.mode && modal==='guide')close()},[live?.mode])
 const liveOK=!!live?.online
 const goLive=()=>{setReview(null);close();history.replaceState(null,'','/')}
 const showSession=file=>{
   setReview(file);setSeconds(file.trial?60:120);setModal(null)
   history.replaceState(null,'','/#session/'+file.name)
 }
 useEffect(()=>{
   const name=location.hash.match(/^#session\/((?:trial|window)_[0-9_]+Z\.json)$/)?.[1]
   if(name)api('session/'+name).then(showSession).catch(()=>setError('This local session was not found.'))
 },[])
 if(!live)return <main><p>Connecting to CSI Monitor…</p></main>
 return <main>
  <header>
    <h1><img src="/icon.svg" alt=""/>CSI Sensing</h1>
    <nav><button className={!review?'on':''} onClick={goLive}>Live</button>
      <button disabled={!!live.mode} className={review?'on':''} onClick={()=>setModal('library')}>Sessions</button></nav>
    <span className={'signal '+(liveOK&&!review?'ok':'')}><i/>{review?'Saved':liveOK?'Streaming':'Offline'}</span>
    {live.mode?<button onClick={()=>command('cancel')}>Cancel test</button>:review?<button className="primary" onClick={goLive}>Back to live</button>:
    <button className="primary" onClick={()=>setModal('guide')}><Play size={22} fill="currentColor"/> Guided test</button>}
  </header>
  <Status data={d} review={!!review}/>
  {d.result&&<Result data={d} close={review?null:()=>command('dismiss')}/>}
  {d.mode&&<div className="cue" role="status">{d.mode==='trial'?'Guided test':'Quiet calibration'} · {Math.ceil((d.mode==='trial'?44:15)-d.elapsed)} s remaining　·　Next · {d.cues.find(c=>c[0]>d.elapsed && (d.mode==='trial'||c[0]<15))?.[3] || 'Results'}</div>}
  {d.unstable&&!d.mode&&<aside>The baseline varied substantially. Calibrate again while everything is still.</aside>}
  {error&&<aside role="alert">{error}</aside>}
  {d.notice&&!d.mode&&<aside>{d.notice}<button className="icon" aria-label="Dismiss notice" onClick={()=>command('dismiss')}><X/></button></aside>}
  <section className="middle">
   <div className="row">
    <h2>Motion over time <button className="icon" aria-label="About motion sensing" aria-expanded={help} onClick={()=>setHelp(!help)}><Info/></button></h2>
    <div className="tools">
      {!review&&<button disabled={!liveOK||!!d.mode} onClick={()=>command('calibrate')}>Calibrate</button>}
      {d.trial ? <span className="timelabel">Seconds from start</span> : <label><select aria-label="Time window" value={seconds} onChange={ev=>setSeconds(+ev.target.value)}>
       {[15,30,60,120].map(v=><option key={v} value={v}>{v} s</option>)}</select><ChevronDown size={20}/></label>}
    </div>
   </div>
   {help&&<aside className="help">The score compares one second of normalized CSI amplitude variation with the quiet baseline. Two consecutive scores at or above {d.motion_on ?? 1}× start an event. Three below {d.motion_off ?? 0.68}× end it. The bars show each tone’s middle 50% spread as a percentage of the packet mean. Movement, changes to the antenna and radio interference can all change the link. A quiet reading cannot establish that the room is empty. {d.threshold?'The baseline is '+(d.threshold*100).toFixed(2)+'% ('+(d.calibrated?'guided':'automatic')+').':''}</aside>}
   <Timeline data={d} seconds={seconds} focus={focus}/>
   <div className="legend"><span><i/>Score</span><span><i/>Threshold {d.motion_on ?? 1}×</span><span><i/>Motion</span>{d.trial&&<span><i/>Wave cue</span>}</div>
  </section>
  <div className="split">
    <section><h3>Subcarrier changes</h3><Tones tones={d.tones}/></section>
    <Events data={d} select={select}/>
  </div>
  <footer><span>ESP32-C5　·　{d.channel?'Ch '+d.channel+'　·　'+(((d.channel>14?5000:2407)+5*d.channel)/1000)+' GHz　·　':''}52 subcarriers</span><span>Local processing</span></footer>
  {modal==='guide'&&<Guide close={close} begin={()=>command('trial')} online={liveOK}/>}
  {modal==='library'&&<Library close={close} allow={!!live.points.length&&liveOK} open={showSession}/>}
 </main>
}
createRoot(document.getElementById('root')).render(<App/>)
