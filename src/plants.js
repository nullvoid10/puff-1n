// Vegetation scatter: meadow around the hero islands, creepers and wisteria on the track, trees and bushes on cliffs, vines on structures.
import * as THREE from 'three/webgpu';
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';
import {foliageMaterial} from './materials.js';
import {ISLES,islandHeight,fbm,vnoise} from './terrain.js';
import {rng} from './world.js';
import {LAYER} from './shadows.js';
export async function loadFoliage(){const L=new THREE.TextureLoader();const t=async(n,srgb)=>{const x=await L.loadAsync('./textures/'+n+'.webp');x.colorSpace=srgb?THREE.SRGBColorSpace:THREE.NoColorSpace;x.anisotropy=4;x.flipY=false;return x};
  const [g,c,r]=await Promise.all([new GLTFLoader().loadAsync('./models/foliage.glb'),t('foliage_color',true),t('foliage_rough_trans',false)]);const P={};g.scene.updateMatrixWorld(true);g.scene.traverse(o=>{if(o.isMesh){const geo=o.geometry.clone().applyMatrix4(o.matrixWorld);geo.computeBoundingSphere();P[o.name]=geo}});return {P,color:c,rt:r}}
const FAR={grass_tuft:120,grass_flower_mix:120,poppy:150,poppy_bud:80,daisy:70,pinkflower:110,palmfern:190,ivy_patch:260,ivy_mound:420,vine_a:420,vine_b:480,vine_c:520,wisteria_a:420,wisteria_b:480,bush_a:700,bush_b:700,tree_a:1500,tree_b:1500};
const NEAR={grass_tuft:15,grass_flower_mix:15,poppy:26,daisy:22,pinkflower:30,palmfern:60,ivy_patch:55,ivy_mound:70,vine_a:75,vine_b:80,vine_c:90,wisteria_a:75,wisteria_b:85,bush_a:95,bush_b:95,tree_a:130,tree_b:130};
export class Plants{
  constructor(scene,kit){this.scene=scene;this.kit=kit;this.bins=new Map();this.mat=foliageMaterial(kit);this.items=[];this.total=0}
  add(name,m,cell=80){if(!this.kit.P[name])return;const e=m.elements;const k=name+'|'+Math.floor(e[12]/cell)+'|'+Math.floor(e[14]/cell);let b=this.bins.get(k);if(!b)this.bins.set(k,b={name,ms:[]});b.ms.push(m);this.total++}
  build(){for(const b of this.bins.values()){const g0=this.kit.P[b.name],g1=this.kit.P[b.name+'_lod1']||g0;const mk=(g,cast)=>{const I=new THREE.InstancedMesh(g,this.mat,b.ms.length);b.ms.forEach((m,i)=>I.setMatrixAt(i,m));I.computeBoundingSphere();I.receiveShadow=true;I.castShadow=cast;I.visible=false;this.scene.add(I);return I};
      const small=/grass|daisy|poppy|pink/.test(b.name);const big=/tree|bush/.test(b.name);const A=mk(g0,b.name!=='grass_tuft'),B=g1===g0?A:mk(g1,big);if(!big){A.layers.disable(0);A.layers.enable(LAYER.NEARCAST);B.layers.disable(0);B.layers.enable(LAYER.NEARCAST)}
      const s=A.boundingSphere;this.items.push({A,B,c:s.center,r:s.radius,far:FAR[b.name]??300,near:NEAR[b.name]??60,big})}this.bins.clear()}
  update(p){for(const i of this.items){const d=Math.max(0,p.distanceTo(i.c)-i.r);const v=d<i.far,n=d<i.near;i.B.visible=v&&!n;i.A.visible=v&&n;if(i.A===i.B)i.A.visible=v}}
}
export function plantWorld(T,ix,world,terr,kit,scene){
  const P=new Plants(scene,kit),R=rng(77),V=THREE.Vector3,Y=new V(0,1,0);const has=n=>!!kit.P[n];
  const M=(x,y,z,s,ry,nrm,lean=0,sy)=>{const q=new THREE.Quaternion();if(nrm)q.setFromUnitVectors(Y,nrm);q.multiply(new THREE.Quaternion().setFromAxisAngle(Y,ry));if(lean)q.multiply(new THREE.Quaternion().setFromAxisAngle(new V(1,0,0),lean));return new THREE.Matrix4().compose(new V(x,y,z),q,new V(s,sy??s,s))};
  // ---- hero islands: read back the real terrain mesh so roots touch the ground
  for(const t of terr){const [x0,x1,z0,z1]=t.box,isle=t.isle,start=isle.name==='start';const tri=(x,z)=>{const a=islandHeight(isle,ix,x,z);return a};
    const sA=start?0:T.seg('land2').s0+40,sB=start?430:T.length;const oo={p:new V(),f:new V(),u:new V(),r:new V()};const N=Math.round((sB-sA)*(start?118:62));
    for(let i=0;i<N;i++){const s=sA+R()*(sB-sA);T.sample(s,oo);const side=R()<.5?-1:1,k=R(),lat=8.3+44*k**1.9;const x=oo.p.x+oo.r.x*lat*side,z=oo.p.z+oo.r.z*lat*side;if(lat>12&&ix.nearest(x,z,20,isle.track).d<8.3)continue;const q=tri(x,z);if(q.e<.985)continue;const nd=lat,f=fbm(x*.045,z*.045,3),f2=fbm(x*.11+5,z*.11,2);const y=q.h-.05,r=R(),ry=R()*6.28,edge=nd<13;
      if(r<(f>.47?.085:.012)&&nd<38)P.add('poppy',M(x,y,z,1.0+R()*.9,ry),34);else if(r<.10&&f>.45&&nd<20)P.add('poppy_bud',M(x,y,z,.9+R()*.7,ry),34);else if(f2>.50&&r<.24&&nd<26)P.add('daisy',M(x,y,z,1.1+R()*.8,ry),34);else if(f2<.43&&r<.17&&nd<34)P.add('pinkflower',M(x,y,z,.9+R()*.7,ry),34);else P.add(r>.78?'grass_flower_mix':'grass_tuft',M(x,y,z,(edge?.75:.95)+R()*.85,ry),34);
      if(R()<.006&&nd>15)P.add(R()<.5?'bush_a':'bush_b',M(x,y-.2,z,.5+R()*.7,ry),80)}
    // structure around the meadow: shrubs, ferns, trees set back from the racing line
    for(let i=0;i<(start?420:900);i++){const x=x0+R()*(x1-x0),z=z0+R()*(z1-z0);const nd=ix.nearest(x,z,48,isle.track).d;if(nd<13)continue;const q=tri(x,z);if(q.e<(start?.97:.90))continue;const f=fbm(x*.02+3,z*.02,3);const r=R();if(!start&&Math.hypot(x-world.set.padPos.x,z-world.set.padPos.z)<42)continue;
      if(nd>24&&f>.47&&r<.42)P.add(R()<.5?'tree_a':'tree_b',M(x,q.h-.3,z,.75+R()*.6,R()*6.28),110);else if(r<.75)P.add(R()<.5?'bush_a':'bush_b',M(x,q.h-.25,z,.6+R()*.8,R()*6.28),80);else P.add('palmfern',M(x,q.h-.1,z,.8+R()*.7,R()*6.28),60)}}
  // ---- creepers on the track, in dense clusters with bare stretches between them
  const o={p:new V(),f:new V(),u:new V(),r:new V()};
  const onTrack=(name,s,side,x,h,sc,face='out',hang=false)=>{T.sample(s,o);const p=o.p.clone().addScaledVector(o.r,x*side).addScaledVector(o.u,h);const out=o.r.clone().multiplyScalar(side);const m=new THREE.Matrix4();
    if(hang){const back=new V().crossVectors(out,Y).normalize();const z=new V().crossVectors(back,Y).negate();m.makeBasis(new V().crossVectors(Y,z),Y,z)}else m.makeBasis(new V().crossVectors(o.u,out),o.u,out);
    m.multiply(new THREE.Matrix4().makeRotationY((R()-.5)*.9));m.scale(new V(sc*(R()<.5?-1:1)*(1),sc,sc));if(m.determinant()<0)m.scale(new V(-1,1,1));m.setPosition(p);P.add(name,m,90)};
  for(let s=6;s<T.length-6;s+=1.15){const g=T.segAt(s);if(g.gap||g.rail)continue;T.sample(s,o);const up=o.u.y;const loop=g.kind==='loop',tw=g.kind==='twist';
    for(const side of[-1,1]){const dens=fbm(s*.021+side*31,side*7.7,3)+(loop?.045:0)-(tw?.12:0);if(dens<.50||R()>(dens-.47)*6.5)continue;const k=Math.min(1,(dens-.50)*7);
      onTrack(R()<.6?'ivy_mound':'ivy_patch',s,side,7.62+R()*.15,.50,(.62+R()*.65)*(1+.35*k));
      if(R()<.45)onTrack('ivy_patch',s,side,7.25,.40,.55+R()*.35);
      if(up>.05){ // strands fall with real gravity from the outer edge
        if(R()<.75){const n=R()<.45?'vine_a':R()<.7?'vine_b':'vine_c';onTrack(n,s,side,7.85,.25,.75+R()*.5,'out',true)}
        if(k>.35&&R()<.36)onTrack(R()<.5?'wisteria_a':'wisteria_b',s,side,7.95,-.05,.95+R()*.6,'out',true)}
      else if(up<-.05&&R()<.75){onTrack(R()<.5?'vine_b':'vine_a',s,side,7.4+R()*.3,.2,.8+R()*.6,'in',true);if(R()<.55)onTrack(R()<.4?'wisteria_a':'wisteria_b',s,side,7.2+R()*.6,.0,1.1+R()*.7,'in',true)}}}
  // ---- cliffs
  const n=new V(),v=new V(),nm=new THREE.Matrix3();
  for(const p of world.placed){if(p.far)continue;const an=world.kitAnchors?.(p.name);if(!an)continue;nm.getNormalMatrix(p.mesh.matrixWorld);const nd=ix.nearest(p.x,p.z,200).d;const mesa=p.name.startsWith('mesa');
    for(const a of an){v.set(a[0],a[1],a[2]).applyMatrix4(p.mesh.matrixWorld);n.set(a[3],a[4],a[5]).applyMatrix3(nm).normalize();if(v.y<5)continue;const r=R(),s=(a[6]??.7);const up=n.y;{const k=ix.nearest(v.x,v.z,16),dy=v.y-k.y;if(k.d<13&&dy>-5&&dy<24)continue}
      if(up>.8&&r<(mesa?.40:.30))P.add(R()<.5?'tree_a':'tree_b',M(v.x,v.y-.35,v.z,.55+s*.65+R()*.2,R()*6.28),160);else if(up>.55&&r<.85)P.add(R()<.5?'bush_a':'bush_b',M(v.x,v.y-.3,v.z,1.0+s*1.1,R()*6.28,n.clone().lerp(Y,.6).normalize()),160);
      if(R()<.55){const out=new V(v.x-p.x,0,v.z-p.z).normalize();const m=new THREE.Matrix4().makeBasis(new V().crossVectors(Y,out),Y,out).scale(new V(1.7,1.5,1.7)).setPosition(v);P.add(R()<.5?'vine_c':'ivy_mound',m,160)}}}
  // ---- structures
  for(const c of world.structs||[]){if(c.name==='rocket')continue; // it flies away
    const an=world.structAnchors(c.name);if(!an)continue;c.obj.updateMatrixWorld(true);nm.getNormalMatrix(c.obj.matrixWorld);const small=!/gantry|block|gate/.test(c.name);
    for(const a of an){if(R()<.18)continue;v.set(a[0],a[1],a[2]).applyMatrix4(c.obj.matrixWorld);n.set(a[3],a[4],a[5]).applyMatrix3(nm).normalize();const out=new V(n.x,0,n.z);if(out.lengthSq()<.02)out.set(R()-.5,0,R()-.5);out.normalize();const m=new THREE.Matrix4().makeBasis(new V().crossVectors(Y,out),Y,out);const s=small?1.0:1.5+R()*.8;m.scale(new V(s,s,s)).setPosition(v);const r=R();P.add(r<.42?'ivy_mound':r<.62?'vine_a':r<.80?'vine_b':r<.92?'vine_c':'wisteria_b',m,160)}}
  P.build();return P}
