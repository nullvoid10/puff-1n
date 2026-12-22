const nut=`<svg viewBox="0 0 64 64"><defs><linearGradient id="ng" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#fff0a8"/><stop offset=".45" stop-color="#ffc02e"/><stop offset="1" stop-color="#e07800"/></linearGradient></defs><path fill="url(#ng)" stroke="#8a3f00" stroke-width="2.5" fill-rule="evenodd" d="M32 3 57 17.500v29L32 61 7 46.500v-29zM32 20a12 12 0 1 0 0 24 12 12 0 1 0 0-24z"/></svg>`;
const ret=`<svg viewBox="0 0 100 100" fill="none" stroke="#19f0dc" stroke-width="7"><path d="M50 6 88 28M94 50v22L56 94M44 94 12 76M6 50V28L44 6" stroke-linejoin="round"/><circle cx="50" cy="50" r="7" fill="#fff" stroke="none"/></svg>`;
export const fmt=t=>{const m=Math.floor(t/60),s=t-m*60;return m+"'"+String(Math.floor(s)).padStart(2,'0')+'"'+String(Math.floor(s*100%100)).padStart(2,'0')};
export class Hud{
  constructor(root){root.innerHTML=`<div class="hud"><div class="nuts">${nut}<b>000</b></div><div class="en">${'<i></i>'.repeat(5)}</div><div class="time"><span>0'00"00</span><small></small></div><div class="prog"><i></i></div><div class="spd"><b>0</b><span>km/h</span></div><div class="combo"><b></b><em></em></div><div class="lock">${ret}</div><div class="hop"></div><div class="tip"></div></div><div class="msg"></div>
  <div class="scr title"><div class="w"><h1>PUFF-1N</h1><h2>Skyloop Bay</h2></div><div class="go"><button id="play">Run</button><div class="keys"><span><kbd>A</kbd><kbd>D</kbd> steer</span><span><kbd>Space</kbd> jump, homing dash</span><span><kbd>Shift</kbd> boost</span><span><kbd>S</kbd> + steer: drift</span><br><span><kbd>W</kbd> accelerate</span><span><kbd>S</kbd> in air: stomp</span><span><kbd>M</kbd> mute</span><span>Gamepad works too</span></div></div></div>
  <div class="scr res"><div class="w"><h3>Launch base reached</h3><dl><dt>Time</dt><dd id="rt"></dd><dt>Best time</dt><dd id="rb"></dd><dt>Nuts</dt><dd id="rn"></dd><dt>Tricks and hits</dt><dd id="rs"></dd></dl><div class="rk"></div><div class="row"><button id="again">Run again</button></div></div></div>
  <div class="scr pause"><h3>Paused</h3><div class="row"><button id="resume">Resume</button><button id="restart" class="alt">Restart</button></div></div>
  <div class="scr load"><div class="w"><p>Growing ivy</p><div class="bar"><i></i></div></div></div>`;
    const q=s=>root.querySelector(s);Object.assign(this,{q,hud:q('.hud'),nb:q('.nuts b'),nw:q('.nuts'),en:q('.en'),seg:[...root.querySelectorAll('.en i')],tm:q('.time span'),bt:q('.time small'),pr:q('.prog i'),sp:q('.spd b'),spw:q('.spd'),cb:q('.combo'),lk:q('.lock'),ms:q('.msg'),tp:q('.tip'),hp:q('.hop')});root.addEventListener('click',e=>e.target.closest('button')?.blur());this.last={}}
  set(k,v,f){if(this.last[k]!==v){this.last[k]=v;f(v)}}
  screen(n){for(const s of['title','res','pause'])this.q('.'+s).classList.toggle('on',s===n);this.hud.classList.toggle('on',!n)}
  load(p,t){this.q('.load .bar i').style.width=(p*100)+'%';if(t)this.q('.load p').textContent=t}
  loaded(){this.q('.load').classList.add('off')}
  update(P,time,best,goal){this.set('n',P.nuts,v=>{this.nb.textContent=String(v).padStart(3,'0');this.nw.classList.remove('pop');void this.nw.offsetWidth;this.nw.classList.add('pop')});
    this.set('e',Math.round(P.energy*100),v=>{this.seg.forEach((s,i)=>s.style.setProperty('--f',Math.max(0,Math.min(1,v/20-i))));this.en.classList.toggle('full',v>=98)});
    this.tm.textContent=fmt(time);this.set('b',best,v=>this.bt.textContent=v?'Best '+fmt(v):'');this.pr.style.left=Math.min(100,P.s/goal*100)+'%';this.set('s',Math.round(P.v*3.6),v=>{this.sp.textContent=v});this.set('hot',P.boosting||P.padT>0,v=>this.spw.classList.toggle('hot',v))}
  combo(n,t){this.cb.classList.add('on');this.cb.firstChild.textContent=n>1?n+' chain':'';this.cb.lastChild.textContent=t;this.cb.classList.remove('k');void this.cb.offsetWidth;this.cb.classList.add('k')}
  comboOff(){this.cb.classList.remove('on')}
  lock(x,y,on,fresh){this.lk.classList.toggle('on',on);if(on){this.lk.style.transform=`translate(${x}px,${y}px)`;if(fresh){this.lk.classList.remove('n');void this.lk.offsetWidth;this.lk.classList.add('n')}}}
  msg(t,c=''){this.ms.className='msg '+c;this.ms.textContent=t;void this.ms.offsetWidth;this.ms.classList.add('on')}
  tip(h){this.set('tip',h||'',v=>{if(v)this.tp.innerHTML=v;this.tp.classList.toggle('on',!!v)})}
  hop(d){this.set('hop',d,v=>{this.hp.className='hop'+(v?' on '+(v>0?'r':'l'):'')})}
  result(d){this.q('#rt').textContent=fmt(d.time);this.q('#rb').textContent=fmt(d.best);this.q('#rn').textContent=d.nuts+' / '+d.total;this.q('#rs').textContent=d.score.toLocaleString('en');const r=this.q('.rk');r.textContent=d.rank;r.classList.remove('on');void r.offsetWidth;r.classList.add('on')}
}
