// Best-run hologram: records track-space samples at 10 Hz and replays them as an additive cyan copy of the hero.
import * as THREE from 'three/webgpu';
import {uniform,vec3,float,abs,normalView,sin,positionWorld} from 'three/tsl';
import {time} from './env.js';import {fxScene,late} from './fx.js';
const KEY='puff1n.ghost2';
export class Ghost{
  constructor(hero,T){this.T=T;this.rec=[];this.splits=[];this.o={p:new THREE.Vector3(),f:new THREE.Vector3(),u:new THREE.Vector3(),r:new THREE.Vector3()};this.a=uniform(0);this.g=new THREE.Group();this.g.visible=false;fxScene.add(this.g);
    try{this.best=JSON.parse(localStorage.getItem(KEY))}catch{this.best=null}
    if(hero.model){const m=new THREE.MeshBasicNodeMaterial({fog:false});const rim=float(1).sub(abs(normalView.z)).pow(1.6);m.colorNode=vec3(.10,.85,1.0).mul(rim.mul(1.1).add(.05)).mul(sin(positionWorld.y.mul(26).add(time.mul(7))).mul(.18).add(.85)).mul(this.a);late(m,.1);
      const c=hero.model.clone(true);const drop=[];c.traverse(o=>{if(o.isMesh){if(o.isInstancedMesh||/scarf|core/.test(o.name)||o.name==='lug'||o.parent?.name==='lug'){drop.push(o);return}o.material=m;o.castShadow=false;o.frustumCulled=false}});drop.forEach(o=>o.removeFromParent());this.g.add(c)}}
  start(){this.rec=[];this.splits=[];this.t=0}
  sample(P,t){while(this.rec.length/3<=t*10)this.rec.push(+P.s.toFixed(1),+P.x.toFixed(2),+P.h.toFixed(2))}
  split(i,t){this.splits[i]=t;const b=this.best?.splits?.[i];return b?t-b:null}
  save(t){this.best={t,rec:this.rec,splits:this.splits};try{localStorage.setItem(KEY,JSON.stringify(this.best))}catch{}}
  update(P,t,on){const b=this.best;if(!on||!b){this.g.visible=false;return}const q=t*10,i=Math.floor(q),n=b.rec.length/3;if(i>=n-1){this.g.visible=false;return}const u=q-i,L=k=>b.rec[i*3+k]*(1-u)+b.rec[i*3+3+k]*u;const s=L(0),d=Math.abs(s-P.s);this.g.visible=d<260&&d>2.5;if(!this.g.visible)return;const o=this.T.sample(s,this.o);
    this.g.matrixAutoUpdate=false;this.g.matrix.makeBasis(o.r.clone().negate(),o.u,o.f).setPosition(o.p.clone().addScaledVector(o.r,L(1)).addScaledVector(o.u,L(2)));this.g.updateMatrixWorld(true);this.a.value=.75*Math.min(1,(d-2.5)/7)*(s<P.s?.35:1)}
}
