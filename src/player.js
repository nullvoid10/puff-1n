// Curvilinear momentum physics on the track frame. Deterministic fixed step (120 Hz).
import * as THREE from 'three/webgpu';
import {LANES} from './layout.js';
const clamp=(v,a,b)=>v<a?a:v>b?b:v, damp=(a,b,k,dt)=>a+(b-a)*(1-Math.exp(-k*dt));
export const TUNE={top:54,accel:26,boostTop:88,boostAccel:95,padSpeed:90,brake:58,drag:.16,slope:17,steer:15,steerK:9,jump:16.2,gUp:36,gDown:54,gapG:12.5,gapV:14.2,drain:.23,edge:6.05};
export class Player{
  constructor(T,L){this.T=T;this.L=L;this.o={p:new THREE.Vector3(),f:new THREE.Vector3(),u:new THREE.Vector3(),r:new THREE.Vector3(),curv:0};this.ev=[];this.reset(20);this.nuts=0;this.score=0;this.combo=0;this.energy=.4;this.deaths=0}
  emit(t,d){this.ev.push([t,d])}
  reset(s,v=0){Object.assign(this,{s,x:0,h:0,v,vx:0,vh:0,mode:'run',air:0,lane:1,hopT:0,hopFrom:0,boosting:false,padT:0,drift:0,driftDir:0,driftCharge:0,scrape:0,inv:0,dj:true,airBoost:true,spin:0,trick:0,target:null,lock:null,fall:0,dead:false,coyote:0,jumpBuf:0,hurtT:0,stomp:false,control:true,combo:0,comboT:0,pitchV:0,gapJump:false,jumped:false,boostLatch:false,boostCd:0,trickKind:0,trickRep:0});this.world();this.keep()}
  keep(){this.ps=this.s;this.px=this.x;this.ph=this.h}
  world(){const T=this.T;T.sample(this.s,this.o);const o=this.o;this.pos=(this.pos||new THREE.Vector3()).copy(o.p).addScaledVector(o.r,this.x).addScaledVector(o.u,this.h);return this.pos}
  gain(e){this.energy=clamp(this.energy+e,0,1)}
  addCombo(p){this.combo++;this.comboT=2.6;this.score+=p*Math.min(8,this.combo)}
  laneOk(l,s){for(const [k,a,b] of this.L.railBreaks)if(k===l&&s>a&&s<b)return false;return true}
  breakAhead(r){if(this.mode!=='rail')return null;for(const [k,a,b] of this.L.railBreaks)if(k===this.lane&&a>this.s&&a<this.s+r){const at=(a+b)/2,ok=l=>LANES[l]!==undefined&&this.laneOk(l,at)&&this.laneOk(l,a+1);return {d:a-this.s,at:a,dir:ok(k+1)?1:ok(k-1)?-1:0}}return null}
  nearestLane(){let b=0;for(let i=1;i<3;i++)if(Math.abs(LANES[i]-this.x)<Math.abs(LANES[b]-this.x))b=i;return b}
  bounce(vh=14){this.mode='air';this.vh=vh;this.dj=true;this.airBoost=true;this.target=null;this.stomp=false;this.air=.05;this.fall=0;this.gapJump=!!this.T.segAt(this.s).gap;this.trickRep=0}
  hurt(){if(this.inv>0||this.dead)return;this.inv=2.2;this.hurtT=.6;this.v*=.42;this.combo=0;const lost=Math.min(this.nuts,Math.max(5,Math.floor(this.nuts*.4)));this.nuts-=lost;this.emit('hurt',{lost});if(this.mode==='run'){this.mode='air';this.vh=8;this.air=.1}}
  step(dt,I){
    this.keep();
    const T=this.T,K=TUNE,o=this.o,seg=T.segAt(this.s);this.seg=seg;const gap=!!seg.gap,rail=!!seg.rail;
    if(this.dead)return;const ctl=this.control;const ix=ctl?I.x:0;let thr=ctl?I.y:0;
    this.inv=Math.max(0,this.inv-dt);this.hurtT=Math.max(0,this.hurtT-dt);this.padT=Math.max(0,this.padT-dt);this.boostCd-=dt;this.comboT-=dt;if(this.comboT<0)this.combo=0;
    if(ctl&&I.jumpP)this.jumpBuf=.12;else this.jumpBuf-=dt;
    T.sample(this.s,o);
    // ---- homing flight
    if(this.mode==='homing'){const t=this.target;if(!t||t.dead){this.mode='air'}else{const ds=t.s-this.s,dx=t.x-this.x,dh=(t.h)-this.h,d=Math.hypot(ds,dx,dh),sp=Math.max(105,this.v+45)*dt;this.spin+=dt*26;if(d<=sp+1.0){this.s=t.s;this.x=t.x;this.h=Math.max(t.h,.1);this.emit('homehit',t);this.bounce(t.air?15:13.5);this.v=clamp(Math.max(this.v,50),0,K.boostTop);this.gain(.08)}else{const k=sp/d;this.s+=ds*k;this.x+=dx*k;this.h+=dh*k;if(ds<-3)this.mode='air'}this.world();return}}
    // ---- boost
    const wants=ctl&&I.boost&&this.energy>.001;if(ctl&&I.boostP&&this.boostCd<=0){if(this.energy>.10&&(this.mode!=='air'||this.airBoost)){this.boostCd=.35;this.energy-=.10;this.v=Math.max(this.v,Math.min(K.boostTop,Math.max(this.v+14,62)));this.emit('boost');this.boostLatch=true;if(this.mode==='air'){this.airBoost=false;this.vh=Math.max(this.vh,3)}}else this.emit('noboost')}
    if(!I.boost||this.energy<=.001)this.boostLatch=false;this.boosting=!!(wants&&this.boostLatch);if(this.boosting){this.energy=Math.max(0,this.energy-K.drain*dt)}
    // ---- longitudinal
    const fy=o.f.y;const grounded=this.mode!=='air';
    const inside=this.mode==='run'&&Math.abs(o.curv)>.004&&this.x*Math.sign(o.curv)>1.8;this.inside=inside;const top=this.boosting?K.boostTop:this.padT>0?K.padSpeed:K.top+(inside?6:0); // the inside line is faster
    if(this.boosting||this.padT>0)this.v+=clamp(top-this.v,-20*dt,K.boostAccel*dt);
    else if(thr>0){if(this.v<top)this.v+=K.accel*(1-.55*this.v/top)*dt*(this.v<18?1.7:1);else this.v-=(this.v-top)*.42*dt}
    else if(thr<0&&grounded&&!rail&&!this.drift)this.v=Math.max(0,this.v-K.brake*dt);
    else this.v-=this.v*K.drag*dt*(grounded?1:.3);
    if(grounded)this.v-=fy*K.slope*dt*(fy>0?.75:1.15);
    if(seg.kind!=='run'){this.v=Math.max(this.v,46)}            // loops and corkscrews never stall
    if(rail&&grounded)this.v=Math.max(this.v,damp(this.v,60,1.2,dt));
    if(this.gapJump&&this.v>66&&!this.boosting)this.v+=(66-this.v)*1.6*dt;   // hang time over the gaps
    this.v=clamp(this.v,0,104);
    this.s+=this.v*dt;
    // ---- drift
    const turning=Math.abs(ix)>.3;const withCurve=Math.abs(o.curv)>.002&&Math.sign(ix)===Math.sign(o.curv);if(this.mode==='run'&&ctl&&I.down&&turning&&this.v>26&&(this.drift||withCurve)){if(!this.drift){this.drift=1;this.driftDir=Math.sign(ix);this.emit('drift')}}else if(this.drift&&(!I.down||this.mode!=='run'||this.v<18)){if(this.driftCharge>.6&&this.mode==='run'){const c=(this.driftCharge-.6)/.4;this.v=Math.max(this.v,Math.min(86,this.v+4+16*c));this.gain(.04+.16*c);this.emit('driftboost',c);this.padT=Math.max(this.padT,.15+.3*c)}this.drift=0;this.driftCharge=0}
    if(this.drift){if(withCurve)this.driftCharge=Math.min(1,this.driftCharge+dt*.72);if(this.driftCharge>.6&&!this.ready){this.ready=true;this.emit('driftready')}}else this.ready=false;
    // ---- lateral
    if(this.mode==='rail'){
      if(this.hopT>0){this.hopT-=dt;const t=1-Math.max(0,this.hopT)/.26;this.x=this.hopFrom+(LANES[this.lane]-this.hopFrom)*(t*t*(3-2*t));this.h=.35+Math.sin(t*Math.PI)*1.5;if(this.hopT<=0){this.h=.35;this.emit('railon')}}
      else{this.x=damp(this.x,LANES[this.lane],14,dt);let d=(ctl?(I.right?1:0)-(I.left?1:0):0);const w=this.breakAhead(46);this.warn=w;if(!d&&w&&this.assist&&w.d<this.v*.3)d=w.dir;if(d&&LANES[this.lane+d]!==undefined){this.hopFrom=this.x;this.lane+=d;this.hopT=.26;this.emit('railhop',d)}
        else if(!this.laneOk(this.lane,this.s)){this.mode='air';this.vh=0;this.air=0;this.coyote=.12}}
      this.vx=0;
    }else{
      const cent=-o.curv*this.v*this.v*(this.drift?.15:.62)*(this.mode==='run'?1:.0);const want=ix*(K.steer+this.v*.05)*(this.drift?1.18:1)*(this.mode==='air'?.85:1)*Math.min(1,this.v/14);
      this.vx=damp(this.vx,want+cent*.11,this.mode==='air'?6:K.steerK,dt);this.x+=this.vx*dt;
      this.scrape=0;if(!gap||this.h>1){const e=K.edge;if(Math.abs(this.x)>e){const sg=Math.sign(this.x);if(this.h<1.4){this.scrape=Math.min(1,Math.abs(this.vx)/9+.25);if(this.vx*sg>5&&this.mode==='run')this.emit('bump',sg);this.v-=this.v*.34*dt}this.x=sg*e;this.vx=Math.min(0,this.vx*sg)*sg-sg*.8}}
      this.x=clamp(this.x,-8,8);
    }
    // ---- vertical
    const seg2=T.segAt(this.s),gap2=!!seg2.gap,rail2=!!seg2.rail;
    if(this.mode==='run'){this.h=0;this.air=0;this.dj=true;this.airBoost=true;this.coyote=.1;
      if(gap2){this.mode='air';this.vh=this.v>30?K.gapV:4;this.air=0;this.gapJump=true;this.emit('ramp')}
      else if(rail2)this.toRail();
      else if(this.jumpBuf>0){this.mode='air';this.vh=K.jump;this.jumpBuf=0;this.air=0;this.jumped=true;this.coyote=0;this.drift=0;this.driftCharge=0;this.emit('jump')}}
    else if(this.mode==='rail'){if(!rail2){this.mode='run';this.h=0;this.emit('railoff')}else if(this.jumpBuf>0&&this.hopT<=0){this.mode='air';this.vh=K.jump*.95;this.jumpBuf=0;this.jumped=true;this.air=0;this.coyote=0;this.dj=true;this.airBoost=true;this.emit('jump')}}
    else if(this.mode==='air'){this.air+=dt;this.coyote-=dt;
      const float=gap2||this.gapJump;let g=this.vh>0?(this.jumped&&!I.jump&&!float?K.gUp*1.75:K.gUp):K.gDown;if(float)g=this.vh>-9?K.gapG:26;
      if(ctl&&I.downP&&!this.stomp&&this.air>.12&&!gap2){this.stomp=true;this.vh=-58;this.emit('stompstart')}
      if(this.stomp){this.vh=-62;this.v=Math.max(this.v*.995,10)}else this.vh-=g*dt;
      if(this.jumpBuf>0&&this.air>.09){const jb=this.jumpBuf;this.jumpBuf=0;if(this.lock&&!this.lock.dead){this.mode='homing';this.target=this.lock;this.emit('homing');this.world();return}
        if(this.coyote>0){this.vh=K.jump;this.emit('jump');this.coyote=0;this.jumped=true}
        else if(this.dj&&this.air<.34&&!this.gapJump){this.jumpBuf=jb} // too early for a trick: keep the press buffered
        else if(this.dj){this.dj=false;this.vh=Math.max(this.vh,float?9.5:13.2);this.v=Math.min(Math.max(this.v,K.top*.8)+5,96);this.trick=.62;this.trickKind=(this.trickKind??0)+1;this.gain(.07/(1+this.trickRep));this.addCombo(100>>Math.min(4,this.trickRep));this.trickRep++;this.emit('trick',this.trickKind)}}
      const pre=this.h;this.h+=this.vh*dt;this.spin+=dt*(this.jumped?17:0);
      if(rail2){if(this.h<=.45&&this.vh<=0){const l=this.nearestLane();if(this.h>-1.6&&this.laneOk(l,this.s)&&Math.abs(LANES[l]-this.x)<2.6){this.toRail(l)}else if(this.h<-1.6)this.fall+=dt}}
      else if(gap2){if(this.h<-2)this.fall+=dt}
      else if(this.h<=0&&this.vh<=0){if(pre>-2.4&&this.fall<.25){const hard=this.stomp||this.vh<-26;if(this.trick>.22){this.combo=0;this.v*=.86;this.emit('fumble')}this.emit('land',{hard,stomp:this.stomp,vh:this.vh});this.mode='run';this.h=0;this.vh=0;this.jumped=false;this.stomp=false;this.gapJump=false;this.trick=0;this.fall=0}else this.fall+=dt}}
    this.trick=Math.max(0,this.trick-dt);
    this.world();
    if(this.fall>0&&(this.pos.y<.3||this.fall>2.2)){this.dead=true;this.emit('splash',this.pos.clone())}
    if(this.s>T.length-12){this.s=T.length-12;this.v=0}
  }
  toRail(l){this.lane=l??this.nearestLane();if(l===undefined&&!this.laneOk(this.lane,this.s))this.lane=1;this.mode='rail';this.h=.35;this.vh=0;this.hopT=0;this.jumped=false;this.stomp=false;this.gapJump=false;this.fall=0;this.dj=true;this.airBoost=true;this.trick=0;this.emit('railon')}
  // best homing target in a forward cone
  findLock(targets){let b=null,bs=1e9;if(this.mode==='air'&&!this.stomp&&this.air>.06)for(const t of targets){if(t.dead)continue;const ds=t.s-this.s;if(ds<2||ds>Math.max(34,this.v*.62))continue;const dx=t.x-this.x,dh=t.h-this.h;if(Math.abs(dx)>9||dh>9||dh<-13)continue;const sc=ds+Math.abs(dx)*1.6;if(sc<bs){bs=sc;b=t}}
    if(b!==this.lock){this.lock=b;if(b)this.emit('lock',b)}return b}
}
