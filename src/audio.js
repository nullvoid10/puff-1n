// Web Audio: decoded one-shots, seamless layered loops driven by speed, ducking and simple panning.
export class Audio{
  constructor(){this.b={};this.l={};this.muted=false;this.ready=false}
  async load(){try{this.m=await(await fetch('./audio/manifest.json')).json()}catch{this.m={}}this.raw={};await Promise.all(Object.entries(this.m).map(async([k,v])=>{try{this.raw[k]=await(await fetch('./audio/'+v.file)).arrayBuffer()}catch{}}))}
  async start(){if(this.ctx){this.ctx.resume();return}const c=this.ctx=new AudioContext({latencyHint:'interactive'});c.resume();const lim=c.createDynamicsCompressor();lim.threshold.value=-9;lim.ratio.value=6;lim.attack.value=.004;lim.release.value=.18;this.out=c.createGain();this.out.gain.value=this.muted?0:.9;this.out.connect(lim).connect(c.destination);this.g={};for(const [n,v] of Object.entries({music:.52,amb:.8,sfx:.9,voice:.9})){const g=c.createGain();g.gain.value=v;if(n==='music'){const f=this.mf=c.createBiquadFilter();f.type='lowpass';f.frequency.value=18000;f.Q.value=.4;g.connect(f).connect(this.out)}else g.connect(this.out);this.g[n]=g}this.gv={music:.52,amb:.8,sfx:.9,voice:.9};
    await Promise.all(Object.entries(this.raw).map(async([k,v])=>{try{this.b[k]=await c.decodeAudioData(v)}catch(e){console.warn('audio',k)}}));this.raw={};this.ready=true;for(const n of['amb_ocean','amb_wind_birds','wind_speed','motor_loop','boost_loop','grind_loop','drift_loop','waterfall_loop','drone_hum'])this.loop(n,0);this.set('amb_ocean',.7);this.set('amb_wind_birds',.6)}
  loop(n,g=0){if(!this.b[n]||this.l[n])return;const c=this.ctx,s=c.createBufferSource(),G=c.createGain(),m=this.m[n];s.buffer=this.b[n];s.loop=true;if(m.loopEnd){s.loopStart=m.loopStart||0;s.loopEnd=m.loopEnd}G.gain.value=0;s.connect(G).connect(this.g[m.group]||this.g.sfx);s.start(0,m.loopStart||0);this.l[n]={s,G,g:m.gain??1};this.set(n,g)}
  set(n,v,rate){const l=this.l[n];if(!l)return;l.G.gain.setTargetAtTime(v*l.g,this.ctx.currentTime,.06);if(rate)l.s.playbackRate.setTargetAtTime(rate,this.ctx.currentTime,.06)}
  play(n,{gain=1,rate=1,pan=0,delay=0}={}){if(!this.ready||!this.b[n])return;const c=this.ctx,s=c.createBufferSource(),G=c.createGain(),m=this.m[n];s.buffer=this.b[n];s.playbackRate.value=rate;G.gain.value=gain*(m.gain??1);let o=s.connect(G);if(pan){const p=c.createStereoPanner();p.pan.value=pan;o=o.connect(p)}o.connect(this.g[m.group]||this.g.sfx);s.start(c.currentTime+delay);return s}
  music(n){if(!this.ready)return;if(this.cur){const l=this.l[this.cur];if(this.cur===n)return;l&&l.G.gain.setTargetAtTime(0,this.ctx.currentTime,.4)}this.loop(n,1);this.set(n,1);this.cur=n}
  voice(n){const t=this.ctx?.currentTime||0;if(t<(this.vt||0))return;this.vt=t+.5;this.play(n,{rate:.96+Math.random()*.1})}
  duck(v,t=.3){if(this.g)this.g.music.gain.setTargetAtTime(this.gv.music*v,this.ctx.currentTime,t)}
  bright(k){this.mf&&this.mf.frequency.setTargetAtTime(1800*Math.pow(10,Math.min(1,k)),this.ctx.currentTime,.25)}
  pause(p){if(!this.ctx)return;p?this.ctx.suspend():this.ctx.resume()}
  mute(){this.muted=!this.muted;if(this.out)this.out.gain.setTargetAtTime(this.muted?0:.9,this.ctx.currentTime,.03);return this.muted}
}
