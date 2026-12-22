// Downloads CC0 PBR sets from Poly Haven, packs them as webp: <name>_c (sRGB colour), <name>_n (GL normal), <name>_arm (AO, rough, metal)
import {execFileSync as x} from 'child_process';import fs from 'fs';
const S={ // game name: [asset, resolution]
 deck:['concrete_floor_worn_001','2k'],deckmetal:['metal_plate_02','1k'],asphalt:['asphalt_pit_lane','2k'],paint:['rusty_painted_metal','2k'],
 rust:['rust_coarse_01','1k'],steel:['green_metal_rust','1k'],concrete:['concrete_wall_008','2k'],mossc:['concrete_moss','1k'],
 cliff:['cliff_side','2k'],cliff2:['rock_face_03','2k'],grass:['leafy_grass','2k'],ground:['aerial_grass_rock','1k'],moss:['mossy_rock','1k'],plank:['weathered_planks','1k']};
const only=process.argv.slice(2);
for(const [n,[a,r]] of Object.entries(S)){ if(only.length&&!only.includes(n))continue;
 const f=await(await fetch('https://api.polyhaven.com/files/'+a)).json();
 const pick=k=>{const m=f[k]?.[r];return (m?.jpg||m?.png)?.url};
 const u={c:pick('Diffuse')||pick('diffuse')||pick('col_1')||pick('Color')||pick('coll1'),n:pick('nor_gl'),arm:pick('arm')};
 for(const [k,url] of Object.entries(u)){ if(!url){console.log('MISSING',n,k,Object.keys(f).join());continue}
  const p=`raw/tex/${n}_${k}.jpg`; if(!fs.existsSync(p))fs.writeFileSync(p,Buffer.from(await(await fetch(url)).arrayBuffer()));
  x('cwebp',['-quiet','-q',k=='n'?'92':'86','-sharp_yuv',p,'-o',`public/textures/${n}_${k}.webp`]);} console.log(n,a);}
