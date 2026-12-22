// Chase camera that rides the track frame, so loops, corkscrews and banks stay readable.
import * as THREE from 'three/webgpu';
const damp=(a,b,k,dt)=>a+(b-a)*(1-Math.exp(-k*dt));
export class ChaseCam{
  constructor(cam,T){this.c=cam;this.T=T;this.o={p:new THREE.Vector3(),f:new THREE.Vector3(),u:new THREE.Vector3(),r:new THREE.Vector3()};this.back=8;this.up=3.2;this.x=0;this.h=0;this.fov=66;this.shake=0;this.kick=0;this.upv=new THREE.Vector3(0,1,0);this.look=new THREE.Vector3();this.roll=0;this.first=true}
  hit(a){this.shake=Math.min(1,this.shake+a)}
  snap(){this.first=true}
  update(P,dt,t){const T=this.T,o=this.o,f=this.first;const boost=P.boosting||P.padT>0;const k=Math.min(1,P.v/88);
    const D=(a,b,q)=>f?b:damp(a,b,q,dt);
    this.back=D(this.back,5.5+k*1.1+(boost?.55:0)+(P.mode==='air'?1.1:0),boost?7:3);this.up=D(this.up,2.5+k*.35+(P.mode==='air'?.5:0),4);
    this.x=D(this.x,P.x*.80,7);this.h=D(this.h,Math.max(-6,P.h)*.80,P.mode==='air'?9:6);this.fov=D(this.fov,60+k*13+(boost?8:0),boost?6:3);
    T.sample(Math.max(1,P.s-this.back),o);const pos=o.p.clone().addScaledVector(o.r,this.x).addScaledVector(o.u,this.up+this.h);const upA=o.u.clone();
    T.sample(P.s+6+P.v*.07,o);const look=o.p.clone().addScaledVector(o.r,P.x*.62).addScaledVector(o.u,1.25+this.h*.85);
    // keep the hero framed: blend the look target towards the hero's own position
    look.lerp(P.pos.clone().addScaledVector(P.o.u,1.5),.42);
    const up=upA.lerp(o.u,.35);if(f)this.upv.copy(up);else this.upv.lerp(up,1-Math.exp(-14*dt)).normalize();
    this.shake=Math.max(0,this.shake-dt*2.2);const s=this.shake**2+(P.boosting?.012:0)+(P.scrape?.02:0);pos.addScaledVector(o.r,Math.sin(t*71)*s*.5).addScaledVector(o.u,Math.sin(t*83+1)*s*.5);
    this.roll=D(this.roll,-P.vx*.0045-(P.drift?P.driftDir*.05:0),5);const c=this.c;if(pos.y<1.6)pos.y=1.6;c.position.copy(pos);c.up.copy(this.upv);c.lookAt(look);c.rotateZ(this.roll+Math.sin(t*61)*s*.04);c.fov=this.fov;c.updateProjectionMatrix();this.first=false}
}
