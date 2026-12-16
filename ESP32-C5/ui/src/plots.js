import {before,sign} from './data'
export const hues = {
  amplitude: ['#061383','#0348f7','#00a1ff','#00e8ed','#5ff5bb','#c8fa87','#fff448'],
  phase: ['#463fc1','#148aef','#17d7b3','#e5e960','#fb8743','#df368b','#463fc1'],
  i: ['#093bad','#1178f7','#7abefa','#eaf1f5','#ffbd88','#f56833','#a92916']
}
hues.q=hues.i
const colors = Object.fromEntries(Object.entries(hues).map(([m,list])=>{
  const rgb=list.map(c=>[1,3,5].map(i=>parseInt(c.slice(i,i+2),16)))
  return [m,Array.from({length:256},(_,i)=>{
    const f=i*(rgb.length-1)/255, j=Math.min(rgb.length-2,Math.floor(f))
    return rgb[j].map((v,a)=>Math.round(v+(rgb[j+1][a]-v)*(f-j)))
  })]
}))
const ink='#101936', axis='#22304d', blue='#0457ff', teal='#00aa91', coral='#e25325'
const linear = (a,b,n)=>Array.from({length:n+1},(_,i)=>a+(b-a)*i/n)
const textNum=x=>String(+x.toFixed(1)).replace('-', '−')
const rounded = (x,step)=>Math.ceil(x/step)*step
export function scales(data) {
  let maximum=0, minR=Infinity, maxR=-Infinity, maxIQ=0
  for(const f of data) {
    minR=Math.min(minR,f.r); maxR=Math.max(maxR,f.r)
    for (const val of f.amplitude) if (val>maximum) maximum=val
    for (const pair of f.iq) if (pair) maxIQ=Math.max(maxIQ,Math.abs(pair[0]),Math.abs(pair[1]))
  }
  const top=rounded(maximum||34,5)
  const half=Math.max(16,rounded(maxIQ||45,16))
  const mid=data.length ? Math.round((minR+maxR)/10)*5 : -50
  const spread=data.length?Math.max(5,rounded(Math.max(mid-minR,maxR-mid)+1,5)):10
  return {amplitude:[Math.max(0,top-20),top],phase:[-180,180],rssi:[mid-spread,mid+spread],i:[-half,half],q:[-half,half]}
}
export function geometry(w,h,kind){
  const small=w<520, fs=small?11: Math.max(12,Math.min(17,Math.round(innerWidth / 91)))
  let x=small?55:Math.round(5.1*fs), y=12
  const b=h-(small?44:Math.round(fs*3.35)), right=w-(small?16:Math.round(fs*1.35))
  let width=right-x, height=b-y
  if (kind==='plane') {
    const size=Math.min(width,height)
    x+=Math.floor((width-size)/2); y+=Math.floor((height-size)/2)
    width=size; height=size
  }
  return {x,y,width,height,fs,small}
}
function axes(ctx,g,xs,ys,xf,yf,xLabel,yLabel,grid=true) {
  const {x,y,width:w,height:h,fs}=g, y0=y+h
  ctx.lineWidth=1
  ctx.strokeStyle='#e2e8ef'
  if (grid) {
    ctx.beginPath()
    ys.forEach(v=>{ctx.moveTo(x,v.at);ctx.lineTo(x+w,v.at)})
    ctx.stroke()
  }
  ctx.strokeStyle=axis;ctx.fillStyle=ink
  ctx.font='500 '+fs+'px "Inter Variable", sans-serif'
  ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(x,y0);ctx.lineTo(x+w,y0)
  ctx.textAlign='center';ctx.textBaseline='top'
  xs.forEach(v=>{
    ctx.moveTo(v.at,y0);ctx.lineTo(v.at,y0+5)
    ctx.fillText(xf(v.v),v.at,y0+9)
  })
  ctx.fillText(xLabel,x+w/2,y0+fs+16)
  ctx.textBaseline='middle';ctx.textAlign='right'
  ys.forEach(v=>{
    ctx.moveTo(x-5,v.at);ctx.lineTo(x,v.at)
    ctx.fillText(yf(v.v),x-10,v.at)
  })
  ctx.stroke()
  ctx.save();ctx.translate(x-4.1*fs,y+h/2);ctx.rotate(-Math.PI/2)
  ctx.textAlign='center';ctx.fillText(yLabel,0,0);ctx.restore()
}
const ticks = (list,fn)=>list.map(v=>({v,at:fn(v)}))
const points = (f,mode,k)=> mode==='amplitude' || mode==='phase'?f[mode][k+26] :
  k===0 ? null : f.iq[k<0?k+26:k+25]?.[mode==='i'?0:1] ?? null

