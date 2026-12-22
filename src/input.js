// Keyboard + gamepad with buffered presses.
export class Input{
  constructor(){this.k={};this.press={};this.auto=null;this.any=0;
    addEventListener('keydown',e=>{if(e.repeat)return;this.k[e.code]=1;this.press[e.code]=performance.now();this.any++;if(['Space','ArrowUp','ArrowDown','ArrowLeft','ArrowRight','Tab'].includes(e.code))e.preventDefault()});
    addEventListener('keyup',e=>{this.k[e.code]=0});addEventListener('blur',()=>{this.k={};this.press={}});this.pb=[];this.s={x:0,y:0,jump:0,jumpP:0,boost:0,boostP:0,down:0,downP:0,left:0,right:0,pause:0,restart:0,enter:0}}
  poll(){const k=this.k,p=this.press,o=this.s,now=performance.now();const hit=(...c)=>{for(const q of c)if(p[q]&&now-p[q]<130){p[q]=0;return 1}return 0};
    let x=(k.KeyD||k.ArrowRight?1:0)-(k.KeyA||k.ArrowLeft?1:0),y=(k.KeyW||k.ArrowUp?1:0)-(k.KeyS||k.ArrowDown?1:0);o.jump=k.Space||k.KeyJ||0;o.boost=k.ShiftLeft||k.ShiftRight||k.KeyK||0;o.down=k.KeyS||k.ArrowDown||0;
    o.jumpP=hit('Space','KeyJ');o.boostP=hit('ShiftLeft','ShiftRight','KeyK');o.downP=hit('KeyS','ArrowDown');o.left=hit('KeyA','ArrowLeft');o.right=hit('KeyD','ArrowRight');o.pause=hit('Escape','KeyP');o.restart=hit('KeyR');o.enter=hit('Enter');o.mute=hit('KeyM');
    const g=navigator.getGamepads?.()?.find?.(q=>q&&q.connected);if(g){const b=i=>g.buttons[i]?.pressed?1:0,e=i=>{const v=b(i),r=v&&!this.pb[i];this.pb[i]=v;return r?1:0};const ax=g.axes[0]||0;if(Math.abs(ax)>.16)x=ax;if(b(14))x=-1;if(b(15))x=1;const r=b(7)||b(5);
      if((g.axes[1]||0)<-.4||b(12)||g.buttons[7]?.value>.2)y=1;o.jump||=b(0);o.jumpP||=e(0);const be=e(2);o.boost||=b(2)||b(5);o.boostP||=be||e(5);o.down||=b(1)||b(6);o.downP||=e(1)||e(6);o.pause||=e(9);o.restart||=e(8);if(b(1)&&!Math.round(x))y=-1;o.enter||=o.jumpP;
      const l=ax<-.5,rr=ax>.5;if((l&&!this.pl)||e(14))o.left=1;if((rr&&!this.pr)||e(15))o.right=1;this.pl=l;this.pr=rr;if(o.jump||r)this.any++;this.pad=g}
    o.x=x;o.y=y;if(this.auto)this.auto(o);return o}
  rumble(a,ms){try{this.pad?.vibrationActuator?.playEffect('dual-rumble',{duration:ms,strongMagnitude:a,weakMagnitude:a*.7})}catch{}}
}
