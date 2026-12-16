import {useEffect,useState} from 'react'
export async function api(route, method='GET') {
  const res=await fetch('/api/'+route,{method,headers:{'X-Sensing':'1'}, cache:'no-store',signal:AbortSignal.timeout(6000)})
  if(!res.ok) throw Error(res.status===409?'Wait for a live signal and try again.':'Unable to load sensing data.')
  return res.json()
}
export function useFeed(){
  const [data,setData]=useState(null)
  useEffect(()=>{
    let closed=false,timer
    async function read(){
      let delay=150
      try{
        const s=await api('live')
        if(!closed)setData(s)
      }catch{
        if(!closed)setData({online:false,source:'Server disconnected',state:'Offline',points:[],events:[],tones:[]})
        delay=1000
      }
      if(!closed)timer=setTimeout(read,delay)
    }
    read()
    return ()=>{closed=true;clearTimeout(timer)}
  },[])
  return data
}
export const clock=t=>new Date(t*1000).toLocaleTimeString('en-GB',{hour12:false})
export const asDate=name=>{
  const [,date,t]=name.split('_')
  return new Date(Date.UTC(+date.slice(0,4),+date.slice(4,6)-1,+date.slice(6),+t.slice(0,2),+t.slice(2,4),+t.slice(4))).toLocaleString(undefined,{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:false})
}
export const multiplier=n=>n==null?'—':n.toFixed(1)+'×'