// Split elapsed time at adjacent frame midpoints, without bridging a lost stream.
function raster(ctx,g,buffer,frames,mode,domain,seconds,end) {
  const w=Math.max(1,Math.round(g.width)), n=frames.length
  if(buffer.width!==w || buffer.height!==53){buffer.width=w; buffer.height=53}
  const ink=buffer.getContext('2d'), pixels=ink.createImageData(w,53)
  const palette=colors[mode], [lo,hi]=domain
  let j=0
  for(let col=0;col<w;col++) {
    const t=end-seconds*(w-col-.5)/w
    while(j+1<n && (frames[j+1].t+frames[j].t)<2*t) j++
    const f=frames[j]
    if(!f || Math.abs(f.t-t)>.075 || t<frames[0].t-.025) continue
    for(let row=0;row<53;row++) {
      const point=points(f,mode,26-row)
      const v=point == null && mode==='amplitude' && points(f,'i',26-row)===0 ? lo : point
      if(v==null) continue
      const color=palette[Math.max(0,Math.min(255,Math.round(255*(v-lo)/(hi-lo))))]
      const a=4*(row*w+col)
      pixels.data[a]=color[0];pixels.data[a+1]=color[1];pixels.data[a+2]=color[2];pixels.data[a+3]=255
    }
  }
  ink.putImageData(pixels,0,0)
  ctx.imageSmoothingEnabled=false
  ctx.drawImage(buffer,g.x,g.y,g.width,g.height)
  ctx.fillStyle='#fff'
  ctx.fillRect(g.x,g.y+g.height*26/53,g.width,g.height/53)
}
function trace(ctx, series, color, dots=false) {
  ctx.strokeStyle=color;ctx.lineWidth=dots?2.45:1.75;ctx.lineJoin='round'
  ctx.beginPath()
  let previous=null
  for(const v of series) {
    if(v) {
      if(!previous || (v[2] && previous[2] && v[2]-previous[2]>.15)) ctx.moveTo(v[0],v[1])
      else ctx.lineTo(v[0],v[1])
    }
    previous=v
  }
  ctx.stroke()
  if(dots){
    ctx.fillStyle='white';ctx.lineWidth=1.6
    for(const v of series) if(v) {
      ctx.beginPath();ctx.arc(v[0],v[1],2.65,0,2*Math.PI);ctx.fill();ctx.stroke()
    }
  }
}
export function draw(canvas,buffer,props){
  const {kind,frames,seconds,mode,ranges,carrier,isReplay,end}=props
  const ratio=Math.min(2,window.devicePixelRatio || 1)
  const w=canvas.clientWidth,h=canvas.clientHeight
  if(w<100||h<80)return
  if(canvas.width!==Math.round(w*ratio)||canvas.height!==Math.round(h*ratio)){
    canvas.width=Math.round(w*ratio);canvas.height=Math.round(h*ratio)
  }
  const ctx=canvas.getContext('2d')
  ctx.setTransform(ratio,0,0,ratio,0,0);ctx.clearRect(0,0,w,h)
  const g=geometry(w,h,kind), x=g.x,y=g.y, W=g.width,H=g.height
  const last=frames.at(-1), time=t=>x+W*(1+(t-end)/seconds)
  const tx=ticks(linear(-seconds,0,W>880?10:W>510||seconds<=2?5:4),v=>x+W*(1+v/seconds))
  const fx=v=>v===0?(isReplay?'0 s':'Now'):textNum(v)+' s'
  if (kind==='heat'){
    ctx.fillStyle='#f0f4f9';ctx.fillRect(x,y,W,H)
    raster(ctx,g,buffer,frames,mode,ranges[mode],seconds,end)
    const ys=H>=290?linear(-26,26,13):[-26,-18,-10,-2,2,10,18,26]
    axes(ctx,g,tx,ticks(ys,v=>y+(26.5-v)*H/53),fx,sign,'Time','Subcarrier index',false)
    return
  }
  const [lo,hi] = kind==='rssi' ? ranges.rssi : kind==='frame' ?
        (mode==='amplitude' ? [0,rounded(ranges.amplitude[1],10)]: ranges[mode]) : ranges.i
  const Y=v=> y+H*(hi-v)/(hi-lo)
  const ys=ticks(linear(lo,hi,4),Y)
  if(kind==='frame'){
    const X=v=>x+(v+27)*W/54
    const label={amplitude:'Amplitude (dB)',phase:'Phase (°)',i:'I (counts)',q:'Q (counts)'}[mode]
    axes(ctx,g,ticks(W>520?linear(-26,26,13):[-26,-18,-10,0,10,18,26],X),ys,sign,textNum,'Subcarrier index',label)
    if(last)trace(ctx,linear(-26,26,52).map(v=>{
      const val=points(last,mode,v)
      return val==null?null:[X(v),Y(val)]
    }),blue,true)
  } else if (kind==='plane') {
    const X=v=>x+(v-lo)*W/(hi-lo)
    axes(ctx,g,ticks(linear(lo,hi,4),X),ys,textNum,textNum,'I (in-phase)','Q (quadrature)')
    ctx.strokeStyle='#b9c9de';ctx.lineWidth=1
    ctx.beginPath();ctx.moveTo(X(0),y);ctx.lineTo(X(0),y+H);ctx.moveTo(x,Y(0));ctx.lineTo(x+W,Y(0));ctx.stroke()
    for (const f of frames) {
      const a=points(f,'i',carrier),b=points(f,'q',carrier)
      if(a==null || b==null) continue
      ctx.globalAlpha=f===last?1:Math.max(.15,.86-(end-f.t)/seconds)
      ctx.fillStyle=f===last?coral:blue
      ctx.beginPath();ctx.arc(X(a),Y(b),f===last?4.7:2.1,0,2*Math.PI);ctx.fill()
    }
    ctx.globalAlpha=1
  } else {
    const rssi=kind==='rssi'
    axes(ctx,g,tx,ys,fx,textNum,'Time',rssi?'RSSI (dBm)':'I / Q (counts)')
    if(rssi) trace(ctx,frames.map(f=>[time(f.t),Y(f.r),f.t]),teal)
    else for(const z of ['i','q']) trace(ctx,frames.map(f=>{
      const v=points(f,z,carrier)
      return v==null?null:[time(f.t),Y(v),f.t]
    }), z==='i'?blue:coral)
  }
}

export function inspect(canvas, ev, props) {
  const {frames,end,seconds}=props, g=geometry(canvas.clientWidth,canvas.clientHeight,'heat')
  const rect=canvas.getBoundingClientRect(), left=ev.clientX-rect.left, top=ev.clientY-rect.top
  const x=(left-g.x)/g.width,y=(top-g.y)/g.height
  if(x<0 || x>1 || y<0 || y>=1 || !frames.length) return null
  const t=end-(1-x)*seconds, i=before(frames,t)
  const f=(i<0 || (frames[i+1] && frames[i+1].t-t<t-frames[i].t))?frames[i+1]:frames[i]
  const k=26-Math.floor(y*53)
  if(!f || Math.abs(t-f.t)>.075 || k===0) return null
  const a=points(f,'i',k), b=points(f,'q',k)
  if(a==null) return null
  return {left,top,k,a,b,r:f.r,n:f.n,amp:f.amplitude[k+26],phase:f.phase[k+26]}
}
