// Turquoise bay: displaced polar grid, FFT-baked normals, shore distance field for depth tint and foam, live sky reflection.
import * as THREE from 'three/webgpu';
import {If,Loop,Break,screenUV,positionView,cameraProjectionMatrix,cameraNear,cameraFar,perspectiveDepthToViewZ,viewportDepthTexture,viewportSharedTexture,int,interleavedGradientNoise,screenCoordinate,Fn,texture,uniform,vec2,vec3,vec4,float,mix,smoothstep,saturate,positionWorld,positionLocal,normalize,cameraPosition,cameraViewMatrix,dot,reflect,pow,exp,sin,cos,max,abs,varying,fract} from 'three/tsl';
import {sunDir,time,hazeColor} from './env.js';
import {TEX,noise2} from './materials.js';
export const BAY={cx:0,cz:480,half:1300,res:1024};
const WAVES=[[.9,.43,58,.30],[.55,.83,37,.20],[-.3,.95,23,.13],[.98,-.2,14.5,.075]]; // dir, wavelength, amplitude
export const waveHeight=(x,z,t)=>{let h=0;for(const [dx,dz,L,a] of WAVES){const k=6.2832/L;h+=a*Math.sin(k*(dx*x+dz*z)-Math.sqrt(9.81*k)*t)}return h};
export function shoreField(segments){ // segments: Float32Array list of filled waterline polygons drawn to a canvas, then exact distance transform
  const N=BAY.res,c=document.createElement('canvas');c.width=c.height=N;const g=c.getContext('2d',{willReadFrequently:true});g.fillStyle='#000';g.fillRect(0,0,N,N);const k=N/(2*BAY.half);g.setTransform(k,0,0,k,-(BAY.cx-BAY.half)*k,-(BAY.cz-BAY.half)*k);g.fillStyle='#fff';g.strokeStyle='#fff';g.lineWidth=2.6;
  segments(g);const d=g.getImageData(0,0,N,N).data;const INF=1e12;const f=new Float64Array(N*N);for(let i=0;i<N*N;i++)f[i]=d[i*4]>100?0:INF;
  const v=new Int32Array(N),z=new Float64Array(N+1),q=new Float64Array(N);const pass=(off,st)=>{for(let i=0;i<N;i++)q[i]=f[off+i*st];let n=0;v[0]=0;z[0]=-INF;z[1]=INF;for(let i=1;i<N;i++){let s;do{const r=v[n];s=((q[i]+i*i)-(q[r]+r*r))/(2*i-2*r)}while(s<=z[n]&&--n>=0);n++;v[n]=i;z[n]=s;z[n+1]=INF}n=0;for(let i=0;i<N;i++){while(z[n+1]<i)n++;f[off+i*st]=(i-v[n])**2+q[v[n]]}};
  for(let x=0;x<N;x++)pass(x,N);for(let y=0;y<N;y++)pass(y*N,1);
  const out=new Uint8Array(N*N);for(let i=0;i<N*N;i++)out[i]=Math.min(255,Math.sqrt(Math.min(f[i],1e9))/k*2.0); // 0.5 m units, up to 127 m
  const t=new THREE.DataTexture(out,N,N,THREE.RedFormat);t.minFilter=t.magFilter=THREE.LinearFilter;t.needsUpdate=true;return t;
}
export class Water{
  constructor(scene,env,shore){
    const rings=170,seg=220,pos=[],idx=[];for(let i=0;i<=rings;i++){const r=i===0?0:1.2*i+Math.pow(i/rings,6)*6300;for(let j=0;j<seg;j++){const a=j/seg*6.283185;pos.push(Math.cos(a)*r,0,Math.sin(a)*r)}}
    for(let i=0;i<rings;i++)for(let j=0;j<seg;j++){const a=i*seg+j,b=i*seg+(j+1)%seg,c=a+seg,d=b+seg;idx.push(a,b,c,b,d,c)}
    const g=new THREE.BufferGeometry();g.setAttribute('position',new THREE.Float32BufferAttribute(pos,3));g.setIndex(idx);
    const nn=[];for(let i=0;i<pos.length/3;i++)nn.push(0,1,0);g.setAttribute('normal',new THREE.Float32BufferAttribute(nn,3));
    const m=new THREE.MeshStandardNodeMaterial();this.off=uniform(new THREE.Vector2());
    const W=positionLocal.xz.add(this.off);const far=smoothstep(700,120,positionLocal.xz.length());
    m.positionNode=Fn(()=>{let h=float(0);for(const [dx,dz,L,a] of WAVES){const k=6.2832/L;h=h.add(sin(W.x.mul(dx*k).add(W.y.mul(dz*k)).sub(time.mul(Math.sqrt(9.81*k)))).mul(a))}return vec3(positionLocal.x,h.mul(far),positionLocal.z)})();
    const p=positionWorld.xz,dist=positionWorld.sub(cameraPosition).length();
    const wn=(s,vx,vy)=>texture(TEX.water_n,p.mul(1/s).add(vec2(time.mul(vx/s),time.mul(vy/s))));
    const a=wn(71,2.6,1.2),b=wn(29,-1.4,2.1),c=wn(11.3,1.3,.7),d=wn(4.1,-.6,.9);
    const fall=smoothstep(380,20,dist),fall2=smoothstep(1500,150,dist);
    let gx=float(0),gz=float(0);for(const [dx,dz,L,A] of WAVES){const k=6.2832/L;const co=cos(p.x.mul(dx*k).add(p.y.mul(dz*k)).sub(time.mul(Math.sqrt(9.81*k)))).mul(A*k);gx=gx.add(co.mul(dx));gz=gz.add(co.mul(dz))}
    let sl=a.xy.sub(.5).mul(.50).mul(fall2.mul(.7).add(.3)).add(b.xy.sub(.5).mul(.50).mul(fall2)).add(c.xy.sub(.5).mul(.42).mul(fall)).add(d.xy.sub(.5).mul(.26).mul(fall));
    const n=normalize(vec3(sl.x.sub(gx),1,sl.y.sub(gz)));
    const V=normalize(cameraPosition.sub(positionWorld));
    // shore distance
    const su=p.sub(vec2(BAY.cx-BAY.half,BAY.cz-BAY.half)).div(2*BAY.half);const inB=smoothstep(.5,.47,max(abs(su.x.sub(.5)),abs(su.y.sub(.5))));
    const sd=mix(float(127),texture(shore,su).r.mul(127.5),inB);
    const bank=smoothstep(.42,.75,noise2(p.mul(1/520)).mul(.7).add(noise2(p.mul(1/170)).mul(.3)));
    const shallow=saturate(exp(sd.mul(-1/17)).add(bank.mul(.42)));
    const hgt=a.b.mul(.5).add(b.b.mul(.5)).sub(.5);
    const deep=vec3(.004,.105,.185),mid=vec3(.006,.30,.37),sh=vec3(.09,.66,.60);
    let body=mix(mix(deep,mid,saturate(shallow.mul(2.0).add(.30).add(hgt.mul(.9)))),sh,smoothstep(.36,1.0,shallow.add(hgt.mul(.25))));
    // light through wave crests facing the sun
    const sss=pow(saturate(dot(V.negate(),normalize(sunDir.add(n.mul(.35))))),3).mul(saturate(hgt.mul(2.2).add(.35)));body=body.add(vec3(.03,.42,.36).mul(sss).mul(.55));
    // submerged caustic shimmer
    const ca=texture(TEX.foam,p.mul(1/9).add(sl.mul(.10)).add(vec2(time.mul(.012),0))).r;body=body.add(vec3(.10,.42,.36).mul(ca.pow(2)).mul(shallow.pow(1.5)).mul(.55).mul(fall));
    // foam: lacy surf breathing against rocks, trailing rings, sparse whitecaps
    const f1=texture(TEX.foam,p.mul(1/14).add(sl.mul(.12)).add(vec2(time.mul(.010),time.mul(.006)))),f2=texture(TEX.foam,p.mul(1/5.3).sub(sl.mul(.1)));
    const br=sin(time.mul(.75).add(noise2(p.mul(1/60)).mul(14))).mul(1.4);const surf=smoothstep(4.2,.2,sd.add(br).add(f1.g.sub(.5).mul(5)));
    const ring=smoothstep(.8,.98,sin(sd.mul(.62).add(time.mul(.85)).add(noise2(p.mul(1/33)).mul(7)))).mul(smoothstep(24,5,sd)).mul(.8);
    const lace=saturate(f1.r.mul(.8).add(f2.r.mul(.5)));
    const cap=smoothstep(.73,.84,a.b.mul(.55).add(b.b.mul(.45)).add(f1.g.sub(.5).mul(.10))).mul(lace).mul(.75).mul(fall2);
    let foam=saturate(surf.mul(smoothstep(.28,.75,lace).mul(1.0).add(surf.pow(6).mul(.12))).add(ring.mul(smoothstep(.3,.8,lace))).add(cap));
    this.foam=foam;
    const R0=reflect(V.negate(),normalize(vec3(n.x.mul(.62),n.y,n.z.mul(.62))));const Rr=normalize(vec3(R0.x,abs(R0.y).add(.015),R0.z));
    const fr=float(.02).add(pow(saturate(float(1).sub(dot(n,V))),5).mul(.98)).mul(mix(1,.62,smoothstep(100,1400,dist)));
    const sky=env.sky(Rr);
    // what lies under and behind the surface: refraction, absorption, contact foam, short screen-space reflections
    const depthTex=viewportDepthTexture(),colTex=viewportSharedTexture();const zAt=uv=>perspectiveDepthToViewZ(depthTex.sample(uv).r,cameraNear,cameraFar);
    const nv=cameraViewMatrix.mul(vec4(n,0)).xyz;
    const ruv=screenUV.add(n.xz.mul(vec2(.05,.05)).mul(smoothstep(140,8,dist)));const z0=zAt(ruv),ok=smoothstep(0,.05,positionView.z.sub(z0));const uvR=mix(screenUV,ruv,ok);const thick=positionView.z.sub(zAt(uvR)).max(0);
    const refr=colTex.sample(uvR).rgb,abso=exp(thick.mul(vec3(-.42,-.085,-.075))),clear=exp(thick.mul(-.16)).mul(.85);
    const under=mix(body.mul(.62),refr.mul(abso).mul(vec3(.80,1.0,.98)),clear);
    const touch=smoothstep(1.5,.05,thick.sub(f1.g.mul(1.1))).mul(smoothstep(260,40,dist));foam=saturate(foam.add(touch.mul(lace.mul(.7).add(.35))));
    const ssr=Fn(()=>{const r=normalize(cameraViewMatrix.mul(vec4(Rr,0)).xyz).toVar(),p0=positionView.toVar(),res=vec4(0).toVar();
      const L=float(1.2).toVar(),t=float(0).toVar();t.assign(L.mul(interleavedGradientNoise(screenCoordinate.xy)));
      Loop(15,()=>{const q=p0.add(r.mul(t)).toVar();const c=cameraProjectionMatrix.mul(vec4(q,1)).toVar();const s=c.xy.div(c.w).mul(vec2(.5,-.5)).add(.5).toVar();
        If(s.x.lessThan(0).or(s.x.greaterThan(1)).or(s.y.lessThan(0)).or(s.y.greaterThan(1)).or(q.z.greaterThan(-.3)),()=>{Break()});
        const sz=zAt(s).toVar(),d=sz.sub(q.z).toVar();
        If(d.greaterThan(0).and(d.lessThan(L.mul(1.6).add(2.5))),()=>{const e=smoothstep(0,.08,s.x).mul(smoothstep(1,.92,s.x)).mul(smoothstep(0,.06,s.y));res.assign(vec4(colTex.sample(s).rgb.min(vec3(6)),e));Break()});
        t.addAssign(L);L.mulAssign(1.38)});
      return res})();
    const skyR=mix(sky,ssr.rgb,ssr.a);
    m.transparent=true;m.depthWrite=true;m.colorNode=mix(under.mul(0).add(body.mul(.62)).mul(float(1).sub(clear)),vec3(.80,.93,.95),foam);
    m.emissiveNode=mix(body.mul(.62).mul(float(1).sub(clear)).add(refr.mul(abso).mul(clear)).mul(float(1).sub(fr)).add(skyR.mul(fr)),vec3(.12,.20,.23),foam);
    m.envMapIntensity=0;m.envNode=vec3(0);
    m.roughnessNode=mix(mix(float(.13),float(.27),smoothstep(60,900,dist)),.9,foam);m.metalnessNode=float(0);
    m.normalNode=normalize(cameraViewMatrix.mul(vec4(n,0)).xyz);
    this.mesh=new THREE.Mesh(g,m);this.mesh.frustumCulled=false;this.mesh.receiveShadow=true;this.mesh.renderOrder=5;scene.add(this.mesh);
  }
  update(cam){const s=1.2;const x=Math.round(cam.position.x/s)*s,z=Math.round(cam.position.z/s)*s;this.mesh.position.set(x,0,z);this.off.value.set(x,z)}
}
