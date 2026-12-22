// Places the kit pieces around the track with clearance, builds piers, and returns waterline footprints for the shore field.
import * as THREE from 'three/webgpu';
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';
import {rockMaterial,structureMaterials,padCentre} from './materials.js';
import {TrackIndex,ISLES,islandHeight} from './terrain.js';
import {STEP} from './track.js';
export const rng=(s=1)=>()=>{s|=0;s=s+0x6D2B79F5|0;let t=Math.imul(s^s>>>15,1|s);t=t+Math.imul(t^t>>>7,61|t)^t;return((t^t>>>14)>>>0)/4294967296};
export async function loadKit(){
  const L=new GLTFLoader();const get=async u=>{try{return await L.loadAsync(u)}catch(e){console.warn('missing',u);return null}},js=async u=>{try{const r=await fetch(u);return r.ok&&r.headers.get('content-type')?.includes('json')?await r.json():null}catch{return null}};
  const [c,s,cj,sj]=await Promise.all([get('./models/cliffs.glb'),get('./models/structures.glb'),js('./models/cliffs.json'),js('./models/structures.json')]);
  const cliffs={},structs={};c?.scene.children.forEach(o=>cliffs[o.name]=o);s?.scene.children.forEach(o=>structs[o.name]=o);return {cliffs,structs,cj:cj?.nodes||cj,sj:sj?.nodes?{...sj,...sj.nodes}:sj};
}
const box=new THREE.Box3();
export function buildWorld(T,ix,kit,scene){
  const R=rng(11),rock=rockMaterial(),rockFar=rockMaterial({lod:true}),mats=structureMaterials();const placed=[],foot=[];const M4=new THREE.Matrix4();
  const fallback=()=>new THREE.Mesh(new THREE.IcosahedronGeometry(1,3),new THREE.MeshStandardNodeMaterial({color:0x887766}));
  const addRock=(name,x,z,s,ry,{far=false,sy=s,y=0}={})=>{const src=kit.cliffs[name];if(!src)return;src.traverse(n=>{if(!n.isMesh)return;const m=new THREE.Mesh(n.geometry,far?rockFar:rock);m.position.set(x,y,z);m.rotation.y=ry;m.scale.set(s,sy,s);m.castShadow=!far;m.receiveShadow=true;m.updateMatrixWorld();m.matrixAutoUpdate=false;scene.add(m);placed.push({name,mesh:m,x,z,s,far});if(!far)foot.push(m)})};
  const rad=n=>kit.cj?.[n]?.radius??(()=>{const o=kit.cliffs[n];if(!o)return 20;box.setFromObject(o);return Math.max(box.max.x,-box.min.x,box.max.z,-box.min.z)})();
  const isle=(x,z)=>Math.min(...ISLES.map(i=>Math.min(...i.blobs.map(([a,b,r])=>Math.hypot(x-a,z-b)-r))));
  // --- authored set pieces
  const o={p:new THREE.Vector3(),f:new THREE.Vector3(),u:new THREE.Vector3(),r:new THREE.Vector3()};
  const sp=T.seg('spiral');let cx=0,cz=0,cn=0;for(let s=sp.s0+90;s<sp.s1-90;s+=10){T.sample(s,o);cx+=o.p.x;cz+=o.p.z;cn++}cx/=cn;cz/=cn;const spiral={x:cx,z:cz};
  addRock('stack_a',cx,cz,46/rad('stack_a'),.4,{sy:92/(kit.cj?.stack_a?.height??70)});
  const ar=T.seg('arch');T.sample((ar.s0+ar.s1)/2+20,o);addRock('arch_a',o.p.x,o.p.z,1.12,Math.atan2(o.f.x,o.f.z));const arch={x:o.p.x,z:o.p.z};
  // --- scattered stacks near the track, never closer than their footprint + margin
  const taken=[{x:cx,z:cz,r:60},{x:arch.x,z:arch.z,r:60}];const stacks=['stack_a','stack_b','stack_c','stack_d','stack_e'],mesas=['mesa_a','mesa_b','mesa_c'];
  const tryPlace=(names,count,near,farD,smin,smax,sep)=>{let n=0,g=0;while(n<count&&g++<6000){const s=R()*T.length;T.sample(s,o);const a=R()*6.283,d=near+R()*(farD-near);const x=o.p.x+Math.cos(a)*d,z=o.p.z+Math.sin(a)*d;const nm=names[Math.floor(R()*names.length)],sc=smin+R()*(smax-smin),r=rad(nm)*sc;
      if(ix.nearest(x,z,r+40).d<r+13)continue;if(isle(x,z)<r+18)continue;if(taken.some(t=>Math.hypot(t.x-x,t.z-z)<(t.r+r)*sep))continue;
      // keep the view from the start to the launch base open
      const vx=x+120,vz=z+560,along=(vx*-.14+vz*.99);if(along>120&&along<900&&Math.abs(vx*.99+vz*.14)<70+r&&r>14)continue;
      addRock(nm,x,z,sc,R()*6.283,{sy:sc*(.85+R()*.4)});taken.push({x,z,r});n++}};
  tryPlace(mesas,7,120,330,.75,1.15,1.02);tryPlace(stacks,26,24,150,.55,1.15,1.05);tryPlace(['rock_a','rock_b','rock_c','rock_d'],60,14,130,.8,2.2,1.1);
  // rocks at the foot of the stacks
  for(const t of taken.slice(0,34))for(let k=0;k<2;k++){const a=R()*6.28,x=t.x+Math.cos(a)*(t.r*1.05+3),z=t.z+Math.sin(a)*(t.r*1.05+3);if(ix.nearest(x,z,30).d>12)addRock('rock_'+'abcd'[Math.floor(R()*4)],x,z,.8+R()*1.3,R()*6)}
  // horizon ring
  for(let i=0;i<22;i++){const a=i/22*6.283+R()*.2,d=1500+R()*1500;const nm=R()<.5?'far_a':'far_b';addRock(nm,Math.cos(a)*d,480+Math.sin(a)*d,1.0+R()*1.5,R()*6,{far:true})}
  // --- structures
  const structs=[];const S=(name,x,y,z,ry=0,s=1)=>{if(/ruin|tank|dish|gantry_b|block/.test(name)&&y===23.4){const k=ix.nearest(x,z,40);if(k.d<(name==='blockhouse'?26:15))console.warn('near deck',name,k.d.toFixed(1))}const src=kit.structs[name];if(!src)return null;const c=src.clone(true);c.position.set(x,y,z);c.rotation.set(0,ry,0);c.scale.setScalar(s);c.traverse(n=>{if(n.isMesh){n.material=mats[n.material.name]||n.material;n.castShadow=n.receiveShadow=true}});c.updateMatrixWorld(true);scene.add(c);structs.push({name,obj:c});return c};
  const gy=(isleI,x,z)=>islandHeight(ISLES[isleI],ix,x,z).h;
  const spin=[];const set={};
  const LY=23.4;
  T.sample(T.length-1,o);const pad=o.p.clone().addScaledVector(o.f,14).addScaledVector(o.r,-20),ga=pad.clone().addScaledVector(o.f,20).addScaledVector(o.r,-13);padCentre.value.set(pad.x,pad.z);set.padPos=pad;
  set.pad=S('pad',pad.x,LY+.2,pad.z);set.rocket=S('rocket',pad.x,LY+1.2,pad.z,0,.6);set.gantryA=S('gantry_a',ga.x,LY,ga.z,Math.atan2(-o.f.x,-o.f.z)+.35);set.gantryB=S('gantry_b',-420,LY,640,.7);set.block=S('blockhouse',-215,LY,600,2.75);set.dish=S('dish',-430,LY,545,2.2);set.tank=S('tank',-235,LY,455,.3);S('tank',-250,LY,436,1.1,.8);
  S('ruin_a',-190,LY,545,.5);S('ruin_b',-388,LY,668,1.5);S('ruin_c',-405,LY,600,2.2);S('ruin_a',-440,LY,720,3.2,1.2);
  const fi=T.seg('final');T.sample(fi.s0+60,o);set.gate=S('gate',o.p.x,o.p.y,o.p.z,Math.atan2(o.f.x,o.f.z));
  {const a=[-215,-470];S('ruin_b',a[0],gy(0,...a)-.5,a[1],.8,.9);const b=[-40,-318];S('ruin_c',b[0],gy(0,...b)-.5,b[1],2.4,.9);}
  // turbines on mesas and islands
  const tur=(x,y,z,ry,s=1)=>{const t=S('turbine_tower',x,y,z,ry,s);const r=S('turbine_rotor',0,0,0,0,1);if(t&&r){const h=kit.sj?.turbine_tower?.hub||kit.sj?.turbine_rotor?.hub||kit.sj?.hub||[0,60,3];r.position.set(...h);t.add(r);spin.push({r,v:.5+R()*.5})}};
  for(const p of placed.filter(p=>p.name.startsWith('mesa')))tur(p.x,(kit.cj?.[p.name]?.height??30)*p.mesh.scale.y*.8,p.z,2.6+R()*.8,.95);
  tur(-245,gy(0,-245,-440)-1,-440,2.7,.8);
  for(let i=0;i<9;i++){const a=i/9*6.283+.4,d=1250+R()*500;tur(Math.cos(a)*d,-4,480+Math.sin(a)*d,2.6,1.35)}
  // --- piers under the deck
  const shafts=[],caps=[];for(const g of T.segs){if(g.kind==='loop'||g.kind==='twist'||g.gap||g.rail)continue;for(let s=Math.ceil(g.s0/36)*36+4;s<g.s1-2;s+=36){T.sample(s,o);if(o.u.y<.75)continue;const i=isle(o.p.x,o.p.z);let ground=-9;const near=ISLES.findIndex((I,k)=>I.track(s)&&i<30);if(near>=0)ground=Math.max(-9,gy(near,o.p.x,o.p.z)-1);const top=o.p.y-2.75;if(top-ground<2.2)continue;
      const ry=Math.atan2(o.f.x,o.f.z);if(ix.nearest(o.p.x,o.p.z,16,q=>Math.abs(q-s)>90&&T.P[Math.round(q/STEP)*3+1]<top).i>=0)continue;
      const m=new THREE.Matrix4().compose(new THREE.Vector3(o.p.x,ground,o.p.z),new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0,1,0),ry),new THREE.Vector3(1,1,1));shafts.push({m,h:top-ground,ground,x:o.p.x,z:o.p.z,ry});
      const cb=new THREE.Matrix4().makeBasis(o.r.clone().negate(),o.u,o.f).setPosition(o.p.clone().addScaledVector(o.u,-2.75));caps.push(cb)}}
  const inst=(name,ms)=>{const src=kit.structs[name];if(!src||!ms.length)return;const out=[];src.updateMatrixWorld(true);src.traverse(n=>{if(n.isMesh){const I=new THREE.InstancedMesh(n.geometry,mats[n.material.name]||n.material,ms.length);ms.forEach((m,i)=>I.setMatrixAt(i,m.clone().multiply(n.matrixWorld)));I.castShadow=I.receiveShadow=true;I.computeBoundingSphere();scene.add(I);out.push(I)}});return out};
  const sm=[];for(const p of shafts){const n=Math.max(1,Math.round(p.h/5)),h=p.h/n;for(let i=0;i<n;i++)sm.push(p.m.clone().multiply(new THREE.Matrix4().makeTranslation(0,i*h,0)).multiply(new THREE.Matrix4().makeScale(1,h,1)))}
  inst('pylon_shaft',sm);inst('pylon_cap',caps);
  // --- waterline footprints
  const drawFoot=(g,terr)=>{const v=[new THREE.Vector3(),new THREE.Vector3(),new THREE.Vector3()];const cache=new Map();
    const lines=geo=>{let c=cache.get(geo);if(c)return c;c=[];const P=geo.attributes.position,I=geo.index;const n=I?I.count:P.count;for(let i=0;i<n;i+=3){for(let k=0;k<3;k++)v[k].fromBufferAttribute(P,I?I.getX(i+k):i+k);const a=Math.min(v[0].y,v[1].y,v[2].y),b=Math.max(v[0].y,v[1].y,v[2].y);if(b>-.6&&a<1.6)c.push(v[0].x,v[0].z,v[1].x,v[1].z,v[2].x,v[2].z)}cache.set(geo,c);return c};
    for(const m of [...foot,...terr.map(t=>t.mesh)]){const L=lines(m.geometry),e=m.matrixWorld.elements;g.beginPath();for(let i=0;i<L.length;i+=6){for(let k=0;k<3;k++){const x=L[i+k*2],z=L[i+k*2+1],X=e[0]*x+e[8]*z+e[12],Z=e[2]*x+e[10]*z+e[14];k?g.lineTo(X,Z):g.moveTo(X,Z)}g.closePath()}g.fill();g.stroke()}
    for(const p of shafts)if(p.ground<-1){g.save();g.translate(p.x,p.z);g.rotate(-p.ry);g.fillRect(-6,-1.6,3,3.2);g.fillRect(3,-1.6,3,3.2);g.restore()}};
  const kitAnchors=n=>kit.cj?.[n]?.anchors||kit.cj?.[n]?.plants||kit.cj?.[n]?.plant_anchors,structAnchors=n=>{const v=kit.sj?.[n]||kit.sj?.nodes?.[n];return v?.vines||v?.vine_anchors||v?.vineAnchors};
  return {structs,kitAnchors,structAnchors,placed,mats,spin,set,S,inst,rock,shafts,drawFoot,isle,gy,spiral,arch,taken,R};
}
