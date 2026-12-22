// Sky, volumetric clouds (ray-marched tile by tile into a hemispheric map), sun, aerial perspective and image based light.
import * as THREE from 'three/webgpu';
import {Fn,Loop,If,Break,vec2,vec3,vec4,float,int,uniform,texture,texture3D,uv,positionWorld,cameraPosition,normalize,dot,mix,smoothstep,max,min,exp,pow,sqrt,abs,saturate,positionLocal,fog,output,screenCoordinate,interleavedGradientNoise,screenUV,normalWorld} from 'three/tsl';

export const SUN_DIR=new THREE.Vector3(-0.44,0.53,0.73).normalize();
export const SUN_COLOR=new THREE.Color(1.0,0.86,0.66);
export const sunDir=uniform(SUN_DIR), time=uniform(0);
const sunCol=vec3(1.0,0.86,0.66);

// ---- analytic clear sky radiance (scene-linear)
export const clearSky=Fn(([dir])=>{
  const y=dir.y.max(0), mu=dot(dir,sunDir);
  const zen=vec3(0.035,0.17,0.62), mid=vec3(0.10,0.40,0.98), hor=vec3(0.50,0.80,1.02);
  const c=mix(hor,mid,smoothstep(0,0.26,y.pow(0.8))).toVar();
  c.assign(mix(c,zen,smoothstep(0.18,0.95,y)));
  const g=mu.max(0);
  const low=y.oneMinus().pow(6);
  c.addAssign(vec3(1.0,0.72,0.42).mul(g.pow(5).mul(0.22).mul(low.mul(.8).add(.25))));
  c.addAssign(vec3(1.0,0.84,0.62).mul(g.pow(40).mul(0.45).add(g.pow(400).mul(1.6))));
  return c;
});
export const hazeColor=Fn(([dir])=>{ // colour of distant air in a view direction
  const d=normalize(vec3(dir.x,dir.y.max(0.02),dir.z)); const mu=dot(d,sunDir).max(0);
  return mix(vec3(0.42,0.70,0.95),vec3(0.62,0.83,1.0),0.35).add(vec3(1.0,0.74,0.45).mul(mu.pow(6).mul(0.45)));
});

const dirToMap=dir=>{const y=dir.y.max(0.0);const k=float(1).div(dir.xz.length().max(1e-4)).mul(sqrt(y.mul(y).oneMinus().max(0)));return dir.xz.mul(k).div(y.add(1)).mul(0.96).mul(0.5).add(0.5)};

