// Extrudes the deck, kerbs, side fascia and box girder along the track frames, in culled chunks.
import * as THREE from 'three/webgpu';
import {STEP} from './track.js';
import {deckMaterial,shellMaterial} from './materials.js';
const o={p:new THREE.Vector3(),f:new THREE.Vector3(),u:new THREE.Vector3(),r:new THREE.Vector3()};
// profile runs: [x,h,edge] polylines with hard corners between runs
const DECK=[[-7,.0],[-5.6,.0],[-3.5,.02],[0,.03],[3.5,.02],[5.6,.0],[7,.0]];
const half=[ // right side, going outwards and under
 [[7,0],[7.06,.46],],[[7.06,.46],[7.16,.56]],[[7.16,.56],[7.62,.56]],[[7.62,.56],[7.74,.44]],[[7.74,.44],[7.74,-.42]],[[7.74,-.42],[7.98,-.5]],[[7.98,-.5],[7.98,-1.25]],[[7.98,-1.25],[7.7,-1.42]],[[7.7,-1.42],[4.4,-1.55]],[[4.4,-1.55],[3.2,-2.7]],[[3.2,-2.7],[0,-2.78]]];
const edgeOf=[0,0,0,0,1,1,1,1,2,2,2],aoOf=[[.35,.85],[1,1],[1,1],[1,1],[1,.75],[.6,.8],[.95,.9],[.8,.6],[.55,.3],[.35,.6],[.6,.6]];
function ribbon(T,s0,s1,ds,runs){
  const rows=Math.round((s1-s0)/ds)+1;const pos=[],nor=[],uv=[],ed=[],ao=[],cu=[],td=[],idx=[];let base=0;
  for(const run of runs){const pts=run.pts,m=pts.length;let acc=run.u0??0;const us=[acc];for(let i=1;i<m;i++){acc+=Math.hypot(pts[i][0]-pts[i-1][0],pts[i][1]-pts[i-1][1]);us.push(acc)}
    for(let j=0;j<rows;j++){const s=Math.min(s0+j*ds,s1);T.sample(s,o);
      for(let i=0;i<m;i++){const [x,h]=pts[i];const a=pts[Math.max(0,i-1)],b=pts[Math.min(m-1,i+1)];let tx=b[0]-a[0],ty=b[1]-a[1];const l=Math.hypot(tx,ty);tx/=l;ty/=l;let nx=-ty,ny=tx;if(run.flip){nx=-nx;ny=-ny}
        pos.push(o.p.x+o.r.x*x+o.u.x*h,o.p.y+o.r.y*x+o.u.y*h,o.p.z+o.r.z*x+o.u.z*h);nor.push(o.r.x*nx+o.u.x*ny,o.r.y*nx+o.u.y*ny,o.r.z*nx+o.u.z*ny);
        const q=run.deck?x:us[i];uv.push(q,s);td.push(o.r.x*tx+o.u.x*ty,o.r.y*tx+o.u.y*ty,o.r.z*tx+o.u.z*ty);ed.push(run.edge??0);ao.push(run.ao?run.ao[Math.min(i,run.ao.length-1)]:1);cu.push(o.curv)}}
    for(let j=0;j<rows-1;j++)for(let i=0;i<m-1;i++){const a=base+j*m+i,b=a+1,c=a+m,d=c+1;if(run.flip)idx.push(a,c,b,b,c,d);else idx.push(a,b,c,b,d,c)}
    base+=rows*m}
  const g=new THREE.BufferGeometry();const A=(n,a,k)=>g.setAttribute(n,new THREE.Float32BufferAttribute(a,k));A('position',pos,3);A('normal',nor,3);A('uv',uv,2);A('edge',ed,1);A('ao',ao,1);A('curv',cu,1);A('tdir',td,3);g.setIndex(idx);g.computeBoundingSphere();return g;
}
const shellRuns=()=>{const R=[];half.forEach((p,i)=>{R.push({pts:p,edge:edgeOf[i],ao:aoOf[i],u0:i*1.7,flip:false});R.push({pts:p.map(([x,h])=>[-x,h]),edge:edgeOf[i],ao:aoOf[i],u0:i*1.7+40,flip:true})});return R};
export function solidSpans(T){ // [s0,s1] ranges that have a deck
  const out=[];let a=0;for(const g of T.segs)if(g.gap||g.rail){out.push([a,g.s0]);a=g.s1}out.push([a,T.length]);return out}
