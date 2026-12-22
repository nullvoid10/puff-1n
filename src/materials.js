// TSL materials built on real CC0 PBR texture sets (see CREDITS.md).
import * as THREE from 'three/webgpu';
import {normalMap,normalViewGeometry,Fn,texture,uv,vec2,vec3,vec4,float,mix,smoothstep,saturate,positionWorld,normalWorld,normalWorldGeometry,normalLocal,positionLocal,normalView,tangentWorld,cameraViewMatrix,fract,floor,abs,max,min,step,dot,pow,attribute,vertexColor,normalize,cameraPosition,sin,cos,hash,instanceIndex,luminance,positionGeometry,normalGeometry,faceDirection,exp,transformNormalToView,TBNViewMatrix,varying,uniform,frontFacing,modelWorldMatrix} from 'three/tsl';
import {sunDir,time} from './env.js';
export const TEX={};export const padCentre=uniform(new THREE.Vector2(-292,500));
export async function loadTextures(renderer,onP){
  const L=new THREE.TextureLoader(),names=['deck_c','deck_n','deck_arm','paint_c','paint_n','rust_c','rust_n','concrete_c','mossc_c','cliff_c','cliff_n','cliff2_c','cliff2_n','grass_c','steel_arm'];const jobs=[];
  const one=(n,srgb,rep=true)=>L.loadAsync(`./textures/${n}.webp`).then(t=>{t.colorSpace=srgb?THREE.SRGBColorSpace:THREE.NoColorSpace;t.wrapS=t.wrapT=rep?THREE.RepeatWrapping:THREE.ClampToEdgeWrapping;t.anisotropy=8;TEX[n]=t});
  for(const n of names)jobs.push(one(n,n.endsWith('_c')));
  jobs.push(one('water_n',false),one('foam',false));
  let d=0;await Promise.all(jobs.map(j=>j.then(()=>onP?.(++d/jobs.length))));
}
const T=(n,u)=>texture(TEX[n],u);
const unN=(t,k=1)=>vec3(t.xy.mul(2).sub(1).mul(k),t.z.mul(2).sub(1));
export const noise2=p=>texture(TEX.foam,p).g;          // cheap fbm, tile = 1 uv
export const h21=Fn(([p])=>fract(sin(dot(p,vec2(127.1,311.7))).mul(43758.5453)));
// normal from a tangent-space map with world axes (box/track projection)
const applyN=(tn,tw,bw,nw)=>normalize(tw.mul(tn.x).add(bw.mul(tn.y)).add(nw.mul(tn.z)));
const toView=n=>normalize(cameraViewMatrix.mul(vec4(n,0)).xyz);

