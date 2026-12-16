export const indices = Array.from({length: 52}, (_, i) => i < 26 ? i - 26 : i - 25)
export const sign = n => n > 0 ? '+' + n : String(n).replace('-', '−')
export const number = n => n.toLocaleString('en-US')
export const band = ch => ch ? ch+' · '+((ch > 14 ? 5000 : 2407) + ch*5)/1000+' GHz' : '—'
export const formatTime = val => {
  const d = new Date(Date.UTC(+val.slice(4,8), +val.slice(8,10)-1, +val.slice(10,12),
    +val.slice(13,15), +val.slice(15,17), +val.slice(17,19)))
  return d.toLocaleString(undefined, {month:'short', day:'numeric', year:'numeric', hour:'2-digit', minute:'2-digit', second:'2-digit', hour12:false})
}
export function unpack(f) {
  const amplitude = new Array(53).fill(null), phase = new Array(53).fill(null)
  for (let j=0; j<52; j++) {
    const pair = f.iq[j]
    if (!pair) continue
    const [re, im] = pair, k = indices[j] + 26
    const norm = Math.hypot(re,im)
    if (!norm) continue
    amplitude[k] = 20 * Math.log10(norm)
    phase[k] = Math.atan2(im,re) * 180/Math.PI
  }
  return {...f, amplitude, phase}
}
export function before(frames, t) {
  let lo=0, hi=frames.length
  while (lo<hi) {
    const mid = (lo+hi) >> 1
    if (frames[mid].t <= t) lo=mid+1
    else hi=mid
  }
  return lo-1
}
export function rate(frames) {
  if (frames.length<2) return null
  const last=frames.at(-1), i=Math.max(0, before(frames,last.t-3))
  const dt=last.t-frames[i].t
  return dt > .3 ? (frames.length-1-i)/dt : null
}
export async function api(path, method='GET') {
  const r=await fetch('/api/'+path, {method, headers:{'X-CSI':'1'}, cache:'no-store',signal:AbortSignal.timeout(15000)})
  if (!r.ok) throw new Error('Request failed ('+r.status+')')
  return r.json()
}
export async function download(name, ext='csv') {
  const r=await fetch('/api/'+ext+'?name='+encodeURIComponent(name), {headers:{'X-CSI':'1'}})
  if (!r.ok) throw new Error('Download failed')
  const url=URL.createObjectURL(await r.blob()), a=document.createElement('a')
  a.href=url
  a.download=name.slice(0,-3)+ext
  a.click()
  setTimeout(()=> URL.revokeObjectURL(url), 5000)
}
