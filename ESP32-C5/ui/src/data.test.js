import {test} from 'node:test'
import assert from 'node:assert/strict'
import {unpack,rate,before,band} from './data.js'
test('complex amplitude, phase and DC',()=>{
 const f=unpack({iq:Array.from({length:52},()=>[3,4])})
 assert.equal(f.amplitude[26],null)
 assert.ok(Math.abs(f.amplitude[27] - 13.9794000867) < 1e-8)
 assert.ok(Math.abs(f.phase[27] - 53.1301023542) < 1e-8)
 assert.equal(band(44),'44 · 5.22 GHz')
})
test('stream rate and replay boundaries',()=>{
 const frames=[0,.05,.1,.25,.5].map(t=>({t}))
 assert.equal(rate(frames),8)
 assert.equal(before(frames,-.01),-1)
 assert.equal(before(frames,.1),2)
 assert.equal(before(frames,1),4)
})