export function buildTrackMesh(T,scene){
  const deckM=deckMaterial(),shellM=shellMaterial();const grp=new THREE.Group();grp.name='track';
  for(const [a,b] of solidSpans(T)){const n=Math.max(1,Math.round((b-a)/120));for(let i=0;i<n;i++){const s0=Math.round((a+(b-a)*i/n)/2)*2,s1=i===n-1?b:Math.round((a+(b-a)*(i+1)/n)/2)*2;
      const d=new THREE.Mesh(ribbon(T,s0,s1,1,[{pts:DECK,deck:true,ao:[.55,.9,1,1,1,.9,.55]}]),deckM);const sh=new THREE.Mesh(ribbon(T,s0,s1,1,shellRuns()),shellM);
      for(const m of [d,sh]){m.castShadow=m.receiveShadow=true;m.matrixAutoUpdate=false;grp.add(m)}}
    // end caps
    for(const [s,dir] of [[a,-1],[b,1]]){T.sample(s,o);const sh=new THREE.Shape();const pts=[...DECK.map(p=>[...p]),...half.map(h=>h[1])];const L=half.map(h=>[-h[1][0],h[1][1]]).reverse();const all=[...pts,...L];sh.moveTo(...all[0]);for(const p of all.slice(1))sh.lineTo(...p);
      const g=new THREE.ShapeGeometry(sh);const c=g.attributes.position.count;for(const [n,k,v] of [['edge',1,2],['ao',1,.6],['curv',1,0]])g.setAttribute(n,new THREE.Float32BufferAttribute(new Array(c*k).fill(v),k));const td=[];for(let i=0;i<c;i++)td.push(o.r.x,o.r.y,o.r.z);g.setAttribute('tdir',new THREE.Float32BufferAttribute(td,3));
      const nm=[];for(let i=0;i<c;i++)nm.push(o.f.x*dir,o.f.y*dir,o.f.z*dir);
      const m4=new THREE.Matrix4().makeBasis(o.r,o.u,o.r.clone().cross(o.u)).setPosition(o.p);g.applyMatrix4(m4);g.setAttribute('normal',new THREE.Float32BufferAttribute(nm,3));
      const mat=capMat??=(()=>{const m=shellM.clone();m.side=THREE.DoubleSide;return m})();grp.add(new THREE.Mesh(g,mat))}}
  scene.add(grp);return {group:grp,deckM,shellM};
}
let capMat;
export function tube(T,s0,s1,xf,hf,rad,seg=7,ds=2){ // pipe following the track at lateral x(s), height h(s)
  const rows=Math.round((s1-s0)/ds)+1,pos=[],nor=[],uv=[],col=[],idx=[];
  for(let j=0;j<rows;j++){const s=s0+(s1-s0)*j/(rows-1);T.sample(s,o);const x=xf(s),h=hf(s);for(let i=0;i<=seg;i++){const a=i/seg*Math.PI*2,c=Math.cos(a),q=Math.sin(a);const nx=o.r.x*c+o.u.x*q,ny=o.r.y*c+o.u.y*q,nz=o.r.z*c+o.u.z*q;
      pos.push(o.p.x+o.r.x*x+o.u.x*h+nx*rad,o.p.y+o.r.y*x+o.u.y*h+ny*rad,o.p.z+o.r.z*x+o.u.z*h+nz*rad);nor.push(nx,ny,nz);uv.push(i/seg*rad*6.28,s);col.push(1,.35,q>0?.2:0,1)}}
  const m=seg+1;for(let j=0;j<rows-1;j++)for(let i=0;i<seg;i++){const a=j*m+i;idx.push(a,a+m,a+1,a+1,a+m,a+m+1)}
  const g=new THREE.BufferGeometry();g.setAttribute('position',new THREE.Float32BufferAttribute(pos,3));g.setAttribute('normal',new THREE.Float32BufferAttribute(nor,3));g.setAttribute('uv',new THREE.Float32BufferAttribute(uv,2));g.setAttribute('color',new THREE.Float32BufferAttribute(col,4));g.setIndex(idx);return g}
