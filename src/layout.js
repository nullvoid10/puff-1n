// Level design: everything is placed in track space (s along, x lateral, h height).
export const LANES=[-4.2,0,4.2];
export function buildLayout(T){
  const L={nuts:[],pads:[],springs:[],drones:[],crates:[],gates:[],railBreaks:[],ramps:[]};const S=t=>T.seg(t);
  const nut=(s,x,h=1.15)=>L.nuts.push({s,x,h}), line=(s,n,x,d=5,h)=>{for(let i=0;i<n;i++)nut(s+i*d,typeof x==='function'?x(i/(n-1)):x,typeof h==='function'?h(i/(n-1)):h)};
  const arc=(s,len,n,x,top)=>line(s,n,x,len/(n-1),t=>1.15+top*4*t*(1-t));
  const pad=(s,x=0)=>L.pads.push({s,x}),drone=(s,x,h=1.3,o={})=>L.drones.push({s,x,h,...o}),crate=(s,x,n=1)=>{for(let i=0;i<n;i++)L.crates.push({s,x:x+i*1.75,h:0})};
  let g=S('start');line(62,7,0,6);pad(118);
  g=S('meadow');line(g.s0+8,14,t=>-3.6*Math.sin(t*3.1),9);crate(g.s0+70,2.6,2);line(g.s0+148,5,3,6);
  g=S('loop1_in');pad(g.s0+28);line(g.s0+44,5,0,7);
  g=S('loop1');line(g.s0+6,24,t=>0,g.len/24.5);
  g=S('descent');drone(g.s0+46,-3);drone(g.s0+64,3);arc(g.s0+78,40,7,0,2.8);
  g=S('bankR');line(g.s0+18,16,t=>3.8-1.2*Math.cos(t*6.28),11);crate(g.s0+120,-3.4,2);
  g=S('bankL');pad(g.s0-22,2);line(g.s0+14,16,t=>-3.8+1.2*Math.cos(t*6.28),11);drone(g.s0+130,1.5,1.3,{sway:3});
  g=S('arch');for(const x of[-3.6,3.6])line(g.s0+22,6,x,7);crate(g.s0+92,-.9,2);arc(g.s0+80,34,6,0,3);line(g.s0+128,6,0,7);
  g=S('ramp1');pad(g.s0+8);L.ramps.push(g.s1);L.gates.push({s:g.s0-26,cp:true});
  g=S('gap1');line(g.s0+10,9,0,9.5,t=>4.2+4.4*Math.sin(Math.min(1,t*1.15)*3.0));drone(g.s0+44,0,3.0,{air:1});drone(g.s0+70,0,3.2,{air:1});
  g=S('land1');L.gates.push({s:g.s0+48,cp:true});line(g.s0+20,6,-3,7);line(g.s0+66,5,0,7);
  g=S('rails');const r=g.s0;line(r+14,14,LANES[1],6,.95);line(r+106,8,LANES[2],6,.95);line(r+164,7,LANES[1],6,.95);line(r+212,8,LANES[0],6,.95);
  L.railBreaks.push([1,r+110,r+140],[2,r+166,r+196],[1,r+216,r+244]);drone(r+128,LANES[0],1.0);drone(r+184,LANES[0],1.0);drone(r+232,LANES[2],1.0);
  g=S('rail_out');L.gates.push({s:g.s0+36,cp:true});
  g=S('spiral');pad(g.s0+24,-2);line(g.s0+50,14,t=>-4+1.5*Math.sin(t*9),10);drone(g.s0+170,2.5,1.3,{sway:2});drone(g.s0+192,-2.5,1.3,{sway:2});pad(g.s0+226,0);line(g.s0+250,12,t=>3*Math.sin(t*12),10);crate(g.s0+350,-5.2,2);crate(g.s0+352,2.2,2);line(g.s0+380,9,-1,9);
  g=S('vista');arc(g.s0+20,56,9,0,3.4);pad(g.s0+88);
  g=S('corkscrew');line(g.s0+6,20,0,9);
  g=S('plunge');line(g.s0+6,14,t=>3.4*Math.sin(t*6.28),9);
  g=S('loop2_in');pad(g.s0+84);
  g=S('loop2');line(g.s0+6,14,-2.6,g.len/28);line(g.s0+g.len/2,14,2.6,g.len/28.5);
  g=S('bankR2');L.gates.push({s:g.s0-34,cp:true});line(g.s0+20,15,3.6,12);drone(g.s0+96,-2.5);drone(g.s0+116,0);drone(g.s0+136,2.5);crate(g.s0+226,-4.4,3);
  g=S('bankL2');pad(g.s0+6,-2.6);line(g.s0+20,12,t=>-3.4,10);drone(g.s0+116,2,1.3,{sway:2.6});
  g=S('bankR3');line(g.s0+8,16,t=>3.4*Math.cos(t*9.4),11.5);crate(g.s0+132,-1,2);
  g=S('run2');line(g.s0+10,7,0,7);L.gates.push({s:g.s0+16,cp:true});pad(g.s0+64);
  g=S('ramp2');L.ramps.push(g.s1);pad(g.s0+30);
  g=S('gap2');line(g.s0+10,11,0,9.5,t=>4.4+4.8*Math.sin(Math.min(1,t*1.12)*3.0));for(const k of[40,62,84])drone(g.s0+k,k===62?2:-1,3.3,{air:1});
  g=S('land2');for(const x of[-3.5,0,3.5])line(g.s0+26,8,x,8);
  g=S('final');for(const x of[-3,3])line(g.s0+18,14,x,9);L.goal=S('outro').s0+6;L.gates.push({s:L.goal,goal:true});
  return L;
}
