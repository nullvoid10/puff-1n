import {buildTrack} from '../src/track.js';import {buildLayout} from '../src/layout.js';import {Player} from '../src/player.js';import {makeBot} from '../src/bot.js';
const T=buildTrack();
for(const [name,opt] of [['skilled',{skill:1}],['noboost',{skill:1,boost:false}],['beginner(no jump/boost)',{skill:0,boost:false}]]){const L=buildLayout(T),P=new Player(T,L),bot=makeBot(P,L,T,opt);const I={};let t=0,deaths=0,mx=0,seg='';const log=[],ev={};let got=0,maxH=0;
 while(t<240&&P.s<L.goal){bot(I);const tg=[...L.drones];P.findLock(tg);P.step(1/120,I);if(Math.round(t*120)%2){I.jumpP=0}
  for(const n of L.nuts)if(!n.got&&Math.abs(n.s-P.s)<2&&Math.hypot(n.x-P.x,n.h-P.h-1.1)<2.4){n.got=1;got++;P.nuts++;P.gain(.012)}
  for(const p of L.pads)if(Math.abs(p.s-P.s)<2.5&&Math.abs(p.x-P.x)<2.6&&P.h<1&&P.padT<=0){P.padT=.9;P.v=Math.max(P.v,80);P.gain(.05)}
  for(const [e,d] of P.ev){ev[e]=(ev[e]||0)+1;if(e==='homehit')d.dead=1;if(e==='splash'){deaths++;log.push('DEATH@'+P.s.toFixed(0));P.reset(Math.max(...L.gates.filter(g=>g.s<P.s).map(g=>g.s),20),30)}}P.ev.length=0;
  const g=T.segAt(P.s);if(g.tag!==seg){seg=g.tag;log.push(`${seg}:${t.toFixed(1)}s@${P.v.toFixed(0)}`)}mx=Math.max(mx,P.v);maxH=Math.max(maxH,P.h);t+=1/120}
 console.log('==',name,'time',t.toFixed(1),'avg',(P.s/t).toFixed(0),'max',mx.toFixed(0),'nuts',got+'/'+L.nuts.length,'deaths',deaths,'maxH',maxH.toFixed(1));console.log(log.join(' '));console.log(JSON.stringify(ev))}
