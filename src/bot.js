// Autopilot used for tests, attract mode and capture. Reads the same state a player sees.
import {LANES} from './layout.js';
export function makeBot(P,L,T,{skill=1,boost=true}={}){let cd=0;return I=>{
  I.y=1;I.x=0;I.jump=0;I.jumpP=0;I.boost=0;I.boostP=0;I.down=0;I.downP=0;I.left=I.right=0;cd-=1/60;const seg=T.segAt(P.s);
  if(P.mode==='rail'&&P.hopT<=0){const a=P.s+4,b=P.s+P.v*.55;const bad=l=>L.railBreaks.some(([k,x,y])=>k===l&&y>a&&x<b);if(bad(P.lane)){const o=[P.lane-1,P.lane+1].filter(l=>l>=0&&l<3&&!bad(l));if(o.length){if(o[0]<P.lane)I.left=1;else I.right=1}else if(cd<0){I.jumpP=1;I.jump=1;cd=.4}}
    const dr=L.drones.find(d=>!d.dead&&d.s>P.s&&d.s<P.s+22&&Math.abs(d.x-LANES[P.lane])<1.5);if(dr&&cd<0){I.jumpP=1;I.jump=1;cd=.3}return}
  let tx=0,best=1e9;for(const n of L.nuts)if(!n.got&&n.s>P.s+4&&n.s<P.s+45&&n.s<best){best=n.s;tx=n.x}
  for(const c of L.crates)if(!c.dead&&c.s>P.s&&c.s<P.s+38&&Math.abs(c.x-tx)<2.6)tx=c.x+(c.x>0?-4.2:4.2);
  I.x=Math.max(-1,Math.min(1,(tx-P.x)*.55-P.vx*.05));
  if(P.mode==='air'){I.jump=1;if(P.lock&&cd<0&&skill){I.jumpP=1;cd=.18}else if(P.vh<-2&&P.dj&&cd<0&&(seg.gap||P.air>.42)&&skill){I.jumpP=1;cd=.25}}
  else{const d=L.drones.find(d=>!d.dead&&d.s>P.s+8&&d.s<P.s+30&&Math.abs(d.x-P.x)<3);if(d&&cd<0&&skill){I.jumpP=1;I.jump=1;cd=.35}
    const g=T.segAt(P.s+40);if(boost&&(P.energy>.45||P.boosting)&&P.energy>.06&&!g.gap){I.boost=1;if(!P.boosting)I.boostP=1}}
}}
