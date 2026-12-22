// Track centre line and frames. Pure math: used by physics, mesh building, placement and offline tools.
// Frame: F forward, U deck normal, R right = F x U.  Position = P + R*x + U*h.
const D2R=Math.PI/180, TAU=Math.PI*2;
export const HALF_W=7;           // drivable half width
export const STEP=0.5;           // integration step (m)
const smooth=t=>{t=t<0?0:t>1?1:t;return t*t*t*(t*(t*6-15)+10)};
// trapezoid window with smooth shoulders, e = shoulder fraction; integral over 0..1 is (1-e)
const win=(t,e)=>t<e?smooth(t/e):t>1-e?smooth((1-t)/e):1;

export const START={x:-120,y:27,z:-560,heading:0};
export function course(){
  const S=[];
  const run=(len,o={})=>S.push({kind:'run',len,turn:0,bank:0,...o});
  const loop=(r,drift,o={})=>S.push({kind:'loop',len:TAU*r/(1-.16),r,drift,...o});
  const twist=(len,r,dir=1,o={})=>S.push({kind:'twist',len,r,dir,...o});
  run(150,{pitch:0,tag:'start'});
  run(190,{turn:-52,bank:-15,pitch:-2,tag:'meadow'});
  run(110,{pitch:0,tag:'loop1_in'});
  loop(29,-19,{tag:'loop1'});
  run(110,{pitch:-4,tag:'descent'});
  run(230,{turn:100,bank:26,pitch:0,tag:'bankR'});
  run(60,{pitch:0});
  run(230,{turn:-88,bank:-24,pitch:0,tag:'bankL'});
  run(190,{pitch:0,tag:'arch'});
  run(60,{pitch:13,tag:'ramp1'});
  run(105,{pitch:-9,tag:'gap1',gap:true});
  run(110,{pitch:0,tag:'land1'});
  run(270,{turn:62,bank:8,pitch:3,tag:'rails',rail:true});
  run(70,{pitch:5,tag:'rail_out'});
  run(500,{turn:-335,bank:-25,pitch:5.6,tag:'spiral'});
  run(110,{pitch:0,tag:'vista'});
  twist(190,9,1,{tag:'corkscrew'});
  run(60,{pitch:0});
  run(80,{pitch:-30,tag:'plunge'});
  run(34,{pitch:-30,tag:'plunge'});
  run(110,{pitch:0,tag:'loop2_in'});
  loop(35,21,{tag:'loop2'});
  run(70,{pitch:0});
  run(300,{turn:112,bank:27,pitch:2,tag:'bankR2'});
  run(190,{turn:-48,bank:-20,pitch:0,tag:'bankL2'});
  run(230,{turn:92,bank:25,pitch:0,tag:'bankR3'});
  run(90,{pitch:0,tag:'run2'});
  run(60,{pitch:14,tag:'ramp2'});
  run(120,{pitch:-8,tag:'gap2',gap:true});
  run(110,{pitch:0,tag:'land2'});
  run(170,{pitch:0,tag:'final'});
  run(130,{pitch:0,tag:'outro'});
  return S;
}