// ---------- running surface
export function deckMaterial(){
  const m=new THREE.MeshStandardNodeMaterial();const u=uv(); // x lateral metres, y = s metres
  const tw=attribute('tdir','vec3'),nw=normalWorldGeometry;const bw=nw.cross(tw).negate();
  const base=T('deck_c',u.mul(1/5)),n=T('deck_n',u.mul(1/5)),arm=T('deck_arm',u.mul(1/5));
  const near=smoothstep(30,6,positionWorld.sub(cameraPosition).length());const fine=T('deck_c',u.yx.mul(1/1.7)),fineN=T('deck_n',u.yx.mul(1/1.7));
  const n1=noise2(u.mul(1/46)),n2=noise2(u.mul(1/11).add(.37)),n3=noise2(u.mul(vec2(1/7,1/90)));
  // slabs: 3 lanes, staggered joints
  const lane=floor(u.x.add(7).div(4.667)),sy=u.y.div(6).add(h21(vec2(lane,3)).mul(0.7));const cell=vec2(lane,floor(sy));const r=h21(cell);
  const jx=abs(fract(u.x.add(7).div(4.667)).sub(.5)).sub(.5).abs().mul(4.667),jy=abs(fract(sy).sub(.5)).sub(.5).abs().mul(6);
  const j=min(jx,jy).add(n2.sub(.5).mul(.10));const joint=smoothstep(.060,.035,j);const edgeW=smoothstep(.26,.05,j).mul(smoothstep(.40,.55,n2));
  const lum=luminance(base.rgb).add(luminance(fine.rgb).sub(.22).mul(near).mul(.8));
  const crackN=T('foam',u.mul(1/8.5).add(h21(cell).mul(3))).r,crack=smoothstep(.80,.93,crackN).mul(smoothstep(.44,.60,n2.mul(.6).add(r.mul(.4))));
  let c=mix(vec3(.105,.080,.060),vec3(.60,.495,.375),smoothstep(.10,.62,lum.add(r.sub(.5).mul(.20)).add(n1.sub(.5).mul(.42))));
  c=c.mul(mix(.72,1.12,r));c=mix(c,c.mul(vec3(.55,.53,.52)),smoothstep(.45,.8,n3).mul(.65));          // rubbered racing line streaks
  c=mix(c,vec3(.70,.62,.50),edgeW.mul(.6));                               // chipped slab edges
  // worn paint: edge lines and centre dashes
  const wear=smoothstep(.36,.60,n2.mul(.6).add(lum.mul(.55)).add(n1.mul(.15)));
  const line=smoothstep(.13,.09,abs(abs(u.x).sub(5.95))).mul(wear);const dash=smoothstep(.10,.07,abs(u.x)).mul(step(.5,fract(u.y.div(9)))).mul(wear);
  c=mix(c,vec3(.86,.83,.76),line.mul(.85));c=mix(c,vec3(.95,.38,.08),dash.mul(.75));
  // moss in joints and at the kerb
  const side=smoothstep(4.6,6.9,abs(u.x).add(n1.sub(.5).mul(3.4)));const mo=saturate(side.mul(smoothstep(.35,.62,n2.add(side.mul(.22)))).add(joint.mul(smoothstep(.55,.66,n1.mul(.6).add(n2.mul(.4)).add(side.mul(.3)))).mul(.9)));
  const mc=T('mossc_c',u.mul(1/3)).rgb;const moss=mix(vec3(.10,.17,.025),vec3(.36,.46,.075),luminance(mc).mul(2.6));
  c=mix(c,vec3(.045,.04,.036),joint.mul(.8));c=mix(c,vec3(.05,.042,.035),crack.mul(.8));c=mix(c,moss,mo.mul(.92));
  m.colorNode=c.mul(mix(.55,1,arm.r)).mul(attribute('ao','float'));
  const wet=smoothstep(.52,.70,noise2(u.mul(vec2(1/23,1/61)).add(.61)));
  m.roughnessNode=mix(mix(arm.g.mul(.72).add(.12),.30,wet.mul(.75)),.95,mo);
  m.metalnessNode=float(0);
  let tn=unN(n,mix(1.7,.7,wet)).add(vec3(unN(fineN,1.1).xy.mul(near),0));tn=tn.add(vec3(0,smoothstep(.10,.0,jy).mul(.35),0));
  m.normalNode=toView(applyN(tn,tw,bw,nw));
  return m;
}
// chipped white paint over rust. col = paint colour
export function paintLayer({u,col,nz,streakV,rustAmt=float(.5),mask=float(0),scale=1/4}){
  const p=T('paint_c',u.mul(scale)),lum=p.r;const bare=smoothstep(.30,.13,lum); // the scan's own flaked areas
  const n1=noise2(u.mul(1/17)),n2=noise2(u.mul(1/3.7).add(.2)),st=noise2(vec2(u.x.mul(1/2.3),u.y.mul(1/40)).add(.5));
  const chip=smoothstep(.60,.645,n1.mul(.55).add(n2.mul(.45)).add(rustAmt.sub(.5).mul(.34)).add(mask.mul(.30)));
  const rim=smoothstep(.50,.61,n1.mul(.55).add(n2.mul(.45)).add(rustAmt.sub(.5).mul(.34)).add(mask.mul(.30))).sub(chip);
  const ru=T('rust_c',u.mul(1/2.2)).rgb;const rust=mix(vec3(.26,.09,.03),vec3(.66,.29,.11),luminance(ru).mul(3.0));
  let c=col.mul(mix(.80,1.10,lum.mul(1.6))).mul(mix(.86,1.05,n1));
  const s=smoothstep(.50,.78,st.add(mask.mul(.38)).add(rustAmt.mul(.12)));
  c=mix(c,c.mul(vec3(.72,.50,.33)),s.mul(.75));c=mix(c,vec3(.74,.34,.11),rim.mul(.75));
  const k=saturate(chip.add(bare.mul(.55).mul(rustAmt)));c=mix(c,rust,k);
  return {c,rough:mix(mix(.36,.55,n2),.88,k),metal:k.mul(.15),k};
}
export function shellMaterial(){
  const m=new THREE.MeshStandardNodeMaterial();const u=uv(),e=attribute('edge','float'); // u.x along profile, u.y = s, edge: 0 kerb,1 side,2 under
  const tw=attribute('tdir','vec3'),nw=normalWorldGeometry,bw=nw.cross(tw).negate();
  const jy=abs(fract(u.y.div(8)).sub(.5)).sub(.5).abs().mul(8);const jm=smoothstep(.5,.0,jy);
  const curv=attribute('curv','float');
  const block=step(.5,fract(u.y.div(4)));const kerb=smoothstep(.5,.4,e);
  const white=vec3(.86,.835,.765);const col=mix(white,mix(white,vec3(.90,.20,.055),block),kerb.mul(smoothstep(.0035,.006,abs(curv))));
  const under=smoothstep(1.4,2,e);
  const P=paintLayer({u:vec2(u.x,u.y),col:mix(col,vec3(.50,.45,.40),under.mul(.12)),rustAmt:mix(float(.36),float(.30),under),mask:jm.mul(.8).add(noise2(u.mul(1/60)).mul(.2))});
  let c=P.c;const seam=smoothstep(.05,.02,jy);c=c.mul(float(1).sub(seam.mul(.75)));
  const g=noise2(positionWorld.xz.mul(1/9)).mul(.6).add(noise2(u.mul(1/2.3)).mul(.4));const up=normalWorldGeometry.y;
  const mo=smoothstep(.52,.62,g.add(smoothstep(.4,1,up).mul(.09))).mul(smoothstep(-.1,.6,up)).mul(.85);
  c=mix(c,mix(vec3(.10,.17,.025),vec3(.33,.45,.08),noise2(u.mul(.9))),mo);
  m.colorNode=c.mul(attribute('ao','float'));m.roughnessNode=mix(P.rough,.95,mo);m.metalnessNode=P.metal;
  let tn=mix(unN(T('paint_n',u.mul(1/4)),.8),unN(T('rust_n',u.mul(1/2.2)),1.2),P.k);tn=tn.add(vec3(0,smoothstep(.12,0,jy).mul(.5),0));
  m.normalNode=toView(applyN(normalize(tn),tw,bw,nw));return m;
}
// ---------- rock (tri-planar, world space so instances never repeat)
const tri=(n,p,s,w)=>T(n,p.zy.mul(s)).mul(w.x).add(T(n,p.xz.mul(s)).mul(w.y)).add(T(n,p.xy.mul(s)).mul(w.z));
const triN=(n,p,s,w,nw,k)=>{const a=unN(T(n,p.zy.mul(s)),k),b=unN(T(n,p.xz.mul(s)),k),c=unN(T(n,p.xy.mul(s)),k);
  return normalize(vec3(nw.x,a.y.add(nw.y),a.x.add(nw.z)).mul(w.x).add(vec3(b.x.add(nw.x),nw.y,b.y.add(nw.z)).mul(w.y)).add(vec3(c.x.add(nw.x),c.y.add(nw.y),nw.z).mul(w.z)))};
