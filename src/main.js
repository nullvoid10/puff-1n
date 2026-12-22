import * as THREE from 'three/webgpu';
import {buildTrack} from './track.js';
import {Environment,SUN_DIR,SUN_COLOR,time} from './env.js';
import {HybridShadowNode} from './shadows.js';
import {Post} from './post.js';
import {loadTextures} from './materials.js';
import {buildTrackMesh} from './trackmesh.js';
import {TrackIndex,buildTerrain} from './terrain.js';
import {loadKit,buildWorld} from './world.js';
import {Water,shoreField} from './water.js';
import {loadFoliage,plantWorld} from './plants.js';
import {buildLayout} from './layout.js';
import {Player} from './player.js';
import {Hero} from './hero.js';
import {ChaseCam} from './camera.js';
import {Entities} from './entities.js';
import {Particles,Trail,Rings,ambientPetals,fxScene,sceneDepth} from './fx.js';
import {Input} from './input.js';
import {Hud} from './hud.js';
import {Audio} from './audio.js';
import {makeBot} from './bot.js';
import {Extras} from './extras.js';
import {Ghost} from './ghost.js';
const q=new URLSearchParams(location.search),V=THREE.Vector3,canvas=document.getElementById('c');
const hud=new Hud(document.getElementById('ui')),input=new Input(),audio=new Audio();
const renderer=new THREE.WebGPURenderer({canvas,antialias:false,powerPreference:'high-performance',forceWebGL:q.has('webgl')});
const scene=new THREE.Scene(),camera=new THREE.PerspectiveCamera(66,innerWidth/innerHeight,.25,8000);camera.layers.enable(1);camera.layers.enable(2);camera.layers.enable(3);
const G=window.__g={renderer,scene,camera,THREE,ready:false,log:[],V};const t0=performance.now(),mark=n=>G.log.push([n,Math.round(performance.now()-t0)]);
const tick=()=>new Promise(r=>setTimeout(r,0));
await renderer.init();renderer.shadowMap.enabled=true;renderer.shadowMap.type=THREE.PCFShadowMap;renderer.toneMapping=THREE.NoToneMapping;
const env=new Environment(renderer),T=buildTrack(),ix=new TrackIndex(T),L=buildLayout(T);
let lp=0;const prog=(v,t)=>{lp=Math.max(lp,v);hud.load(lp,t)};
const hero=new Hero();
const [kit,,,fol]=await Promise.all([loadKit(),loadTextures(renderer,p=>prog(p*.35)),env.init('./textures/noise3d.bin'),loadFoliage(),hero.load().catch(e=>{console.warn('hero',e.message);hero.missing=true}),audio.load()]);mark('load');
prog(.4,'Brewing clouds');await tick();await env.prewarm(p=>prog(.4+p*.2));mark('clouds');
env.buildDome(scene);env.buildIBL(scene);
const sun=new THREE.DirectionalLight(SUN_COLOR,5.6);sun.position.copy(SUN_DIR).multiplyScalar(500);sun.castShadow=true;const hs=new HybridShadowNode(sun);sun.shadow.shadowNode=hs;scene.add(sun,sun.target);
prog(.64,'Pouring track');await tick();
const track=buildTrackMesh(T,scene),terr=buildTerrain(T,ix,scene);prog(.70,'Raising cliffs');await tick();
const world=buildWorld(T,ix,kit,scene);world.kit=kit;mark('world');
prog(.76,'Growing ivy');await tick();
const plants=plantWorld(T,ix,world,terr,fol,scene);mark('plants');
prog(.82,'Filling the bay');await tick();
const water=new Water(scene,env,shoreField(g=>world.drawFoot(g,terr)));mark('water');
const ent=new Entities(T,L,scene,world,kit),parts=new Particles(scene),rings=new Rings(scene),petals=ambientPetals(scene),extras=new Extras(scene,world,T,ix,parts);
const trails=[new Trail(scene,{width:.36,n:26,gain:1.05}),new Trail(scene,{width:.36,n:26,gain:1.05}),new Trail(scene,{width:.16,n:15,gain:1.0}),new Trail(scene,{width:.16,n:15,gain:1.0})];
if(!hero.missing)scene.add(hero.root);
const post=new Post(renderer,scene,camera,fxScene,sceneDepth),P=new Player(T,L),cam=new ChaseCam(camera,T);
// ---- render size: dynamic resolution keeps the frame time under control
const dyn={s:1,a:[],cool:0,wait:4,good:0};const maxPix=+(q.get('mp')||2.6)*1e6;
function size(){const w=innerWidth,h=innerHeight;let pr=Math.min(devicePixelRatio,2);pr=Math.min(pr,Math.sqrt(maxPix/(w*h)));if(q.get('pr'))pr=+q.get('pr');renderer.setPixelRatio(pr*dyn.s);renderer.setSize(w,h,false);camera.aspect=w/h;camera.updateProjectionMatrix()}addEventListener('resize',size);size();
function dynamic(ms){if(q.has('nodyn')||ms>100)return;dyn.a.push(ms);dyn.cool--;if(dyn.a.length<45)return;const m=dyn.a.sort((x,y)=>x-y)[22];dyn.a=[];if(dyn.cool>0)return;
  if(m>23&&dyn.s>.62){if(dyn.probe){dyn.wait=Math.min(40,dyn.wait*2);dyn.probe=false}dyn.s=Math.max(.62,dyn.s*.88);dyn.cool=60;dyn.good=0;size()}
  else if(m<17.6&&dyn.s<1){if(++dyn.good>=dyn.wait){dyn.good=0;dyn.probe=true;dyn.s=Math.min(1,dyn.s*1.1);dyn.cool=45;size()}}else dyn.good=0}