export function buildTrack(){
  const segs=course(); let total=0;
  for(const g of segs){g.len=Math.round(g.len/STEP)*STEP;g.s0=total;total+=g.len;g.s1=total;}
  const n=Math.round(total/STEP)+1;
  const P=new Float32Array(n*3),F=new Float32Array(n*3),U=new Float32Array(n*3),R=new Float32Array(n*3);
  const width=new Float32Array(n), curv=new Float32Array(n), pitchA=new Float32Array(n), bankA=new Float32Array(n);
  let psi=START.heading*D2R,th=0,bx=START.x,by=START.y,bz=START.z,i=0;
  for(const g of segs){
    const m=Math.round(g.len/STEP); const psi0=psi,th0=th, th1=g.kind==='run'?(g.pitch??0)*D2R:th0; let acc=0,ix=0;
    const e=g.kind==='loop'?.16:Math.min(.5,45/g.len); 
    for(let k=0;k<=m;k++){ const t=k/m;
      if(k>0){const w=win(t-.5/m,e)/(1-e)/m;acc+=w;}
      const ps=psi0+(g.turn||0)*D2R*acc; let q=th0+(th1-th0)*smooth(t), ph=(g.bank||0)*D2R*win(t,Math.min(.5,60/g.len)), off=0;
      if(g.kind==='loop'){q=th0+TAU*acc;off=g.drift*smooth((t-.12)/.76);}
      if(g.kind==='twist'){ph=g.dir*TAU*smooth(t);}
      const Dx=-Math.sin(ps),Dz=Math.cos(ps),c=Math.cos(q),s=Math.sin(q);
      if(k>0){bx+=Dx*c*STEP;by+=s*STEP;bz+=Dz*c*STEP;}
      if(k===m&&g!==segs[segs.length-1]){break}
      const R0=[-Math.cos(ps),0,-Math.sin(ps)],U0=[-s*Dx,c,-s*Dz];
      const cp=Math.cos(ph),sp=Math.sin(ph);
      const Ux=cp*U0[0]+sp*R0[0],Uy=cp*U0[1]+sp*R0[1],Uz=cp*U0[2]+sp*R0[2];
      let x=bx+R0[0]*off,y=by,z=bz+R0[2]*off;
      if(g.kind==='twist'){const r=g.r*win(t,.3);x+=(U0[0]-Ux)*r;y+=(U0[1]-Uy)*r;z+=(U0[2]-Uz)*r;}
      P.set([x,y,z],i*3);U.set([Ux,Uy,Uz],i*3);width[i]=HALF_W;pitchA[i]=q;bankA[i]=ph;i++;
    }
    psi=psi0+(g.turn||0)*D2R; th=g.kind==='run'?th1:th0;
    if(g.kind==='loop'){bx+=-Math.cos(psi)*g.drift;bz+=-Math.sin(psi)*g.drift;}
  }
  // tangents by central difference, then re-orthogonalise U and derive R
  for(let k=0;k<n;k++){const a=Math.max(0,k-1)*3,b=Math.min(n-1,k+1)*3;let fx=P[b]-P[a],fy=P[b+1]-P[a+1],fz=P[b+2]-P[a+2];let l=Math.hypot(fx,fy,fz);fx/=l;fy/=l;fz/=l;
    let ux=U[k*3],uy=U[k*3+1],uz=U[k*3+2];const d=ux*fx+uy*fy+uz*fz;ux-=d*fx;uy-=d*fy;uz-=d*fz;l=Math.hypot(ux,uy,uz);ux/=l;uy/=l;uz/=l;
    F.set([fx,fy,fz],k*3);U.set([ux,uy,uz],k*3);R.set([fy*uz-fz*uy,fz*ux-fx*uz,fx*uy-fy*ux],k*3);}
  for(let k=8;k<n-8;k++){const a=(k-8)*3,b=(k+8)*3;curv[k]=((F[b]-F[a])*R[k*3]+(F[b+1]-F[a+1])*R[k*3+1]+(F[b+2]-F[a+2])*R[k*3+2])/(16*STEP);}
  const seg=tag=>segs.find(g=>g.tag===tag);
  const T={n,length:(n-1)*STEP,P,F,U,R,width,curv,pitch:pitchA,bank:bankA,segs,seg,
    segAt(s){for(const g of segs)if(s<g.s1)return g;return segs[segs.length-1]},
    // writes px,py,pz, fx.., ux.., rx.. into o
    sample(s,o){const q=Math.min(Math.max(s/STEP,0),n-1.0001),k=q|0,t=q-k,a=k*3,b=a+3;
      for(const [A,nm] of [[P,'p'],[F,'f'],[U,'u'],[R,'r']]){const v=o[nm];v.x=A[a]+(A[b]-A[a])*t;v.y=A[a+1]+(A[b+1]-A[a+1])*t;v.z=A[a+2]+(A[b+2]-A[a+2])*t;}
      o.curv=curv[k]+(curv[k+1]-curv[k])*t;return o;},
    isGap(s){const g=T.segAt(s);return !!g.gap}, isRail(s){const g=T.segAt(s);return !!g.rail}};
  return T;
}