export function rockMaterial({terrain=false,lod=false}={}){
  const m=new THREE.MeshStandardNodeMaterial();const p=positionWorld,nw=normalWorldGeometry;
  const w0=pow(abs(nw),vec3(5)),w=w0.div(w0.x.add(w0.y).add(w0.z));
  const vc=terrain?vec4(attribute('ao','float'),1,0,1):vertexColor();
  const far=smoothstep(140,520,p.sub(cameraPosition).length());
  const a=tri('cliff2_c',p,1/11,w).rgb,b=tri('cliff_c',p.add(vec3(0,noise2(p.xz.mul(1/140)).mul(18),0)),1/27,w).rgb;
  const la=luminance(a),lb=luminance(b);const n1=noise2(p.xz.mul(1/120)),n2=noise2(vec2(p.x.add(p.z).mul(1/55),p.y.mul(1/30)));
  const strata=noise2(vec2(p.x.add(p.z).mul(1/900),p.y.add(n1.mul(9)).mul(1/42)));
  const d=la.mul(.55).add(lb.mul(.75));
  let c=mix(vec3(.17,.145,.125),vec3(.80,.69,.56),smoothstep(.05,.42,d.add(strata.sub(.5).mul(.16))));
  c=mix(c,c.mul(vec3(1.22,.92,.66)),smoothstep(.45,.75,n2).mul(.7));
  c=mix(c,c.mul(vec3(.62,.66,.72)),smoothstep(.55,.8,n1).mul(.5));
  // dark runoff streaks, lichen/ivy tint on ledges
  const st=noise2(vec2(p.x.mul(1/6).add(p.z.mul(1/7)),p.y.mul(1/85)));c=c.mul(mix(1,.55,smoothstep(.52,.72,st.add(vc.b.mul(.3))).mul(float(1).sub(w.y))));
  const g0=noise2(p.xz.mul(1/13)),g1=noise2(p.xz.mul(1/3.1));
  const slope=nw.y.add(g0.sub(.5).mul(.34)).add(g1.sub(.5).mul(.24));
  const alt=smoothstep(3,8,p.y.add(g0.mul(3)));
  let gr=(terrain?smoothstep(.60,.76,slope):saturate(smoothstep(.50,.68,slope).mul(mix(.6,1,vc.g)).add(smoothstep(.35,.6,vc.g.mul(slope.add(.35)))))).mul(alt);
  const gt=T('grass_c',p.xz.mul(1/3.6)).rgb,gl=luminance(gt);const gm=noise2(p.xz.mul(1/38));
  const grass=mix(mix(vec3(.055,.135,.016),vec3(.20,.36,.045),smoothstep(.10,.45,gl)),vec3(.44,.47,.09),smoothstep(.45,.8,gm).mul(.55).mul(gl.mul(1.6).add(.4)));
  if(terrain){const q=p.xz.sub(padCentre);const sl=q.div(7),jn=min(abs(fract(sl.x).sub(.5)).sub(.5).abs(),abs(fract(sl.y).sub(.5)).sub(.5).abs()).mul(7);const ap=smoothstep(50,41,q.length().add(g0.sub(.5).mul(16)));const cc=mix(vec3(.24,.21,.175),vec3(.62,.55,.45),luminance(T('deck_c',p.xz.mul(1/5)).rgb).mul(2).add(h21(floor(sl)).sub(.5).mul(.25)));gr=gr.mul(float(1).sub(ap.mul(smoothstep(.05,.16,jn)).mul(smoothstep(.68,.55,g1.mul(.5).add(g0.mul(.5))))));c=mix(c,cc,ap)}
  // creepers hanging over the cliff rim
  const creep=smoothstep(.55,.70,noise2(vec2(p.x.add(p.z).mul(1/15),p.y.mul(1/34))).add(smoothstep(-.1,.4,nw.y).mul(.10)).add(vc.g.mul(.12))).mul(smoothstep(6,14,p.y)).mul(.8);
  c=mix(c,mix(vec3(.045,.11,.018),vec3(.17,.30,.045),la.mul(2.4)),creep);
  c=mix(c,grass,gr);
  // wet band, algae and barnacles at the tide line
  const wet=smoothstep(4.2,.6,p.y.add(g0.mul(2.6)));c=mix(c,c.mul(vec3(.34,.36,.33)),wet);c=mix(c,vec3(.13,.17,.04),wet.mul(smoothstep(.5,.7,g1)).mul(.6));
  const ao=pow(vc.r,1.15);m.colorNode=c.mul(mix(.44,1,ao)).mul(mix(vec3(1.16,1.0,.86),vec3(1),ao));m.aoNode=ao;
  m.roughnessNode=mix(mix(float(.86),.95,gr),.28,wet.mul(.8));
  if(!lod){const nn=triN('cliff2_n',p,1/11,w,nw,mix(1.5,.5,gr));const nb=triN('cliff_n',p,1/27,w,nw,1.3);m.normalNode=toView(normalize(mix(nn,nb,.45).add(nw.mul(gr.mul(1.2)))));}
  return m;
}
// ---------- structures: metre UVs from the kit, vertex colour R=AO G=grime B=moss
export function structureMaterials(){
  const M={};const nm=(a,k)=>T(a,k);
  const paint=(col,rustAmt,scale=1/4,nk=1)=>{const m=new THREE.MeshStandardNodeMaterial();const vc=vertexColor(),u=uv();
    const P=paintLayer({u,col,rustAmt:float(rustAmt),mask:vc.g.mul(.9),scale});const g=noise2(u.mul(1/2.7)).mul(.5).add(noise2(positionWorld.xz.mul(1/11)).mul(.5));
    const mo=smoothstep(.50,.62,g.mul(.72).add(vc.b.mul(.34))).mul(smoothstep(-.3,.5,normalWorldGeometry.y.add(vc.b.mul(.4))));
    m.colorNode=mix(P.c,mix(vec3(.08,.15,.02),vec3(.30,.42,.07),g),mo).mul(mix(.22,1,vc.r));m.aoNode=vc.r;m.roughnessNode=mix(P.rough,.95,mo);m.metalnessNode=P.metal;
    m.normalNode=normalMap(mix(T('paint_n',u.mul(scale)),T('rust_n',u.mul(scale*1.8)),P.k),vec2(nk));return m};
  M.white_paint=paint(vec3(.86,.84,.785),.46);M.red_steel=paint(vec3(.50,.125,.065),.55);M.orange_paint=paint(vec3(.93,.33,.055),.40);M.prop_orange_paint=paint(vec3(.95,.31,.05),.40,1/1.1,1.6);M.prop_white_paint=paint(vec3(.86,.84,.785),.44,1/1.1,1.6);M.prop_red_steel=paint(vec3(.62,.13,.06),.5,1/1.1,1.6);
  {const m=new THREE.MeshStandardNodeMaterial(),vc=vertexColor(),u=uv();const a=T('concrete_c',u.mul(1/5)),n1=noise2(u.mul(1/19)),st=noise2(vec2(u.x.mul(1/3),u.y.mul(1/46)));const l=luminance(a.rgb);
    let c=mix(vec3(.30,.275,.25),vec3(.74,.70,.62),smoothstep(.12,.52,l.add(n1.sub(.5).mul(.3))));c=mix(c,c.mul(vec3(.52,.44,.36)),smoothstep(.5,.75,st.add(vc.g.mul(.35))).mul(.8));
    const g=noise2(positionWorld.xz.add(positionWorld.yy).mul(1/10));const mo=smoothstep(.50,.64,g.mul(.7).add(noise2(u.mul(1/2)).mul(.18)).add(vc.b.mul(.34)));c=mix(c,mix(vec3(.08,.15,.02),vec3(.27,.38,.07),l.mul(2)),mo);
    const wet=smoothstep(4,.5,positionWorld.y);c=mix(c,c.mul(vec3(.35,.38,.33)),wet);
    m.colorNode=c.mul(mix(.22,1,vc.r));m.aoNode=vc.r;m.roughnessNode=mix(float(.88),.35,wet);m.normalNode=normalMap(T('deck_n',u.mul(1/3)),vec2(1.3));M.concrete=m}
  {const m=new THREE.MeshStandardNodeMaterial(),vc=vertexColor(),u=uv();const l=luminance(T('rust_c',u.mul(1/2.5)).rgb);m.colorNode=mix(vec3(.13,.045,.018),vec3(.55,.22,.075),l.mul(3)).mul(mix(.25,1,vc.r));m.roughnessNode=float(.88);m.metalnessNode=float(.2);m.normalNode=normalMap(T('rust_n',u.mul(1/1.4)),vec2(1.3));M.rust=m;const p=m.clone();M.prop_rust=p}
  {const m=new THREE.MeshStandardNodeMaterial(),vc=vertexColor(),u=uv();const s=T('steel_arm',u.mul(1/2));m.colorNode=vec3(.10,.105,.115).mul(mix(.6,1.3,noise2(u.mul(1/3)))).mul(mix(.3,1,vc.r));m.roughnessNode=s.g.mul(.6).add(.15);m.metalnessNode=float(.75);M.dark_metal=m}
  {const m=new THREE.MeshStandardNodeMaterial();m.colorNode=vec3(.02,.05,.06);m.roughnessNode=float(.08);m.metalnessNode=float(.2);M.glass=m}
  {const m=new THREE.MeshStandardNodeMaterial();m.colorNode=vec3(0);m.emissiveNode=vec3(.10,1.0,.92).mul(2.6);M.light_glow=m}
  return M;
}
// ---------- foliage (atlas, vertex colour R=AO G=wind B=phase)
export function foliageMaterial(tex,{flower=false}={}){
  const m=new THREE.MeshStandardNodeMaterial({side:THREE.DoubleSide});const a=texture(tex.color,uv()),vc=vertexColor(),rt=texture(tex.rt,uv());
  const wind=vc.g,ph=vc.b.mul(6.28);const wp=modelWorldMatrix.mul(vec4(positionLocal,1)).xyz;
  const t=time;const gust=sin(t.mul(1.1).add(wp.x.mul(.045)).add(wp.z.mul(.06))).mul(.5).add(.6);
  m.positionNode=Fn(()=>{const p=positionLocal.toVar();const w=wind.mul(wind);p.x.addAssign(sin(t.mul(2.3).add(ph).add(positionLocal.x.mul(.6))).mul(.07).mul(gust).mul(w).add(gust.sub(.6).mul(.10).mul(w)));p.z.addAssign(sin(t.mul(1.9).add(ph.mul(1.7)).add(positionLocal.z.mul(.5))).mul(.07).mul(gust).mul(w));p.y.addAssign(sin(t.mul(4.1).add(ph.mul(2.3))).mul(.015).mul(w));return p})();
  const hue=noise2(positionWorld.xz.mul(1/31)),col=a.rgb.mul(mix(vec3(.84,.94,.74),vec3(1.22,1.10,.92),hue)).mul(1.25);
  const ao=mix(.28,1,vc.r);m.colorNode=vec4(col.mul(ao),1);m.opacityNode=a.a;m.alphaTestNode=mix(float(.48),float(.22),smoothstep(15,160,positionWorld.sub(cameraPosition).length()));m.aoNode=vc.r;
  m.roughnessNode=float(.95);m.metalnessNode=float(0);
  // light bleeding through leaves towards the viewer
  const V=normalize(cameraPosition.sub(positionWorld)),back=saturate(dot(V.negate(),sunDir)),thin=rt.g.mul(.8).add(.2);
  m.emissiveNode=col.mul(vec3(1.0,1.02,.55)).mul(thin).mul(ao).mul(ao).mul(back.pow(2.2).mul(1.15).add(.16));
  m.normalNode=normalize(normalViewGeometry);
  return m;
}
