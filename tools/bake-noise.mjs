// Offline bakes: tileable 3D cloud noise, FFT ocean normal/height tile, foam tile, blue-ish 2D fbm.
import fs from 'fs';import {execFileSync as x} from 'child_process';
let seed=7;const rnd=()=>{seed=(seed*1664525+1013904223)>>>0;return seed/4294967296};
const clamp=v=>v<0?0:v>1?1:v, lerp=(a,b,t)=>a+(b-a)*t;
// ---------- 3D
const N=128;
function worley(f){const pts=new Float32Array(f*f*f*3);for(let i=0;i<pts.length;i++)pts[i]=rnd();
 return(x,y,z)=>{x*=f;y*=f;z*=f;const ix=x|0,iy=y|0,iz=z|0;let m=9;for(let c=-1;c<=1;c++)for(let b=-1;b<=1;b++)for(let a=-1;a<=1;a++){const gx=(ix+a+f)%f,gy=(iy+b+f)%f,gz=(iz+c+f)%f,o=(gx+f*(gy+f*gz))*3;const dx=ix+a+pts[o]-x,dy=iy+b+pts[o+1]-y,dz=iz+c+pts[o+2]-z;const d=dx*dx+dy*dy+dz*dz;if(d<m)m=d}return 1-Math.min(1,Math.sqrt(m))}}
function perlin(f){const g=new Float32Array(f*f*f*3);for(let i=0;i<g.length;i+=3){const u=rnd()*2-1,t=rnd()*6.2832,r=Math.sqrt(1-u*u);g[i]=r*Math.cos(t);g[i+1]=r*Math.sin(t);g[i+2]=u}
 const q=t=>t*t*t*(t*(t*6-15)+10);return(x,y,z)=>{x*=f;y*=f;z*=f;const ix=x|0,iy=y|0,iz=z|0,fx=x-ix,fy=y-iy,fz=z-iz,u=q(fx),v=q(fy),w=q(fz);const d=(a,b,c)=>{const o=(((ix+a)%f)+f*(((iy+b)%f)+f*((iz+c)%f)))*3;return g[o]*(fx-a)+g[o+1]*(fy-b)+g[o+2]*(fz-c)};
 return lerp(lerp(lerp(d(0,0,0),d(1,0,0),u),lerp(d(0,1,0),d(1,1,0),u),v),lerp(lerp(d(0,0,1),d(1,0,1),u),lerp(d(0,1,1),d(1,1,1),u),v),w)}}
const w4=worley(4),w8=worley(8),w16=worley(16),w32=worley(32),p4=perlin(4),p8=perlin(8),p16=perlin(16);
const out=Buffer.alloc(N*N*N*2);
for(let k=0,o=0;k<N;k++)for(let j=0;j<N;j++)for(let i=0;i<N;i++){const X=(i+.5)/N,Y=(j+.5)/N,Z=(k+.5)/N;const a=w4(X,Y,Z),b=w8(X,Y,Z),c=w16(X,Y,Z),d=w32(X,Y,Z);
 const pf=clamp((p4(X,Y,Z)+.5*p8(X,Y,Z)+.25*p16(X,Y,Z))*.75+.5), wf=a*.625+b*.25+c*.125; const base=clamp((pf-(1-wf)*.0-0)*.45+wf*.75-.05); const det=b*.45+c*.35+d*.2;
 out[o++]=clamp((base-.15)/.8)*255;out[o++]=clamp(det)*255;}