// ---- game state
let state='title',clock=0,runT=0,cp=20,flash=0,hit=0,resT=0,countN=0,acc=0,slow=1,best=+(localStorage.getItem('puff1n.best')||0),bot=null,ghostY=0;
const ghost=new Ghost(hero,T),pend={jumpP:0,boostP:0,downP:0,left:0,right:0},PULSE=Object.keys(pend);let preBoost=9,railDeaths=0,beepAt=-1;
const nv=new V(),tv=new V(),NONE={x:0,y:0};const segTips={start:'<kbd>Shift</kbd> burns the cyan bar for boost',descent:'<kbd>Space</kbd> to jump. In the air, <kbd>Space</kbd> again dashes into locked targets',bankL:'Hold <kbd>S</kbd> while steering to drift. Let go for a burst',gap1:'Chain the drones with <kbd>Space</kbd>',rails:'<kbd>A</kbd><kbd>D</kbd> hop between rails',ramp2:'Spare jump in the air = trick = energy'};
function burst(p,n,o){for(let i=0;i<n;i++){const a=Math.random()*6.28,u=Math.random()*2-1,s=(o.sp||10)*(.3+Math.random()),r=Math.sqrt(1-u*u);parts.spawn({x:p.x,y:p.y,z:p.z,vx:Math.cos(a)*r*s+(o.vx||0),vy:u*s+(o.up||0)+(o.vy||0),vz:Math.sin(a)*r*s+(o.vz||0),rx:o.vx||0,ry:o.vy||0,rz:o.vz||0,...o.p,size:(o.p.size||.1)*(.6+Math.random()*.8),life:(o.p.life||.5)*(.6+Math.random()*.8)})}}
const vel=()=>nv.copy(P.o.f).multiplyScalar(P.v);const GOLD={r:4,gc:2.0,b:.35},CYAN={r:.3,gc:3.2,b:2.9},FIRE={r:5,gc:1.7,b:.25};
let nutC=0,nutT=0;
const cb={
  near(side){P.gain(.04);P.score+=80;audio.play('homing_dash',{gain:.5,rate:1.5,pan:side*.6});hud.combo(1,'Close call');if(Math.random()<.5)audio.voice('chirp_wow')},
  nut(n,p){P.nuts++;P.score+=10;P.gain(.013);nutC=clock-nutT<.7?Math.min(4,nutC+1):0;nutT=clock;audio.play('nut_0'+(nutC+1),{gain:.8,rate:1+Math.random()*.015,pan:n.x*.05});const v=vel();for(let i=0;i<2;i++)parts.spawn({x:p.x+(Math.random()-.5),y:p.y+(Math.random()-.5)*.8,z:p.z+(Math.random()-.5),vx:v.x*.92,vy:v.y*.92+1.5,vz:v.z*.92,size:.75+Math.random()*.5,life:.28,kind:2,r:3,gc:1.7,b:.4});if(P.nuts%50===0){hero.react('happy',1.1);audio.voice('chirp_happy')}},
  pad(p){P.v=Math.max(P.v,82);P.padT=.95;P.gain(.05);audio.play('boost_pad');cam.hit(.32);input.rumble(.5,160);hero.sp.squash.v-=3;rings.fire(P.pos.clone().addScaledVector(P.o.u,1.1),P.o.f,{s:5.5,d:.4,follow:P})},
  touch(d){if(P.boosting||P.stomp){smash(d,150)}else if(P.inv<=0){P.hurt()}},
  crate(c){if(P.boosting||P.padT>0||P.stomp||P.v>70){c.dead=true;const p=ent.at(c.s,c.x,.9).clone(),v=vel();audio.play('crate_break');cam.hit(.22);P.score+=50;P.nuts+=3;ent.scatterNuts(p,v,4);burst(p,16,{sp:9,up:4,vx:v.x*.7,vy:v.y*.7,vz:v.z*.7,p:{r:1.2,gc:.55,b:.2,size:.16,life:.8,g:22,st:.01}});burst(p,5,{sp:3,vx:v.x*.4,vz:v.z*.4,p:{kind:1,r:.7,gc:.62,b:.5,a:.35,size:1.2,grow:3,life:.6,drag:2}})}else if(P.mode==='run'&&P.inv<=0){c.dead=true;audio.play('crate_break');P.hurt()}},
  gate(g){if(g.goal)return finish();cp=g.s;audio.play('checkpoint');P.gain(.2);const df=state==='run'?ghost.split(L.gates.indexOf(g),runT):null;hud.msg(df===null?'Checkpoint':(df<=0?'−':'+')+Math.abs(df).toFixed(2),df===null?'':df<=0?'fast':'slow');rings.fire(P.pos.clone().addScaledVector(P.o.u,3),P.o.f,{s:9,d:.6,color:[1,.7,.15],follow:P})}
};
function smash(d,pts){if(d.dead)return;d.dead=true;const p=ent.at(d.s,d.x,d.h).clone(),v=vel();P.addCombo(pts);P.gain(.10);audio.play('hit_enemy',{rate:1+P.combo*.05});cam.hit(.5);input.rumble(.8,140);rings.fire(p,camera.position.clone().sub(p).normalize(),{s:5.5,d:.4,color:[1,.75,.3]});burst(p,26,{sp:19,vx:v.x*.55,vy:v.y*.55,vz:v.z*.55,p:{...FIRE,size:.10,life:.5,st:.035,g:16}});burst(p,6,{sp:5,vx:v.x*.5,vz:v.z*.5,p:{kind:1,r:.16,gc:.15,b:.16,a:.55,size:1.3,grow:4,life:.7,drag:2}});ent.scatterNuts(p,v,3);P.nuts+=3;hud.combo(P.combo,['Nice','Sharp','Wild','Unreal','Airborne'][Math.min(4,P.combo-1)]);slow=.35;if(P.combo>=3){hero.react('happy',.9);audio.voice('chirp_wow')}}
const EV={
  jump(){audio.play('jump');if(Math.random()<.25)audio.voice('chirp_go');hero.sp.squash.v+=3.2},boost(){audio.play('boost_start');cam.hit(.42);input.rumble(.7,220);rings.fire(P.pos.clone().addScaledVector(P.o.u,1.1),P.o.f,{s:6.5,d:.42,follow:P});flash=.10;hero.sp.squash.v-=2.5;if(Math.random()<.5)audio.voice('chirp_go')},
  noboost(){audio.play('boost_empty');hud.en.classList.remove('no');void hud.en.offsetWidth;hud.en.classList.add('no')},ramp(){audio.play('boost_pad',{rate:.8});hero.react('wow',1.2);audio.voice('chirp_wow')},
  lock(){audio.play('homing_lock')},homing(){audio.play('homing_dash');hero.react('determined',.5)},homehit(t){if(t.type==='drone')smash(t,200);audio.play('spring',{gain:.45,rate:1.1})},driftready(){audio.play('ui_move');hero.react('happy',.5)},fumble(){hud.combo(1,'Sloppy landing');hero.react('hurt',.5);cam.hit(.3)},
  trick(k){audio.play('trick_0'+(k%3+1));hud.combo(P.combo,['Barrel roll','Pirouette','Backflip'][k%3]);hero.react('happy',.8);burst(P.pos.clone().addScaledVector(P.o.u,1.1),12,{sp:7,...(v=>({vx:v.x*.95,vy:v.y,vz:v.z*.95}))(vel()),p:{...CYAN,kind:2,size:.55,life:.45,drag:1}})},
  land(d){audio.play(d.hard?'land_hard':'land_soft');hero.sp.squash.v-=d.hard?6:3;if(d.hard)cam.hit(.5);const v=vel();if(d.stomp){rings.fire(P.pos.clone().addScaledVector(P.o.u,.15),P.o.u,{s:9,d:.5});P.gain(.05);input.rumble(1,200)}for(let i=0;i<(d.hard?16:8);i++){const a=Math.random()*6.28,s=5+Math.random()*6;const x=tv.copy(P.o.r).multiplyScalar(Math.cos(a)*s).addScaledVector(P.o.f,Math.sin(a)*s*.5).addScaledVector(P.o.u,1.5);parts.spawn({x:P.pos.x,y:P.pos.y,z:P.pos.z,vx:x.x+v.x*.6,vy:x.y+v.y*.6,vz:x.z+v.z*.6,kind:1,r:.75,gc:.68,b:.58,a:.30,size:.7,grow:4,life:.5,drag:2})}},
  railon(){audio.play('rail_on');cam.hit(.12)},railhop(){audio.play('rail_switch')},railoff(){audio.play('land_soft')},drift(){hero.react('determined',1)},driftboost(c){audio.play('boost_pad',{rate:1.15});hud.combo(Math.max(1,P.combo),'Drift burst');rings.fire(P.pos.clone().addScaledVector(P.o.u,1),P.o.f,{s:6,d:.4})},
  bump(){audio.play('land_soft',{rate:1.4});cam.hit(.15)},stompstart(){audio.play('homing_dash',{rate:.7})},
  hurt(d){audio.play('hurt');audio.play('lose_nuts');audio.voice('chirp_ouch');cam.hit(.8);input.rumble(1,350);hero.react('hurt',.9);ent.scatterNuts(P.pos.clone().addScaledVector(P.o.u,1),vel(),d.lost);hud.comboOff();flash=.18},
  splash(p){if(/rail|land1|gap1/.test(P.seg?.tag||''))railDeaths++;P.assist=railDeaths>=2;audio.play('splash');cam.hit(.6);P.deaths++;for(let i=0;i<60;i++){const a=Math.random()*6.28,s=Math.random()*7;parts.spawn({x:p.x,y:.3,z:p.z,vx:Math.cos(a)*s,vy:10+Math.random()*16,vz:Math.sin(a)*s,kind:1,r:.95,gc:1,b:1,a:.6,size:.6,grow:2.2,life:1.2,g:22})}respawnT=1.15},
};
let respawnT=0;
function setState(s){state=s;hud.screen(s==='title'?'title':s==='result'?'res':s==='pause'?'pause':null)}
function restart(){respawnT=0;acc=0;slow=1;flash=0;preBoost=9;railDeaths=0;P.assist=false;for(const k of PULSE)pend[k]=0;audio.pause(false);ghost.start();ent.lastS=undefined;ent.reset();P.nuts=0;P.score=0;P.energy=.4;P.deaths=0;P.reset(20);P.goalYaw=0;P.wind=0;cp=20;runT=0;cam.snap();trails.forEach(t=>t.clear());countN=3.2;setState('count');hud.comboOff();audio.duck(1);audio.music('music');extras.resetRocket()}
function finish(){audio.duck(.25,.15);audio.play('goal_fanfare');audio.play('chirp_happy',{delay:.5});P.control=false;const nb=!best||runT<best;if(nb&&(!bot||G.keepBot)){best=runT;localStorage.setItem('puff1n.best',best);ghost.save(runT)}resT=0;setState('goal');hud.msg('Liftoff!');extras.launch(audio);hero.react('happy',600);const sc=(runT<66?3:runT<74?2:runT<86?1:0)+(P.nuts>250?2:P.nuts>150?1:0)+(P.score>5000?1:0)-P.deaths;G.result={time:runT,best:best||runT,nuts:P.nuts,total:L.nuts.length,score:P.score,rank:sc>=5?'S':sc>=4?'A':sc>=2?'B':'C'}}
async function begin(){hud.q('#play').blur();await audio.start();restart()}
hud.q('#play').onclick=begin;hud.q('#again').onclick=()=>{audio.play('ui_select');restart()};hud.q('#restart').onclick=()=>restart();const pause=()=>{if(state!=='run'&&state!=='count')return;prevState=state;setState('pause');audio.pause(true)},resume=()=>{if(state!=='pause')return;setState(prevState);audio.pause(false)};hud.q('#resume').onclick=resume;let prevState='run';
addEventListener('blur',pause);document.addEventListener('visibilitychange',()=>document.hidden&&pause());
// ---- effects tied to motion
const wheelP=(side,back=.55)=>tv.copy(P.pos).addScaledVector(P.o.r,side*1.02).addScaledVector(P.o.f,-back).addScaledVector(P.o.u,.10).clone();
function motionFx(dt){const v=vel().clone(),o=P.o,run=P.mode==='run'&&!P.dead,b=P.boosting||P.padT>0;
  const spark=(p,n,sp,dir=0)=>{for(let i=0;i<n;i++){const k=.35+Math.random()*.5;parts.spawn({x:p.x,y:p.y,z:p.z,vx:v.x*k+o.u.x*(1+Math.random()*sp*.5)+o.r.x*((Math.random()-.5)*sp+dir*sp),vy:v.y*k+o.u.y*(1+Math.random()*sp*.5)+o.r.y*((Math.random()-.5)*sp+dir*sp),vz:v.z*k+o.u.z*(1+Math.random()*sp*.5)+o.r.z*((Math.random()-.5)*sp+dir*sp),rx:v.x,ry:v.y,rz:v.z,...FIRE,size:.05+Math.random()*.045,life:.25+Math.random()*.35,g:20,st:.016})}};
  if(run&&(P.drift||b||P.v>60)){const n=P.drift?5:b?2:Math.random()<.35?1:0;spark(wheelP(P.drift?P.driftDir*-1:-1),n,7,P.drift?-P.driftDir*.6:0);spark(wheelP(P.drift?P.driftDir:1),Math.ceil(n*.6),6)}
  if(P.scrape>0&&run)spark(tv.copy(P.pos).addScaledVector(o.r,Math.sign(P.x)*1.25).addScaledVector(o.u,.45).clone(),4,5,-Math.sign(P.x)*.5);
  if(P.mode==='rail'&&P.hopT<=0){for(const s of[-.5,.5])spark(tv.copy(P.pos).addScaledVector(o.f,-.5+s*.3).addScaledVector(o.r,s*.4).addScaledVector(o.u,-.1).clone(),4,8)}
  if(run&&P.v>30&&Math.random()<dt*22){const p=wheelP(Math.random()<.5?1:-1,.9);parts.spawn({x:p.x,y:p.y,z:p.z,vx:v.x*.3,vy:v.y*.3+1.2,vz:v.z*.3,kind:1,r:.72,gc:.66,b:.56,a:.20,size:.4,grow:3.2,life:.5,drag:1})}
  if(run&&P.pos.y<14&&!/start|meadow|final|outro/.test(P.seg?.tag||'')&&P.v>50&&Math.random()<dt*24){const s=Math.random()<.5?-1:1;const p=tv.copy(P.pos).addScaledVector(o.r,s*9-P.x).addScaledVector(o.f,14);parts.spawn({x:p.x,y:Math.max(1,p.y-6),z:p.z,vx:-o.r.x*s*2,vy:7+Math.random()*6,vz:-o.r.z*s*2,kind:1,r:.95,gc:1,b:1,a:.22,size:1,grow:3.5,life:.9,g:12})}
  const al=P.dead?0:Math.min(1,b||P.mode==='homing'?1:Math.max(0,(P.v-46)/40)*.5+(P.drift?.4:0));const S=P.jumped||P.mode==='homing'?0:1;
  trails[0].update(wheelP(-1.0,.9).addScaledVector(o.u,.28),o.u,al,camera);trails[1].update(wheelP(1.0,.9).addScaledVector(o.u,.28),o.u,al,camera);trails[2].update(wheelP(-1.35,.2).addScaledVector(o.u,1.3),o.r,al*.8,camera);trails[3].update(wheelP(1.35,.2).addScaledVector(o.u,1.3),o.r,al*.8,camera)}
