// Headless WebGPU capture. usage: node tools/cap.mjs "query" name "js expr" [name "js expr" ...]  -> shots/<name>.png
import {chromium} from 'playwright-core';
const [query,...rest]=process.argv.slice(2);const W=+(process.env.W||1920),H=+(process.env.H||1080);
const b=await chromium.launch({channel:'chrome',headless:true,args:['--enable-unsafe-webgpu','--enable-features=WebGPU','--use-angle=metal','--ignore-gpu-blocklist','--enable-gpu','--autoplay-policy=no-user-gesture-required']});
const p=await b.newPage({viewport:{width:W,height:H}});const seen=new Set();
p.on('console',m=>{const t=m.type();if(t==='error'||t==='warning'||process.env.V){const s=m.text().slice(0,1500);if(!seen.has(s)&&seen.size<14){seen.add(s);console.log('['+t+']',s)}}});p.on('pageerror',e=>console.log('PAGEERROR',e.message,e.stack?.slice(0,600)));
await p.goto('http://localhost:'+(process.env.PORT||5190)+'/?'+query);
try{await p.waitForFunction(()=>window.__g?.ready,null,{timeout:+(process.env.TO||90000)})}catch(e){console.log('NOT READY',await p.evaluate(()=>JSON.stringify(window.__g?.log)))}
for(let i=0;i<rest.length;i+=2){const r=await p.evaluate(async e=>{const v=await (0,eval)('(async()=>{'+e+'})()');return v===undefined?null:JSON.stringify(v)},rest[i+1]).catch(e=>'ERR '+e.message);if(r)console.log(rest[i],r);await p.waitForTimeout(+(process.env.WAIT||900));if(rest[i]!=='-')await p.screenshot({path:`shots/${rest[i]}.png`,type:'png'})}
console.log(await p.evaluate(()=>JSON.stringify(window.__g?.log)));await b.close();
