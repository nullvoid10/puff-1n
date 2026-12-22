// Three-level cached sun shadow: hero (every frame), mid (every 4th frame, snapped), world (rendered once = baked).
import * as THREE from 'three/webgpu';
import {ShadowBaseNode} from 'three/webgpu';
import {Fn,If,shadow,uniform,positionWorld,vec3,float,smoothstep,interleavedGradientNoise,screenCoordinate,renderGroup,fract} from 'three/tsl';
import {SUN_DIR,time} from './env.js';
class Lw extends THREE.Object3D{constructor(){super();this.target=new THREE.Object3D();this.castShadow=true}}
export const LAYER={NEARCAST:1,STATIC:2,NOSTATIC:3};
export class HybridShadowNode extends ShadowBaseNode{
  constructor(light,{near=[34,2048],mid=[170,2048],world=[1180,4096],worldCenter=new THREE.Vector3(0,20,480)}={}){
    super(light);this.levels=[near,mid,world];this.nodes=[];this.lw=[];this.c0=uniform(new THREE.Vector3());this.c1=uniform(new THREE.Vector3());this.jit=uniform(0);this.worldCenter=worldCenter;this.frame=0;this.focus=new THREE.Vector3();this.ready=false;
    for(let i=0;i<3;i++){const [e,size]=this.levels[i];const l=new Lw();const s=light.shadow.clone();s.mapSize.set(size,size);const c=s.camera;c.left=-e;c.right=e;c.top=e;c.bottom=-e;c.near=1;c.far=i===2?2600:i===1?900:420;c.updateProjectionMatrix();
      s.bias=[-0.0006,-0.0009,-0.0012][i];s.normalBias=[0.03,0.14,0.7][i];s.radius=[1.6,1.4,1.2][i];s.autoUpdate=false;s.needsUpdate=true;
      c.layers.set(0); if(i<2)c.layers.enable(LAYER.NEARCAST); if(i===2)c.layers.enable(LAYER.STATIC); 
      l.shadow=s;this.lw.push(l);this.nodes.push(shadow(l,s));this._place(i,i===2?worldCenter:this.focus);}
  }
  _place(i,p){const [e,size]=this.levels[i],l=this.lw[i];const texel=2*e/size;
    // snap in light space to stop shimmering
    const z=SUN_DIR,x=new THREE.Vector3(0,1,0).cross(z).normalize(),y=z.clone().cross(x);const a=Math.round(p.dot(x)/texel)*texel,b=Math.round(p.dot(y)/texel)*texel,c=p.dot(z);
    const q=new THREE.Vector3().addScaledVector(x,a).addScaledVector(y,b).addScaledVector(z,c);l.target.position.copy(q);l.position.copy(q).addScaledVector(z,i===2?1300:i===1?500:220);l.target.updateMatrixWorld(true);l.updateMatrixWorld(true);
    if(i===0)this.c0.value.copy(p);if(i===1)this.c1.value.copy(p);}
  refreshWorld(){this.lw[2].shadow.needsUpdate=true}
  tick(focus,fwd){this.frame++;this.jit.value=(this.frame*0.61803)%1;const f=focus.clone();
    this._place(0,f.clone().addScaledVector(fwd,13));this.lw[0].shadow.needsUpdate=true;
    if(this.frame%4===1){this._place(1,f.clone().addScaledVector(fwd,95));this.lw[1].shadow.needsUpdate=true;}}
  setup(builder){
    if(!this._added){this._added=true;const parent=this.light.parent;for(const l of this.lw){parent.add(l);parent.add(l.target)}}
    return Fn(b=>{
      this.setupShadowPosition(b);
      const r=float(1).toVar(); const n=interleavedGradientNoise(screenCoordinate.xy.add(this.jit.mul(37))).mul(0.14);
      const d0=positionWorld.sub(this.c0).length().div(this.levels[0][0]).add(n), d1=positionWorld.sub(this.c1).length().div(this.levels[1][0]).add(n);
      If(d0.lessThan(0.98),()=>{r.assign(this.nodes[0])}).ElseIf(d1.lessThan(0.98),()=>{r.assign(this.nodes[1])}).Else(()=>{r.assign(this.nodes[2])});
      return r;
    })();
  }
}