export class Environment{
  constructor(renderer,{mapSize=2560,tiles=8}={}){
    this.r=renderer;this.size=mapSize;this.tiles=tiles;this.k=0;this.cycle=0;
    const mk=()=>{const t=new THREE.RenderTarget(mapSize,mapSize,{depthBuffer:false,type:THREE.UnsignedByteType,colorSpace:THREE.NoColorSpace});t.texture.minFilter=t.texture.magFilter=THREE.LinearFilter;t.texture.generateMipmaps=false;return t};
    this.rt=[mk(),mk(),mk()];
    this.nodeA=texture(this.rt[0].texture);this.nodeB=texture(this.rt[1].texture);this.blend=uniform(0);
    this.cloudT=uniform(0);this.jit=uniform(0);
  }
  async init(noiseURL){
    const buf=new Uint8Array(await(await fetch(noiseURL)).arrayBuffer());
    const t=new THREE.Data3DTexture(buf,128,128,128);t.format=THREE.RGFormat;t.type=THREE.UnsignedByteType;t.minFilter=t.magFilter=THREE.LinearFilter;t.wrapS=t.wrapT=t.wrapR=THREE.RepeatWrapping;t.unpackAlignment=1;t.needsUpdate=true;this.noise=t;
    this.quad=new THREE.QuadMesh(this._cloudMaterial());
  }
  _cloudMaterial(){
    const m=new THREE.NodeMaterial();m.depthTest=false;m.depthWrite=false;m.blending=THREE.NoBlending;
    const noise=this.noise, T=this.cloudT; const R=float(420),BASE=float(0.95),TOP=float(4.3);
    const n3=(p,l=0)=>texture3D(noise,p,int(l));
    const dens=Fn(([p,alt,cheap])=>{
      const h=alt.sub(BASE).div(TOP.sub(BASE)).toVar();
      const q=p.add(vec3(T.mul(0.012),0,T.mul(0.006)));
      const w1=n3(vec3(q.x.mul(0.031),0.37,q.z.mul(0.031))).r, w2=n3(vec3(q.x.mul(0.083).add(.3),0.71,q.z.mul(0.083))).r;
      const far=p.xz.length();
      // big masses, clear above the player, denser towards the horizon
      const cov=smoothstep(0.475,0.72,w1.mul(0.72).add(w2.mul(0.34))).mul(smoothstep(4.5,10.5,far)).toVar();
      const topH=mix(0.16,1.0,cov.pow(0.75));
      const prof=smoothstep(0.0,0.05,h).mul(smoothstep(topH,topH.mul(0.35),h));
      const b=n3(q.mul(0.21).add(vec3(0,T.mul(-0.004),0))).r;
      const d=b.sub(float(1).sub(cov.mul(prof).mul(0.98))).toVar();
      If(d.greaterThan(0).and(cheap.lessThan(0.5)),()=>{
        const e=n3(q.mul(0.93)).g.mul(0.62).add(n3(q.mul(2.7)).g.mul(0.38));
        d.subAssign(float(1).sub(e).mul(0.46).mul(float(1).sub(saturate(d.mul(1.25)))));
      });
      return saturate(d.mul(5.0)).mul(mix(0.75,1.25,h));
    });
    m.fragmentNode=Fn(()=>{
      const p=uv().sub(0.5).mul(2/0.96), r2=dot(p,p);
      const dir=normalize(vec3(p.x.mul(2),float(1).sub(r2).max(0.0),p.y.mul(2)));
      const col=vec4(0,0,1,0).toVar();
      If(r2.lessThan(1.06),()=>{
        const b=R.mul(dir.y), hit=h=>b.negate().add(sqrt(b.mul(b).add(R.mul(2).mul(h)).add(h.mul(h))));
        const t0=hit(BASE).toVar(), t1=min(hit(TOP),t0.add(17)).toVar();
        const N=128, dt=t1.sub(t0).div(N).toVar();
        const t=t0.add(dt.mul(interleavedGradientNoise(screenCoordinate.xy.add(this.jit.mul(47))))).toVar();
        const tr=float(1).toVar(), sunL=float(0).toVar(), amb=float(0).toVar(), dep=float(0).toVar(), wsum=float(0).toVar();
        const mu=dot(dir,sunDir);
        const hg=g=>float((1-g*g)*0.5).div(pow(float(1+g*g).sub(mu.mul(2*g)),1.5));
        const phase=hg(0.72).mul(0.32).add(hg(-0.15).mul(0.75)).add(0.30);
        Loop(N,()=>{
          const pos=dir.mul(t).toVar(); const alt=pos.y.add(dot(pos.xz,pos.xz).div(R.mul(2))).toVar();
          const d=dens(pos,alt,float(0)).toVar();
          If(d.greaterThan(0.004),()=>{
            const od=float(0).toVar(), l=float(0.05).toVar(), lp=pos.toVar();
            Loop(5,()=>{ lp.addAssign(sunDir.mul(l)); const la=lp.y.add(dot(lp.xz,lp.xz).div(R.mul(2))); od.addAssign(dens(lp,la,float(1)).mul(l)); l.mulAssign(1.75); });
            const ex=od.mul(6.5);
            const light=exp(ex.negate()).mul(0.72).add(exp(ex.mul(-0.22)).mul(0.30)).mul(float(1).sub(exp(d.mul(-5.5)).mul(0.45)));
            const h=saturate(alt.sub(BASE).div(TOP.sub(BASE)));
            const a=float(1).sub(exp(d.mul(dt).mul(-13))); const w=tr.mul(a);
            sunL.addAssign(light.mul(phase).mul(w)); amb.addAssign(mix(0.50,1.0,h.pow(.6)).mul(w)); dep.addAssign(t.mul(w)); wsum.addAssign(w);
            tr.mulAssign(float(1).sub(a));
            If(tr.lessThan(0.01),()=>{Break()});
          });
          t.addAssign(dt);
        });
        const haze=exp(dep.div(wsum.max(1e-3)).mul(-0.030));
        col.assign(vec4(sqrt(saturate(sunL.mul(0.62))),saturate(amb),haze,wsum));
      });
      return col;
    })();
    return m;
  }
  _tile(target,i){
    const n=this.tiles,s=this.size/n,x=(i%n)*s,y=((i/n)|0)*s,r=this.r;
    const ac=r.autoClear;r.autoClear=false;target.viewport.set(x,y,s,s);target.scissor.set(x,y,s,s);target.scissorTest=true;
    const prev=r.getRenderTarget();r.setRenderTarget(target);
    // viewport tile: shift uv through a full-size viewport and scissor
    target.viewport.set(0,0,this.size,this.size);
    this.quad.render(r);r.setRenderTarget(prev);r.autoClear=ac;
  }
  async prewarm(onP){ const n=this.tiles*this.tiles; for(let m=0;m<2;m++){this.jit.value=m*.37;this.cloudT.value=m*14;for(let i=0;i<n;i++){this._tile(this.rt[m],i);if(i%8===7){onP?.((m*n+i)/(2*n));await new Promise(r=>setTimeout(r,0))}}} this.cloudT.value=28;}
  update(dt){ // one tile per frame; A->B cross-fade spans one refresh cycle
    time.value+=dt; const n=this.tiles*this.tiles;
    this._tile(this.rt[2],this.k);this.k++;this.blend.value=this.k/n;
    if(this.k>=n){this.k=0;this.rt.push(this.rt.shift());this.nodeA.value=this.rt[0].texture;this.nodeB.value=this.rt[1].texture;this.blend.value=0;this.jit.value=(this.jit.value+.618)%1;this.cloudT.value+=14*0.35;}
  }
  sky=Fn(([dir])=>{
    const c=clearSky(dir).toVar(); const u=dirToMap(dir).toVar();
    // thin cirrus
    const cu=dir.xz.div(dir.y.add(0.16)).toVar(); 
    const m=mix(this.nodeA.sample(u).level(0),this.nodeB.sample(u).level(0),this.blend);
    const mu=dot(dir,sunDir).max(0);
    const s=m.r.mul(m.r).div(0.62);
    const lit=vec3(1.0,0.90,0.76).mul(s.mul(2.55)).add(vec3(0.46,0.66,0.98).mul(m.g).mul(0.74)).add(vec3(1.0,.8,.55).mul(mu.pow(10)).mul(0.30));
    const cl=mix(hazeColor(dir),lit,m.b.mul(0.9).add(0.1));
    c.assign(mix(c,cl,m.a.mul(smoothstep(-0.02,0.03,dir.y))));
    return c;
  });
  sunDisk=Fn(([dir])=>{const mu=dot(dir,sunDir);return vec3(1.0,0.86,0.62).mul(smoothstep(0.99985,0.99995,mu).mul(60).add(mu.max(0).pow(3500).mul(5)));});
  buildDome(scene){
    const g=new THREE.SphereGeometry(1,64,32),m=new THREE.MeshBasicNodeMaterial({side:THREE.BackSide,depthWrite:false,fog:false});
    const d=normalize(positionLocal);
    m.colorNode=mix(this.sky(d),hazeColor(d),smoothstep(0.02,-0.04,d.y)).add(this.sunDisk(d));
    const mesh=new THREE.Mesh(g,m);mesh.scale.setScalar(7000);mesh.frustumCulled=false;mesh.renderOrder=-10;mesh.layers.set(0);scene.add(mesh);this.dome=mesh;
    // aerial perspective
    const V=positionWorld.sub(cameraPosition),dist=V.length(),vd=V.div(dist);
    const hAvg=positionWorld.y.add(cameraPosition.y).mul(0.5).max(0);
    const f=float(1).sub(exp(dist.sub(60).max(0).mul(-0.00042).mul(exp(hAvg.mul(-0.006)).mul(.8).add(.2))));
    scene.fogNode=fog(hazeColor(vd),f.mul(0.93));
    return mesh;
  }
  buildIBL(scene){
    const s=new THREE.Scene(),m=new THREE.MeshBasicNodeMaterial({side:THREE.BackSide,depthWrite:false,fog:false}),d=normalize(positionLocal);
    const sea=mix(vec3(0.22,0.33,0.33),vec3(0.30,0.46,0.48),saturate(d.y.add(1))); 
    const sk=this.sky(d).min(vec3(4)),lm=sk.dot(vec3(.3,.55,.15));m.colorNode=mix(sea,mix(vec3(lm).mul(vec3(1.06,1.0,.92)),sk,.52),smoothstep(-0.03,0.03,d.y));
    s.add(new THREE.Mesh(new THREE.SphereGeometry(10,64,32),m));
    const p=new THREE.PMREMGenerator(this.r);const rt=p.fromScene(s,0,.1,100);scene.environment=rt.texture;scene.environmentIntensity=1.25;return rt;
  }
}
