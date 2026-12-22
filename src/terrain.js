// Two hero islands (start headland, launch island) as displaced height fields that meet the track deck.
import * as THREE from 'three/webgpu';
import {STEP} from './track.js';
import {rockMaterial} from './materials.js';
export class TrackIndex{ // 2D hash for nearest-track queries
  constructor(T,cell=24){this.T=T;this.c=cell;this.m=new Map();for(let i=0;i<T.n;i+=4){const k=this.key(T.P[i*3],T.P[i*3+2]);(this.m.get(k)||this.m.set(k,[]).get(k)).push(i)}}
  key(x,z){return Math.floor(x/this.c)+','+Math.floor(z/this.c)}
  nearest(x,z,rad=60,filter){let b=1e9,bi=-1;const n=Math.ceil(rad/this.c),cx=Math.floor(x/this.c),cz=Math.floor(z/this.c);for(let a=-n;a<=n;a++)for(let c=-n;c<=n;c++){const L=this.m.get((cx+a)+','+(cz+c));if(L)for(const i of L){if(filter&&!filter(i*STEP))continue;const d=Math.hypot(this.T.P[i*3]-x,this.T.P[i*3+2]-z);if(d<b){b=d;bi=i}}}return {d:b,i:bi,s:bi*STEP,y:bi<0?0:this.T.P[bi*3+1]}}
}
const fr=v=>v-Math.floor(v),H=(x,y)=>fr(Math.sin(x*127.1+y*311.7)*43758.5453);
export const vnoise=(x,y)=>{const i=Math.floor(x),j=Math.floor(y),u=x-i,v=y-j,a=u*u*(3-2*u),b=v*v*(3-2*v);return (H(i,j)*(1-a)+H(i+1,j)*a)*(1-b)+(H(i,j+1)*(1-a)+H(i+1,j+1)*a)*b};
export const fbm=(x,y,o=4)=>{let s=0,a=.5,n=0;for(let i=0;i<o;i++){s+=a*vnoise(x,y);n+=a;x=x*2.03+17.1;y=y*2.03+9.2;a*=.5}return s/n};
const ss=(a,b,x)=>{x=Math.min(1,Math.max(0,(x-a)/(b-a)));return x*x*(3-2*x)};
export const ISLES=[
 {name:'start',blobs:[[-150,-500,95],[-125,-400,72],[-95,-325,48],[-215,-430,60]],top:27,track:s=>s<470},
 {name:'launch',blobs:[[-330,600,150],[-250,500,135],[-395,720,78],[-200,620,115],[-300,440,100]],top:23.6,track:s=>s>4560},
];
export function islandHeight(isle,ix,x,z){
  let d=1e9;for(const [bx,bz,r] of isle.blobs){const q=Math.hypot(x-bx,z-bz)-r;const k=30,h=Math.max(k-Math.abs(d-q),0)/k;d=Math.min(d,q)-h*h*k*.25}
  d+=(fbm(x*.018,z*.018)-.5)*52+(vnoise(x*.11,z*.11)-.5)*9;
  const near=ix.nearest(x,z,72,isle.track);const flat=near.i<0?1:ss(8.5,58,near.d);let ty=near.i<0?isle.top:near.y;if(near.i>=0){const T=ix.T,k=near.i*3,lat=(x-T.P[k])*T.R[k]+(z-T.P[k+2])*T.R[k+2];ty+=T.R[k+1]*Math.max(-9.5,Math.min(9.5,lat))}
  const hills=(fbm(x*.02+4,z*.02,4)-.42)*(isle.name==='start'?26:9+26*ss(85,150,Math.hypot(x+300,z-560)));
  let top=isle.top*(1-0)+hills*flat; if(near.i>=0)top=top*flat+(ty-.42+(vnoise(x*.25,z*.25)-.5)*.25*ss(8.2,12,near.d)-(near.d<8.6?1.0:0))*(1-flat);
  const led=fbm(x*.05+9,z*.05,3);const e=ss(0,7+led*9,-d);let h=-13+(top+13)*Math.pow(e,.62);
  if(e<.98&&e>0)h+=Math.sin(h*.55+led*9)*1.1*(1-e)*e*4;
  return {h,d,e,near};
}
export function buildTerrain(T,ix,scene){
  const mat=rockMaterial({terrain:true}),out=[];
  for(const isle of ISLES){let x0=1e9,x1=-1e9,z0=1e9,z1=-1e9;for(const [x,z,r] of isle.blobs){x0=Math.min(x0,x-r-45);x1=Math.max(x1,x+r+45);z0=Math.min(z0,z-r-45);z1=Math.max(z1,z+r+45)}
    const st=2,nx=Math.ceil((x1-x0)/st),nz=Math.ceil((z1-z0)/st),W=nx+1;const hs=new Float32Array(W*(nz+1)),pos=new Float32Array(W*(nz+1)*3);
    for(let j=0;j<=nz;j++)for(let i=0;i<=nx;i++){const x=x0+i*st,z=z0+j*st,k=j*W+i,q=islandHeight(isle,ix,x,z);hs[k]=q.h;const w=q.e*(1-q.e)*4; // sideways displacement carves rock columns
      pos[k*3]=x+(fbm(z*.09,q.h*.10,3)-.5)*7*w;pos[k*3+1]=q.h;pos[k*3+2]=z+(fbm(x*.09+7,q.h*.10,3)-.5)*7*w}
    const ao=new Float32Array(hs.length);const sm=(i,j)=>hs[Math.min(nz,Math.max(0,j))*W+Math.min(nx,Math.max(0,i))];
    for(let j=0;j<=nz;j++)for(let i=0;i<=nx;i++){const h=sm(i,j);let o=0;for(const r of [1,3,6])for(let a=0;a<8;a++){const c=Math.round(Math.cos(a*.785)*r),s=Math.round(Math.sin(a*.785)*r);o+=Math.max(0,Math.min(1,(sm(i+c,j+s)-h)/(r*st*1.6)))}ao[j*W+i]=Math.max(.25,1-o/24*1.25)}
    const idx=[];for(let j=0;j<nz;j++)for(let i=0;i<nx;i++){const a=j*W+i,b=a+1,c=a+W,d=c+1;if(Math.max(hs[a],hs[b],hs[c],hs[d])<-9)continue;if((i+j)&1)idx.push(a,c,b,b,c,d);else idx.push(a,c,d,a,d,b)}
    const g=new THREE.BufferGeometry();g.setAttribute('position',new THREE.BufferAttribute(pos,3));g.setAttribute('ao',new THREE.BufferAttribute(ao,1));g.setIndex(idx);g.computeVertexNormals();
    const m=new THREE.Mesh(g,mat);m.castShadow=m.receiveShadow=true;m.name='terrain_'+isle.name;scene.add(m);out.push({mesh:m,isle,box:[x0,x1,z0,z1]})}
  return out;
}
