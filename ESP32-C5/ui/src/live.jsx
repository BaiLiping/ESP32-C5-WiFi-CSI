import {useEffect, useState} from 'react'
import {api,unpack,before} from './data.js'

export function useStream() {
  const [snapshot,setSnapshot]=useState({status:'Connecting',frames:[]})
  useEffect(()=>{
    let timer, closed=false, session=-1, frames=[]
    async function next() {
      let delay=100
      try {
        const batch=await api('live?session='+session+'&after='+(frames.at(-1)?.n || 0))
        if (closed) return
        if (batch.session!==session) {
          session=batch.session
          frames=[]
        }
        if (batch.frames.length) {
          frames=frames.concat(batch.frames.map(unpack))
          const i=before(frames,frames.at(-1).t-61)
          if (i>=0 || frames.length>9600) frames=frames.slice(Math.max(i+1,frames.length-9600))
        }
        setSnapshot({...batch,frames})
      } catch {
        if (closed) return
        setSnapshot({status:'Monitor offline. Run ./start.sh',frames:[]})
        delay=1500
      }
      timer=setTimeout(next,delay)
    }
    next()
    return ()=>{ closed=true; clearTimeout(timer) }
  },[])
  return snapshot
}
