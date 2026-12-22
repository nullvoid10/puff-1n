// HDR pipeline: scene (colour + velocity) -> GTAO -> TRAA -> motion blur -> bloom + sun shafts -> tone map and grade.
import * as THREE from 'three/webgpu';
import {pass,mrt,output,velocity,uniform,vec2,vec3,vec4,float,int,uv,Fn,Loop,mix,smoothstep,saturate,dot,max,texture,renderOutput,screenUV,acesFilmicToneMapping,interleavedGradientNoise,screenCoordinate,length,rtt,convertToTexture,luminance,agxToneMapping} from 'three/tsl';
import {traa} from 'three/addons/tsl/display/TRAANode.js';
import {ao} from 'three/addons/tsl/display/GTAONode.js';
import {bloom} from 'three/addons/tsl/display/BloomNode.js';
import {SUN_DIR} from './env.js';
export class Post{
  constructor(renderer,scene,camera,fxScene,sceneDepth){
    this.camera=camera;this.sunUV=uniform(new THREE.Vector2(.5,.5));this.sunVis=uniform(0);this.blur=uniform(0.55);this.boost=uniform(0);this.exposure=uniform(0.88);this.flash=uniform(0);this.jitter=uniform(0);
    const p=new THREE.RenderPipeline(renderer);this.p=p;p.outputColorTransform=false;
    const sp=pass(scene,camera,{samples:0});this.scenePass=sp;const M=mrt({output,velocity:vec4(velocity,0,1)});const bm=new THREE.BlendMode(THREE.CustomBlending);bm.blendSrc=THREE.OneFactor;bm.blendDst=THREE.OneMinusSrcAlphaFactor;bm.blendSrcAlpha=THREE.OneFactor;bm.blendDstAlpha=THREE.OneMinusSrcAlphaFactor;M.setBlendMode('velocity',bm);sp.setMRT(M);
    const col=sp.getTextureNode('output'),depth=sp.getTextureNode('depth'),vel=sp.getTextureNode('velocity');
    const gt=ao(depth,null,camera);gt.resolutionScale=0.5;gt.radius.value=1.6;gt.thickness.value=1.2;gt.samples.value=10;gt.scale.value=1.15;gt.distanceExponent.value=1.4;gt.useTemporalFiltering=true;this.gtao=gt;
    const aoT=gt.getTextureNode();
    const fade=smoothstep(260,60,sp.getViewZNode().negate());
    const lit=Fn(()=>{const c=col.toVar();const a=mix(1,aoT.sample(uv()).r,fade);const l=luminance(c.rgb);
      // keep strongly lit pixels bright, tint occlusion slightly warm
      const k=mix(a,1,smoothstep(.9,2.2,l));return vec4(c.rgb.mul(mix(vec3(k).pow(vec3(.85,1,1.08)),vec3(1),0)),1)})();
    const aa=traa(lit,depth,vel,camera);this.traa=aa;aa.useSubpixelCorrection=false;
    const aaT=aa.getTextureNode?aa.getTextureNode():aa;
    const mb=Fn(()=>{const u=uv(),v=vel.sample(u).xy.mul(vec2(-0.5,0.5)).mul(this.blur).toVar();const L=length(v);v.assign(v.mul(float(0.021).div(max(L,0.021))));const len=length(v).toVar();
      const n=interleavedGradientNoise(screenCoordinate.xy.add(this.jitter)).sub(.5);const c0=aa.sample(u).rgb;const s=c0.mul(.6).toVar(),w=float(.6).toVar();
      // slow samples (the hero, the sky line) must not smear into fast surroundings
      Loop({start:int(0),end:int(12),type:'int',condition:'<'},({i})=>{const q=u.add(v.mul(float(i).add(n).div(12).sub(0.46)));const lv=length(vel.sample(q).xy.mul(.5).mul(this.blur));const k=smoothstep(.15,.75,lv.div(max(len,1e-5)));s.addAssign(aa.sample(q).rgb.mul(k));w.addAssign(k)});return vec4(s.div(w),1)})();
    sceneDepth.value=depth.value;const fxp=pass(fxScene,camera,{samples:0,depthBuffer:false});this.fxPass=fxp;const fxT=fxp.getTextureNode('output');
    const comp=Fn(()=>{const f=fxT.sample(uv()),c=mb;return vec4(c.rgb.mul(float(1).sub(f.a.saturate())).add(f.rgb),1)})();const mbT=convertToTexture(comp);
    const bl=bloom(mbT,0.34,0.62,1.05);this.bloom=bl;
    // screen-space sun shafts at quarter res
    const shafts=Fn(()=>{const u=uv(),d=this.sunUV.sub(u).mul(0.055),q=u.toVar(),a=float(0).toVar(),w=float(1).toVar();q.addAssign(d.mul(interleavedGradientNoise(screenCoordinate.xy.add(this.jitter))));
      Loop(14,()=>{const z=sp.getLinearDepthNode? depth.sample(q).r:0;const c=mbT.sample(q).rgb;const open=smoothstep(.75,2.6,luminance(c));a.addAssign(open.mul(w));w.mulAssign(.93);q.addAssign(d)});
      return vec4(vec3(1.0,.80,.52).mul(a.div(9).mul(this.sunVis)),1)})();
    const sh=rtt(shafts);sh.setResolutionScale?.(.35);
    const vig=Fn(()=>{const u=uv(),c=u.sub(.5);const r=dot(c,c);
      const ca=this.boost.mul(0.010).mul(r);const cR=mbT.sample(u.add(c.mul(ca))).r,cG=mbT.sample(u).g,cB=mbT.sample(u.sub(c.mul(ca))).b;
      const h=vec3(cR,cG,cB).add(bl.rgb).add(sh.sample(u).rgb.mul(.30)).toVar();
      h.mulAssign(this.exposure);
      h.mulAssign(float(1).sub(r.mul(.42)));
      // filmic curve keeping saturation: ACES mixed with a per-channel soft shoulder
      const x=h.max(0);const a=acesFilmicToneMapping(x,float(1.0));const b=x.mul(x.mul(0.22).add(1)).div(x.add(1.0).mul(1.0)).mul(1.18);
      const t=mix(a,saturate(b.pow(vec3(1.12))),0.42).toVar();
      const l=luminance(t);t.assign(mix(vec3(l),t,1.16));
      t.assign(mix(t,smoothstep(0,1,t),0.22));
      t.addAssign(vec3(0.0,0.006,0.016).mul(float(1).sub(l)));
      t.assign(mix(t,vec3(1),this.flash));
      return vec4(saturate(t),1)})();
    const srgb=Fn(()=>{const c=vig.rgb;const lo=c.mul(12.92),hi=c.max(1e-5).pow(vec3(1/2.4)).mul(1.055).sub(.055);const o=c.lessThan(0.0031308).select(lo,hi);const n=interleavedGradientNoise(screenCoordinate.xy.add(this.jitter)).sub(.5).div(255);return vec4(o.add(n),1)})();
    p.outputNode=srgb;
  }
  update(){const v=SUN_DIR.clone().multiplyScalar(1000).add(this.camera.position).project(this.camera);const f=new THREE.Vector3();this.camera.getWorldDirection(f);const d=f.dot(SUN_DIR);
    this.sunUV.value.set(v.x*.5+.5,.5-v.y*.5);const off=Math.max(Math.abs(v.x),Math.abs(v.y));this.sunVis.value=d>0?Math.max(0,1-Math.max(0,off-.9)/1.1)*THREE.MathUtils.smoothstep(d,0,.5):0;this.jitter.value=(this.jitter.value+5.588238)%64;}
  render(){this.p.render()}
}