function sounds(){if(!audio.ready)return;const k=P.v/88,on=state==='run'||state==='goal'||state==='count';const gr=P.mode==='run'&&!P.dead;audio.set('motor_loop',on?(gr?.35+.35*k:.18):0,.62+k*1.05+(P.boosting?.15:0));audio.set('wind_speed',on?Math.max(0,k-.25)*1.05:0,.8+k*.5);audio.set('boost_loop',P.boosting||P.padT>0?.8:0,.9+k*.25);audio.set('grind_loop',P.mode==='rail'&&P.hopT<=0?.7:P.scrape>0&&gr?.45:0,.8+k*.35);audio.set('drift_loop',P.drift?.7:0,.85+k*.3);audio.set('amb_ocean',.35+.5*Math.max(0,1-P.pos.y/60));audio.set('waterfall_loop',extras.fallGain(camera.position));let dn=0;if(state==='run')for(const d of L.drones)if(!d.dead){const z=Math.abs(d.s-P.s);if(z<45)dn=Math.max(dn,1-z/45)}audio.set('drone_hum',dn*dn*.7,1+dn*.25);audio.bright(state==='run'?Math.max(.35,k*1.15):state==='title'?1:.8)}
// ---- cinematic cameras
const lookP=new V();
function titleCam(t){P.reset(735);P.v=0;P.wind=34;P.world();const o=P.o,a=.52+Math.sin(t*.2)*.10,r=6.9;camera.position.copy(P.pos).addScaledVector(o.f,Math.cos(a)*r).addScaledVector(o.r,Math.sin(a)*r).addScaledVector(o.u,1.35+Math.sin(t*.3)*.15);lookP.copy(P.pos).addScaledVector(o.u,2.05);const rt=nv.copy(lookP).sub(camera.position).cross(camera.up.set(0,1,0)).normalize();lookP.addScaledVector(rt,-1.75);camera.lookAt(lookP);camera.fov=46;camera.updateProjectionMatrix()}
function countCam(k,t){cam.snap();cam.update(P,.016,t);const a=camera.position.clone(),qa=camera.quaternion.clone(),fa=camera.fov;const o=P.o,e=1-Math.min(1,k),s=e*e*(3-2*e);const ang=Math.PI*(1-s)*.92;const r=5+s*1.2;const p=P.pos.clone().addScaledVector(o.f,-Math.cos(ang)*r).addScaledVector(o.r,Math.sin(ang)*r).addScaledVector(o.u,.9+s*1.8);camera.position.lerpVectors(p,a,s**3);camera.up.set(0,1,0);camera.lookAt(P.pos.clone().addScaledVector(o.u,1.4).addScaledVector(o.f,s*8));camera.quaternion.slerp(qa,s**2);camera.fov=48+(fa-48)*s;camera.updateProjectionMatrix()}
const gq=new THREE.Quaternion(),gm=new THREE.Matrix4();
function goalCam(t){if(t<1.1)return cam.update(P,.016,clock);const o=P.o,k=1-Math.exp(-.045*Math.min(1,(t-1.1)));const c=P.pos.clone().addScaledVector(o.f,-8.6).addScaledVector(o.r,.6+Math.sin(t*.22)*.7).addScaledVector(o.u,1.15);camera.position.lerp(c,k);const rt=new V().copy(P.pos).sub(camera.position).cross(new V(0,1,0)).normalize();lookP.copy(P.pos).addScaledVector(o.u,3.1+.35*THREE.MathUtils.smoothstep(t,4,8)).addScaledVector(rt,-2.9).addScaledVector(o.u,-.35);gm.lookAt(camera.position,lookP,new V(0,1,0));gq.setFromRotationMatrix(gm);camera.quaternion.slerp(gq,k*1.6);camera.fov+=(52-camera.fov)*.03;camera.updateProjectionMatrix()}
const fwd=new V(),proj=new V();
function frame(dt){
  clock+=dt;const I=input.poll();if(bot&&state==='run')bot(I);if(I.mute)audio.mute();
  if(state==='title'){if(I.enter||I.jumpP)begin()}else if(state==='result'){if(I.enter||I.jumpP||I.restart)restart()}
  else if(state==='pause'){if(I.restart)restart();else if(I.pause||(input.pad&&I.jumpP))resume()}
  else{if(I.restart)restart();else if(I.pause)pause()}
  if(state==='pause')return draw(0);
  slow+=(1-slow)*(1-Math.exp(-14*dt));const gdt=dt*slow;
  if(state==='count'){const a=Math.ceil(countN);countN-=dt;const b=Math.ceil(countN);if(b!==a&&b>0&&b<4){hud.msg(String(b),'count');audio.play('count_beep')}if(I.boostP)preBoost=countN;if(!I.boost)preBoost=9;
    if(countN<=0){setState('run');hud.msg('Go!','count');audio.play('count_go');P.wind=0;
      if(I.boost&&preBoost<.5){P.v=78;P.padT=1.1;P.gain(.25);hud.msg('Rocket start!');audio.play('boost_start');cam.hit(.6);flash=.12;rings.fire(P.pos.clone().addScaledVector(P.o.u,1.1),P.o.f,{s:7,d:.5,follow:P});audio.voice('chirp_wow')}
      else if(I.boost){P.v=8;audio.play('boost_empty');hero.react('hurt',.7)}else{audio.voice('chirp_go');if(I.y>0||bot)P.v=34}}}
  const sim=state==='run'||state==='goal';
  if(sim){acc+=gdt;if(state==='run')runT+=gdt;for(const k of PULSE)pend[k]|=I[k];
    const fr=Object.assign({},I,pend);if(state==='goal'){fr.x=fr.y=0;for(const k of PULSE)fr[k]=0}
    while(acc>=1/120){acc-=1/120;P.step(1/120,fr);for(const k of PULSE)fr[k]=pend[k]=0}
    if(state==='goal'){const stop=L.goal+56,rem=stop-P.s;P.v=rem<.3?0:Math.min(P.v,Math.sqrt(Math.max(0,rem)*118));P.drift=P.v>14?1:0;P.driftDir=1;resT+=dt;P.goalYaw=Math.PI*THREE.MathUtils.smootherstep(resT,1.5,2.7);if(resT>6.4){hud.result(G.result);setState('result')}}
    P.findLock(L.drones);for(const [e,d] of P.ev)EV[e]?.(d);P.ev.length=0;ent.update(P,gdt,clock,cb);
    if(respawnT>0){respawnT-=dt;if(respawnT<=0){const v=railDeaths?44:30;P.reset(cp+2,v);P.inv=1.5;P.nuts=Math.floor(P.nuts*.8);cam.snap();trails.forEach(t=>t.clear());audio.play('respawn');flash=.8}}
    if(state==='run')ghost.sample(P,runT);
  }else ent.update(P,dt,clock,NOCB);
  // render between the last two physics steps so motion is even at any refresh rate
  const S=[P.s,P.x,P.h],k=sim&&Math.abs(P.s-P.ps)<4?acc*120:1;P.s=P.ps+(S[0]-P.ps)*k;P.x=P.px+(S[1]-P.px)*k;P.h=P.ph+(S[2]-P.ph)*k;P.world();
  motionFx(sim?gdt:dt);
  if(P.comboT<0)hud.comboOff();const tag=P.seg?.tag;hud.tip(state==='run'&&!best&&(tag!=='start'||runT>.6)?segTips[tag]:state==='count'?'Hold <kbd>Shift</kbd> just before Go for a rocket start':'');
  const w=state==='run'&&P.mode==='rail'&&P.hopT<=0?P.warn:null;hud.hop(w?w.dir:0);if(w&&w.at!==beepAt){beepAt=w.at;audio.play('count_beep',{rate:1.25});}
  if(state==='result')resT+=dt;
  if(state==='title'){titleCam(clock);for(const d of L.drones)d.o.visible=false}else if(state==='count')countCam(countN/3.2,clock);else if(state==='goal'||state==='result')goalCam(resT);else if(!P.dead)cam.update(P,gdt,clock);
  if(!hero.missing){hero.root.visible=true;hero.update(P,gdt,clock);if(P.dead)hero.root.visible=false}
  if(state==='title'){const e=clock%7;if(e<dt)hero.react(['happy','wow','determined'][Math.floor(clock/7)%3],1.3)}
  ghost.update(P,runT,state==='run'&&!P.dead);
  parts.update(gdt);rings.update(gdt,P.pos,camera);
  if(P.lock&&state==='run'){ent.at(P.lock.s,P.lock.x,P.lock.h);proj.copy(ent.p).project(camera);hud.lock((proj.x*.5+.5)*innerWidth,(.5-proj.y*.5)*innerHeight,true,P.lock!==G.ll)}else hud.lock(0,0,false);G.ll=P.lock;
  hud.update(P,runT,best,L.goal);sounds();draw(dt);
  if(state!=='title'){[P.s,P.x,P.h]=S;P.world()}}
