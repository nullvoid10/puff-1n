import {buildTrack,STEP} from '../src/track.js';import fs from 'fs';
const T=buildTrack();const {P,n}=T;let a=[1e9,1e9,1e9],b=[-1e9,-1e9,-1e9];for(let i=0;i<n;i++)for(let k=0;k<3;k++){a[k]=Math.min(a[k],P[i*3+k]);b[k]=Math.max(b[k],P[i*3+k])}
console.log('len',T.length,'min',a.map(v=>v|0),'max',b.map(v=>v|0));
for(const g of T.segs){const i=Math.round(g.s0/STEP)*3;console.log(String(g.s0|0).padStart(5),(g.tag||'-').padEnd(10),P[i]|0,P[i+1].toFixed(1),P[i+2]|0)}
// self clearance: closest approach of non-neighbouring points
let worst=[];for(let i=0;i<n;i+=8)for(let j=i+160;j<n;j+=8){const d=Math.hypot(P[i*3]-P[j*3],P[i*3+1]-P[j*3+1],P[i*3+2]-P[j*3+2]);if(d<22)worst.push([d,i*STEP,j*STEP])}
worst.sort((x,y)=>x[0]-y[0]);console.log('close',worst.slice(0,6).map(w=>w.map(v=>v.toFixed(0)).join('/')).join(' '));
let mx=0;for(let i=1;i<n;i++){const d=Math.hypot(P[i*3]-P[i*3-3],P[i*3+1]-P[i*3-2],P[i*3+2]-P[i*3-1]);mx=Math.max(mx,Math.abs(d-STEP))}console.log('max step err',mx.toFixed(3));
let W=b[0]-a[0]+200,H=b[2]-a[2]+200;let s='';for(let i=0;i<n-6;i+=6){const y=P[i*3+1];s+=`<line x1="${b[0]+100-P[i*3]}" y1="${b[2]+100-P[i*3+2]}" x2="${b[0]+100-P[i*3+18]}" y2="${b[2]+100-P[i*3+20]}" stroke="hsl(${200-y*2.2},90%,45%)" stroke-width="14"/>`}
for(const g of T.segs)if(g.tag){const i=Math.round(g.s0/STEP)*3;s+=`<text font-family="/System/Library/Fonts/Helvetica.ttc" x="${b[0]+112-P[i]}" y="${b[2]+100-P[i+2]}" font-size="22">${g.tag} ${P[i+1]|0}m</text>`}
fs.writeFileSync('shots/track.svg',`<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}"><rect width="100%" height="100%" fill="#fff"/>${s}</svg>`);