fs.writeFileSync('public/textures/noise3d.bin',out);console.log('noise3d');
// ---------- FFT ocean tile (static spectrum, animated in shader by layering)
const M=512;const re=new Float64Array(M*M),im=new Float64Array(M*M);const gauss=()=>{const u=Math.max(1e-9,rnd()),v=rnd();return Math.sqrt(-2*Math.log(u))*Math.cos(6.28318*v)};
const L=40,wind=[.8,.6],V=7,Lw=V*V/9.81;
for(let j=0;j<M;j++)for(let i=0;i<M;i++){const kx=(i<M/2?i:i-M)*6.28318/L,ky=(j<M/2?j:j-M)*6.28318/L,k=Math.hypot(kx,ky);if(k<1e-6)continue;const cs=(kx*wind[0]+ky*wind[1])/k;let P=Math.exp(-1/(k*Lw)**2)/k**4*(.25+.75*cs*cs)*Math.exp(-k*k*.0009);if(k<.5)P*=.15;const s=Math.sqrt(P);re[j*M+i]=gauss()*s;im[j*M+i]=gauss()*s}
function fft(r,i,off,st){const n=M;for(let a=1,b=0;a<n;a++){let bit=n>>1;for(;b&bit;bit>>=1)b^=bit;b^=bit;if(a<b){const p=off+a*st,q=off+b*st;[r[p],r[q]]=[r[q],r[p]];[i[p],i[q]]=[i[q],i[p]]}}
 for(let len=2;len<=n;len<<=1){const ang=6.283185307/len,wr=Math.cos(ang),wi=Math.sin(ang);for(let a=0;a<n;a+=len){let cr=1,ci=0;for(let b=0;b<len/2;b++){const p=off+(a+b)*st,q=off+(a+b+len/2)*st;const tr=r[q]*cr-i[q]*ci,ti=r[q]*ci+i[q]*cr;r[q]=r[p]-tr;i[q]=i[p]-ti;r[p]+=tr;i[p]+=ti;const t=cr*wr-ci*wi;ci=cr*wi+ci*wr;cr=t}}}}
for(let j=0;j<M;j++)fft(re,im,j*M,1);for(let i=0;i<M;i++)fft(re,im,i,M);
let sd=0;for(const v of re)sd+=v*v;sd=Math.sqrt(sd/re.length);for(let i=0;i<re.length;i++)re[i]/=sd;
let sl=0;const g=(i,j)=>re[((j+M)%M)*M+(i+M)%M];const nx=new Float64Array(M*M),ny=new Float64Array(M*M);for(let j=0;j<M;j++)for(let i=0;i<M;i++){nx[j*M+i]=g(i-1,j)-g(i+1,j);ny[j*M+i]=g(i,j-1)-g(i,j+1);sl+=nx[j*M+i]**2+ny[j*M+i]**2}
sl=Math.sqrt(sl/(2*M*M));const wn=Buffer.alloc(M*M*3);for(let i=0;i<M*M;i++){wn[i*3]=clamp(nx[i]/sl/6+.5)*255;wn[i*3+1]=clamp(ny[i]/sl/6+.5)*255;wn[i*3+2]=clamp(re[i]/6+.5)*255}
fs.writeFileSync('raw/w.ppm',Buffer.concat([Buffer.from(`P6\n${M} ${M}\n255\n`),wn]));x('cwebp',['-quiet','-q','95','raw/w.ppm','-o','public/textures/water_n.webp']);console.log('water');
// ---------- foam tile: R lacy foam, G soft fbm, B fine speckle
function w2(f){const p=new Float32Array(f*f*2).map(rnd);return(x,y)=>{x*=f;y*=f;const ix=x|0,iy=y|0;let a=9,b=9;for(let v=-1;v<=1;v++)for(let u=-1;u<=1;u++){const o=(((iy+v+f)%f)*f+(ix+u+f)%f)*2;const d=Math.hypot(ix+u+p[o]-x,iy+v+p[o+1]-y);if(d<a){b=a;a=d}else if(d<b)b=d}return b-a}}
const a1=w2(9),a2=w2(19),a3=w2(41),pp=perlin(6),pq=perlin(13),pr=perlin(27),ps=perlin(55);const fo=Buffer.alloc(M*M*3);
for(let j=0;j<M;j++)for(let i=0;i<M;i++){let X=i/M,Y=j/M;const wx=pp(X,Y,.1)*.06,wy=pp(X,Y,.6)*.06;const U=(X+wx+1)%1,W=(Y+wy+1)%1;const l=(q,k)=>1-clamp(q*k);const f=pp(X,Y,.3)+.5*pq(X,Y,.3)+.25*pr(X,Y,.3)+.12*ps(X,Y,.3);
 const lace=clamp(l(a1(U,W),3.2)*.75+l(a2(U,W),3)*.5+l(a3(U,W),2.6)*.3-.15);fo[(j*M+i)*3]=lace*255;fo[(j*M+i)*3+1]=clamp(f*.7+.5)*255;fo[(j*M+i)*3+2]=clamp(l(a3(U,W),2)*.6+ps(X,Y,.7)*.8)*255}
fs.writeFileSync('raw/f.ppm',Buffer.concat([Buffer.from(`P6\n${M} ${M}\n255\n`),fo]));x('cwebp',['-quiet','-q','92','raw/f.ppm','-o','public/textures/foam.webp']);console.log('foam');