const NOCB={nut(){},pad(){},touch(){},crate(){},gate(){}};
function draw(dt){flash=Math.max(0,flash-dt*1.8);post.flash.value=flash*.8;post.boost.value+=((P.boosting||P.padT>0?1:Math.max(0,P.v/88-.6))-post.boost.value)*Math.min(1,dt*6);post.blur.value=.27+.16*post.boost.value;
  if(G.fc)G.fc(camera);env.update(dt);world.spin.forEach(t=>t.r.rotation.z+=t.v*dt);extras.update(dt,clock,camera);plants.update(camera.position);env.dome.position.copy(camera.position);env.dome.updateMatrixWorld();camera.updateMatrixWorld();camera.getWorldDirection(fwd);const f=G.fc?camera.position:P.pos;hs.tick(f,fwd);water.update(camera);post.update();post.render()}
Object.assign(G,{env,world,water,post,hs,terr,sun,P,L,T,ent,cam,hero,input,hud,audio,plants,extras,dyn,frame,restart,setState,state:()=>state,parts,
  // test hooks
  play(s=20,v=50){restart();setState('run');countN=0;P.reset(s,v);cp=s;cam.snap()},auto(on=true,o={}){bot=on?makeBot(P,L,T,o):null},free(x,y,z,a,b,c,fov=60){G.fc=k=>{k.position.set(x,y,z);k.up.set(0,1,0);k.lookAt(a,b,c);k.fov=fov;k.updateProjectionMatrix()}},unfree(){G.fc=null},
  step(n=1,dt=1/60){for(let i=0;i<n;i++)frame(dt)}});
