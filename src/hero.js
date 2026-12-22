// PUFF-1N: loads the baked model, animates treads, arms, antenna, face, and simulates the scarf.
import * as THREE from 'three/webgpu';
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';
import {Fn,uniform,uv,vec2,vec3,vec4,float,mix,smoothstep,abs,max,min,length,saturate,sin,texture,positionLocal,normalView,positionViewDirection,dot,pow,fract,select} from 'three/tsl';
import {time} from './env.js';import {fxMat} from './fx.js';
const damp=(a,b,k,dt)=>a+(b-a)*(1-Math.exp(-k*dt)),clamp=(v,a,b)=>v<a?a:v>b?b:v;
class Spring{constructor(k=120,c=9){this.x=0;this.v=0;this.k=k;this.c=c}step(t,dt){const n=Math.ceil(dt/.008);for(let i=0;i<n;i++){const h=dt/n;this.v+=((t-this.x)*this.k-this.v*this.c)*h;this.x+=this.v*h}return this.x}}
function eyeMaterial(side,U){
  const m=fxMat(new THREE.MeshBasicNodeMaterial({transparent:true,depthWrite:false,fog:false}));
  m.colorNode=Fn(()=>{
    const p=uv().sub(.5).mul(2).toVar();p.x.mulAssign(side);p.y.assign(p.y.negate());           // +x points to the outside of the face
    p.x.subAssign(U.look.x.mul(side).mul(.22));p.y.subAssign(U.look.y.mul(.2));p.y.divAssign(float(1).add(U.wow.mul(.12)));
    const box=(q,b,r)=>{const d=abs(q).sub(b).add(r);return length(max(d,0)).add(min(max(d.x,d.y),0)).sub(r)};
    const h=mix(float(.03),mix(float(.60),float(.70),U.wow),U.open);
    const norm=box(p,vec2(mix(.34,.44,U.wow),h),mix(float(.16),float(.42),U.wow).min(h)).toVar();
    const lid=p.y.sub(mix(float(.95),float(.36).add(p.x.mul(.62)),U.slant.min(1.2)).add(U.wow.mul(.6)));
    norm.assign(max(norm,lid.mul(.85)));
    const brow=max(abs(lid.sub(.115)).sub(.028),abs(p.x).sub(.46));norm.assign(min(norm,mix(float(1),brow,smoothstep(.55,.75,U.slant).mul(smoothstep(.5,.9,U.open)).mul(float(1).sub(U.wow)))));
    const a=length(p.sub(vec2(0,-.28)));const arc=max(abs(a.sub(.52)).sub(.13),p.y.negate().sub(.14));             // happy ^
    const xq=vec2(abs(p.y).mul(1),p.x.mul(-1));const x1=abs(xq.x.mul(.9).add(xq.y).sub(.02)).mul(.74).sub(.12);const x=max(x1,max(abs(p.y).sub(.5),abs(p.x).sub(.5)));  // hurt > <
    const d=mix(mix(norm,arc,U.happy),x,U.hurt);
    const core=smoothstep(.035,-.035,d),halo=smoothstep(.42,0,d).pow(2.4);const scan=sin(uv().y.mul(90).sub(time.mul(9))).mul(.06).add(.94);
    const col=mix(vec3(.05,1.0,.78),vec3(.55,1.0,.95),smoothstep(-.05,-.30,d)).mul(U.glow).mul(scan);
    return vec4(col.mul(core).add(vec3(.02,.85,.72).mul(halo).mul(.30)),saturate(core.add(halo.mul(.35))));
  })();
  m.blending=THREE.AdditiveBlending;return m;
}
export class Hero{
  constructor(){this.root=new THREE.Group();this.pose=new THREE.Group();this.tilt=new THREE.Group();this.root.add(this.pose);this.pose.add(this.tilt);this.pose.position.y=1.12;this.tilt.position.y=-1.12;this.n={};this.belt=0;
    this.U={open:uniform(1),slant:uniform(1),wow:uniform(0),happy:uniform(0),hurt:uniform(0),glow:uniform(2.1),look:uniform(new THREE.Vector2()),boost:uniform(0),bulb:uniform(2.6)};
    this.sp={roll:new Spring(90,11),pitch:new Spring(110,10),yaw:new Spring(90,13),bob:new Spring(260,11),squash:new Spring(240,12),ax:new Spring(70,4.2),az:new Spring(70,4.2),arm:new Spring(80,9)};this.blink=2;this.emote=null;this.emoteT=0;this.pv=0;this.spinA=0;}
  async load(){const g=await new GLTFLoader().loadAsync('./models/hero.glb');const scene=g.scene;this.model=scene;scene.traverse(o=>{this.n[o.name]=o});
    let belt=null;try{belt=await(await fetch('./models/hero_belt.json')).json()}catch{}
    const L=new THREE.TextureLoader();const [sc,sn]=await Promise.all(['scarf_color','scarf_normal'].map(n=>L.loadAsync(`./textures/${n}.jpg`).catch(()=>null)));if(sc){sc.colorSpace=THREE.SRGBColorSpace;sc.anisotropy=8}
    this._materials(scene);{const b=this.n.body;const c=new THREE.Mesh(new THREE.SphereGeometry(.90,32,20),new THREE.MeshStandardNodeMaterial({color:0x08090b,roughness:.9}));c.name='core';b&&b.add(c)}this._treads(belt);this._scarf(sc,sn);this.tilt.add(scene);
    this.rest={};for(const [k,o] of Object.entries(this.n))this.rest[k]={p:o.position.clone(),q:o.quaternion.clone()};
    this.root.traverse(o=>{if(o.isMesh){o.castShadow=!(o.material.transparent);o.receiveShadow=true;o.frustumCulled=false}});return this}
  _materials(root){const seen=new Map(),U=this.U;root.traverse(o=>{if(!o.isMesh)return;const src=o.material;if(src.name==='eye'){o.material=eyeMaterial(o.name.endsWith('R')?-1:1,U);o.renderOrder=6;return}
      if(seen.has(src)){o.material=seen.get(src);return}
      const m=new THREE.MeshPhysicalNodeMaterial();m.name=src.name;for(const k of ['map','normalMap','roughnessMap','metalnessMap','aoMap','emissiveMap'])if(src[k]){src[k].anisotropy=8;m[k]=src[k]}m.color.copy(src.color);m.roughness=src.roughness;m.metalness=src.metalness;m.normalScale.copy(src.normalScale);m.side=src.side;if(src.vertexColors)m.vertexColors=false;
      const rim=pow(float(1).sub(saturate(dot(normalView,positionViewDirection))),3);
      if(/body/.test(src.name)){m.clearcoat=.85;m.clearcoatRoughness=.08;m.emissiveNode=vec3(.30,.62,.85).mul(rim).mul(.10).add(vec3(.05,.9,.85).mul(rim).mul(U.boost).mul(.16))}
      if(src.name==='visor'){m.color.set(0x050608);m.roughness=.06;m.metalness=.0;m.clearcoat=1;m.clearcoatRoughness=.03;m.envMapIntensity=1.25}
      if(src.name==='bulb'){m.emissiveNode=vec3(1.0,.36,.04).mul(U.bulb).add(vec3(1,.75,.3).mul(pow(saturate(dot(normalView,positionViewDirection)),2)).mul(U.bulb).mul(.8))}
      if(/boost_glow/.test(src.name)){m.color.set(0x02201f);m.emissiveNode=vec3(.08,.95,.88).mul(U.boost.mul(6).add(1.4))}
      if(/scarf/.test(src.name)){m.sheen=.6;m.sheenRoughness=.6}
      seen.set(src,m);o.material=m})}
  _treads(b){this.lugs=[];const lug=this.n.lug;if(!lug||!b)return;let mesh=lug.isMesh?lug:null;lug.traverse(o=>{if(o.isMesh)mesh=o});lug.visible=false;this.b=b;this.wheelR=b.wheelRadius||.11;
    for(const s of ['treadL','treadR']){const t=this.n[s];if(!t)continue;const I=new THREE.InstancedMesh(mesh.geometry,mesh.material,b.lugCount);I.instanceMatrix.setUsage(THREE.DynamicDrawUsage);t.add(I);this.lugs.push(I)}}
  _moveLugs(dist){const b=this.b;if(!b||!this.lugs.length)return;this.belt=(this.belt+dist)%b.arcLength;const n=b.points.length,m=new THREE.Matrix4(),X=new THREE.Vector3(1,0,0),N=new THREE.Vector3(),Z=new THREE.Vector3();
    for(let i=0;i<b.lugCount;i++){const f=((((i*b.lugPitch+this.belt)/b.arcLength)%1+1)%1)*n,k=Math.floor(f)%n,j=(k+1)%n,u=f-Math.floor(f),L=(A,c)=>A[k][c]*(1-u)+A[j][c]*u;N.set(0,L(b.normals,0),L(b.normals,1)).normalize();Z.crossVectors(X,N);m.makeBasis(X,N,Z).setPosition(0,L(b.points,0),L(b.points,1));for(const I of this.lugs)I.setMatrixAt(i,m)}for(const I of this.lugs)I.instanceMatrix.needsUpdate=true}
  _scarf(map,nmap){const N=this.N=14,W=5;this.pt=[];for(let i=0;i<N;i++)this.pt.push({x:0,y:.02*i,z:-.17*i,px:0,py:0,pz:-.17*i});const g=new THREE.PlaneGeometry(1,1,W-1,N-1);const u=g.attributes.uv;for(let j=0;j<N;j++)for(let i=0;i<W;i++)u.setXY(j*W+i,j/(N-1),i/(W-1));g.attributes.position.setUsage(THREE.DynamicDrawUsage);g.attributes.normal.setUsage(THREE.DynamicDrawUsage);
    const m=new THREE.MeshPhysicalNodeMaterial({side:THREE.DoubleSide,map,normalMap:nmap,roughness:.85,color:map?0xffffff:0x0d8f86});m.sheen=.5;if(map){m.emissiveNode=texture(map,uv()).rgb.mul(.10);m.alphaMap=null}this.scarf=new THREE.Mesh(g,m);this.scarf.frustumCulled=false;(this.n.body||this.tilt).add(this.scarf);const a=this.n.scarfAnchor;this.anchor=a?a.position.clone():new THREE.Vector3(0,.55,-.75);this.W=W}
  _simScarf(dt,speed,vx,vy,t,spin){const p=this.pt,N=this.N,seg=.165;const wind=2+speed*.55,h=Math.min(dt,1/40);
    for(let i=1;i<N;i++){const q=p[i],k=i/N;const vX=(q.x-q.px)*.90,vY=(q.y-q.py)*.90,vZ=(q.z-q.pz)*.90;q.px=q.x;q.py=q.y;q.pz=q.z;const ph=t*(7+speed*.13)-i*.72;const amp=(5+speed*.32)*(.25+k);
      q.x+=vX+(Math.sin(ph)*amp*1.15-vx*.9+speed*.10)*h*h*5;q.y+=vY+(-6+Math.cos(ph*1.13+.6)*amp*.8+Math.min(speed,60)*.175-vy*1.2)*h*h*5;q.z+=vZ-wind*h*h*9}
    for(let it=0;it<7;it++){p[0].x=this.anchor.x;p[0].y=this.anchor.y;p[0].z=this.anchor.z;for(let i=1;i<N;i++){const a=p[i-1],b=p[i];let dx=b.x-a.x,dy=b.y-a.y,dz=b.z-a.z;const d=Math.hypot(dx,dy,dz)||1e-5,k=(d-seg)/d,w=i===1?0:.5;a.x+=dx*k*w;a.y+=dy*k*w;a.z+=dz*k*w;b.x-=dx*k*(1-w);b.y-=dy*k*(1-w);b.z-=dz*k*(1-w);
          const r=Math.hypot(b.x,b.y,b.z),R=1.0;if(r<R&&r>1e-4){b.x*=R/r;b.y*=R/r;b.z*=R/r}if(b.y>this.anchor.y+.62)b.y=this.anchor.y+.62}}
    const P=this.scarf.geometry.attributes.position,W=this.W;for(let i=0;i<N;i++){const a=p[Math.max(0,i-1)],b=p[Math.min(N-1,i+1)],c=p[i];let tx=b.x-a.x,ty=b.y-a.y,tz=b.z-a.z;const l=Math.hypot(tx,ty,tz)||1;tx/=l;ty/=l;tz/=l;const tw=Math.sin(t*(4+speed*.03)-i*.5)*.5*(i/N)+.12+Math.min(1,speed/45)*.40*Math.min(1,i/5);let sx=Math.cos(tw),sy=Math.sin(tw),sz=0;const d=sx*tx+sy*ty+sz*tz;sx-=d*tx;sy-=d*ty;sz-=d*tz;const wd=(i<2?.22+.12*i:.50+.10*(i/N));
      for(let j=0;j<W;j++){const o=(j/(W-1)-.5)*wd,cup=(Math.abs(j-(W-1)/2)/((W-1)/2))**2*.05;P.setXYZ(i*W+j,c.x+sx*o,c.y+sy*o-cup,c.z+sz*o)}}P.needsUpdate=true;this.scarf.geometry.computeVertexNormals()}
  react(n,t=1){this.emote=n;this.emoteT=t}
  update(P,dt,t,I){const n=this.n,o=P.o,S=this.sp,U=this.U;const sp=P.v,run=P.mode!=='air'&&P.mode!=='homing';
    const X=o.r.clone().negate();const m=new THREE.Matrix4().makeBasis(X,o.u,o.f);this.root.quaternion.setFromRotationMatrix(m);this.root.position.copy(P.pos);
    const steer=clamp(P.vx/16,-1.2,1.2);const yaw=S.yaw.step(-Math.atan2(P.vx,Math.max(sp,12))*1.7-(P.drift?P.driftDir*.55:0),dt),roll=S.roll.step(steer*(run?.20:.32)+(P.mode==='rail'?Math.sin(t*3)*.05+(P.hopT>0?.5*Math.sign(P.x-P.hopFrom):0):0),dt);
    const acc=clamp((sp-this.pv)/Math.max(dt,.004)/60,-1,1);this.pv=sp;const pitch=S.pitch.step((P.boosting?.20:-.04)-acc*.10+(run?0:clamp(-P.vh*.012,-.25,.35)),dt);
    let sx=0,sy=0,sz=0;if((P.jumped&&P.mode==='air'&&!P.trick&&!P.stomp)||P.mode==='homing')this.spinA+=dt*19;else this.spinA=Math.abs(this.spinA%6.2832)<.3?0:damp(this.spinA%6.2832,this.spinA%6.2832>3.1416?6.2832:0,16,dt);sx=this.spinA;
    if(P.trick>0){const q=1-P.trick/.62,e=q*q*(3-2*q)*6.2832;const k=P.trickKind%3;if(k===0)sz=e;else if(k===1)sy=e*2;else sx=-e}if(P.stomp)sx=0;
    this.pose.rotation.set(pitch+sx,yaw+sy+(P.goalYaw||0),roll+sz,'YXZ');
    const rough=run&&P.mode==='run'?Math.min(1,sp/50):0;const bob=S.bob.step(run?0:.05,dt)+rough*(Math.sin(t*41)*.012+Math.sin(t*67)*.008);const sq=S.squash.step(0,dt);this.pose.scale.set(1-sq*.5,1+sq,1-sq*.5);
    this._moveLugs(sp*dt*(P.stomp?0:1));
    if(n.body){n.body.position.copy(this.rest.body.p);n.body.position.y+=bob+sq*.12;n.body.rotation.set(Math.sin(t*2.1)*.015,0,-roll*.35)}
    for(const [k,s] of [['treadL',1],['treadR',-1]])if(n[k]){const r=n[k];r.position.copy(this.rest[k].p);r.position.y+=run?Math.sin(t*37+s)*.012*rough:-.10;r.rotation.set((run?0:.35)+Math.sin(t*29+s*2)*.02*rough,-steer*.22,0);for(let i=0;i<4;i++){const w=n[k+'_wheel'+i];if(w)w.rotation.x+=sp*dt/this.wheelR}}
    // arms: swept back at speed, flap in the air, balance on rails
    const tuck=clamp(sp/70,0,1);let up=S.arm.step(P.mode==='rail'?.55:run?(-.10+tuck*.05):.75+Math.sin(t*26)*.45,dt);const back=run?tuck*.62+(P.boosting?.35:0):.1;for(const [k,s] of [['armL',1],['armR',-1]])if(n[k]){n[k].quaternion.copy(this.rest[k].q);n[k].rotateY(s*(back+Math.sin(t*9+s)*.03));n[k].rotateZ(s*(up+roll*s*1.2+Math.sin(t*23+s)*.03*rough))}
    if(n.beakBottom){n.beakBottom.quaternion.copy(this.rest.beakBottom.q);const open=(this.emoteT>0&&this.emote!=='determined')?.32+.12*Math.sin(t*24):P.boosting?.14:0;this.bk=damp(this.bk||0,open,18,dt);n.beakBottom.rotateX(this.bk)}
    const ax=S.ax.step(-clamp(sp*.0075,0,.6)-acc*.35+clamp(P.vh*.012,-.3,.3),dt),az=S.az.step(-steer*.30,dt);for(let i=0;i<4;i++){const a=n['ant'+i];if(a){a.quaternion.copy(this.rest['ant'+i].q);a.rotateX(ax*(.35+.22*i)+Math.sin(t*17+i)*.012*rough);a.rotateZ(az*(.3+.2*i))}}
    // face
    this.emoteT-=dt;this.blink-=dt;if(this.blink<-.13)this.blink=1.6+Math.random()*3.2;const e=this.emoteT>0?this.emote:null;const T={open:this.blink<0?.04:1,slant:P.boosting||P.mode==='homing'?1.15:sp>20?.95:.8,wow:0,happy:0,hurt:0};if(e==='wow')T.wow=1,T.slant=0;if(e==='happy')T.happy=1;if(P.hurtT>0||e==='hurt')T.hurt=1;
    for(const k in T)U[k].value=damp(U[k].value,T[k],k==='open'?40:20,dt);U.look.value.set(damp(U.look.value.x,clamp(steer*1.1,-1,1),10,dt),damp(U.look.value.y,clamp(P.vh*.02,-.5,.5),8,dt));
    U.boost.value=damp(U.boost.value,P.boosting||P.padT>0?1:0,8,dt);U.bulb.value=1.9+Math.sin(t*6)*.35+U.boost.value*3;
    this.root.visible=!(P.inv>0&&P.hurtT<=0&&Math.floor(t*18)%2);
    this._simScarf(dt,Math.max(sp,P.wind||6),P.vx,P.vh*.4,t,0);
  }
}
