// Headless Chrome screenshots. usage: node tools/shot.mjs url out.png [w h]
import {chromium} from 'playwright-core';
const [url,out,w=1200,h=1300]=process.argv.slice(2);const b=await chromium.launch({channel:'chrome',headless:true});const p=await b.newPage({viewport:{width:+w,height:+h}});await p.goto(url);
await p.evaluate(()=>{const s=document.querySelector('svg');if(s){s.setAttribute('viewBox','0 0 '+s.getAttribute('width')+' '+s.getAttribute('height'));s.setAttribute('width','100%');s.setAttribute('height','1290')}});
await p.screenshot({path:out});await b.close();