prog(.88,'Compiling light');await tick();setState('title');
let last=performance.now(),fc=0;const ft=[];G.ft=ft;
frame(1/60);await tick();mark('first');prog(.93);
// visit the course once so every pipeline is compiled before the player sees it
if(!q.has('nowarm')){const S=[60,240,500,700,1010,1400,1660,1860,2250,2790,3260,3700,4420,4640,4800];const warm=o=>parts.spawn({x:P.pos.x,y:P.pos.y,z:P.pos.z,...o});for(let i=0;i<S.length;i++){P.reset(S[i],60);P.boosting=true;cam.snap();cam.update(P,.016,1);for(const k of[0,1,2])warm({kind:k});rings.fire(P.pos,P.o.f,{});plants.update(camera.position);ent.update(P,.016,1,{nut(){},pad(){},touch(){},crate(){},gate(){}});motionFx(.016);extras.fl.g.visible=true;extras.fl.power.value=.01;draw(1/60);prog(.93+.06*i/S.length);await tick()}extras.fl.g.visible=false;ent.reset();parts.p.length=0;trails.forEach(t=>t.clear());P.reset(20)}
mark('warm');
renderer.setAnimationLoop(ts=>{const n=ts??performance.now(),ms=n-last;last=n;if(!G.paused){if(fc>20)dynamic(ms);ft.push(ms);if(ft.length>600)ft.shift();frame(Math.min(.05,ms/1000))}fc++;if(fc===6){mark('ready');G.ready=true;hud.load(1,'Ready');hud.loaded()}});
if(q.has('auto')){G.auto();setTimeout(()=>{restart()},600)}
