/* Shared Motchi character renderer. Presentation only; transports own all actions. */
(() => {
  'use strict';
  let serial = 0;
  const resting = {headX:109,headY:157,headR:-5,bodyX:158,bodyY:178,bodySX:1.18,bodySY:.54,eye:.12,ear:-9,tail:-12,pawLX:90,pawRX:126,rearLX:185,rearRX:207,legs:.08};
  const standing = {headX:111,headY:102,headR:-2,bodyX:163,bodyY:138,bodySX:1.17,bodySY:.72,eye:1,ear:1,tail:2,pawLX:113,pawRX:140,rearLX:185,rearRX:209,legs:1};
  const expressions = {
    idle:{},hover:{headR:-3,eye:.5,ear:0,tail:-9},
    question:{headR:5,eye:.95,ear:5,tail:3},
    listening:{headR:-4,eye:1,ear:6,tail:3},
    thinking:{headR:8,eye:.78,ear:0,tail:0},
    speaking:{headR:0,eye:.96,ear:3,tail:5},
    complete:{headR:-3,eye:.85,ear:4,tail:10},
  };
  const names = {idle:'Lying down',hover:'Stirring while lying down',standing:'Standing ready',question:'An agent needs an answer',listening:'Listening',thinking:'Thinking',speaking:'Speaking',complete:'Celebrating completion'};
  const f = n => n.toFixed(3);
  function artwork(id) {
    return `<svg viewBox="45 15 225 205" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Husky Motchi lying down" style="display:block;width:100%;height:100%;overflow:visible">
    <defs>
      <radialGradient id="${id}-coat" cx="32%" cy="20%" r="84%"><stop stop-color="#d9e2e9"/><stop offset=".48" stop-color="#9baebf"/><stop offset=".83" stop-color="#6c8094"/><stop offset="1" stop-color="#4d6177"/></radialGradient>
      <radialGradient id="${id}-face" cx="34%" cy="25%" r="77%"><stop stop-color="#b6c6d4"/><stop offset=".5" stop-color="#859caf"/><stop offset=".88" stop-color="#5b728c"/><stop offset="1" stop-color="#485f77"/></radialGradient>
      <radialGradient id="${id}-cream" cx="34%" cy="20%" r="85%"><stop stop-color="#fffefa"/><stop offset=".62" stop-color="#eaf0f0"/><stop offset="1" stop-color="#bac8d0"/></radialGradient>
      <linearGradient id="${id}-ear" x1="0" y1="0" x2=".8" y2="1"><stop stop-color="#a8bacb"/><stop offset="1" stop-color="#4c647e"/></linearGradient>
      <radialGradient id="${id}-inner"><stop stop-color="#e0c3c6"/><stop offset="1" stop-color="#a88e9e"/></radialGradient>
      <radialGradient id="${id}-eye" cx="30%" cy="20%" r="80%"><stop stop-color="#a7e2f5"/><stop offset=".55" stop-color="#62aacd"/><stop offset="1" stop-color="#2c648a"/></radialGradient>
      <radialGradient id="${id}-nose" cx="38%" cy="20%" r="85%"><stop stop-color="#697686"/><stop offset=".4" stop-color="#384759"/><stop offset="1" stop-color="#1d2b3c"/></radialGradient>
      <linearGradient id="${id}-scarf" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#91b2c2"/><stop offset="1" stop-color="#4b7187"/></linearGradient>
      <filter id="${id}-blur"><feGaussianBlur stdDeviation="4"/></filter>
      <filter id="${id}-shade" x="-30%" y="-30%" width="160%" height="170%"><feDropShadow dx="0" dy="2" stdDeviation="2" flood-color="#354b65" flood-opacity=".16"/></filter>
    </defs>
    <ellipse data-part="shadow" cx="150" cy="209" rx="82" ry="9" fill="#344052" opacity=".15" filter="url(#${id}-blur)"/>
    <g data-part="lift">
      <g data-part="tail"><path d="M0 0 C29 7 47-10 38-28 C35-35 28-39 23-35" fill="none" stroke="#758da4" stroke-width="27" stroke-linecap="round"/><path d="M0 3 C25 9 42-9 35-24 C32-30 28-33 25-31" fill="none" stroke="url(#${id}-cream)" stroke-width="17" stroke-linecap="round"/></g>
      <g data-part="rearFarLeg"><path d="M-9-63 Q-16-43-8-30 L-10-2 Q1 4 11-2 L8-24 Q19-47 10-63Z" fill="#8399ad"/></g>
      <g data-part="frontFarLeg"><path d="M-10-65 Q-13-38-8-19 L-9-2 H10 L10-27 12-65Z" fill="#bbccd5"/></g>
      <ellipse data-part="rearFarPaw" rx="16" ry="8" fill="#c0cfd8"/>
      <g data-part="body"><ellipse cx="0" cy="0" rx="48" ry="48" fill="url(#${id}-coat)"/><ellipse cx="-16" cy="14" rx="27" ry="30" fill="url(#${id}-cream)"/><path d="M30 7 Q39 25 31 39" fill="none" stroke="#4b617a" stroke-width="1.5" opacity=".17" stroke-linecap="round"/></g>
      <g data-part="rearLeg"><path d="M-10-64 Q-17-42-6-28 L-9-2 Q1 5 12-1 L11-25 Q22-45 11-64Z" fill="url(#${id}-coat)"/><path d="M-8-22L-9-2 Q1 5 12-1L11-24Q1-18-8-22Z" fill="url(#${id}-cream)"/></g>
      <ellipse data-part="backPaw" rx="19" ry="10" fill="url(#${id}-cream)"/>
      <g data-part="frontLeg"><path d="M-11-65 Q-13-42-9-22 L-11-2 Q0 5 12-2 L10-25 12-65Z" fill="url(#${id}-cream)"/></g>
      <g data-part="collar"><path d="M-36 1 Q0 20 35 1 L32 12 Q0 28-33 11Z" fill="url(#${id}-scarf)"/><path d="M15 16L27 12 32 33 18 28Z" fill="url(#${id}-scarf)"/><circle cx="-1" cy="17" r="5.5" fill="#d9b46c"/><circle cx="-2" cy="15" r="1.6" fill="#ffedbb"/></g>
      <g data-part="head">
        <g data-part="earL"><path d="M-43-24 C-53-38-54-68-47-76 C-35-72-20-47-20-29Z" fill="url(#${id}-ear)" filter="url(#${id}-shade)"/><path d="M-41-34 Q-48-54-46-63 Q-34-54-29-37Z" fill="url(#${id}-inner)"/></g>
        <g data-part="earR"><path d="M23-30 C26-48 41-74 52-76 C59-61 56-38 43-23Z" fill="url(#${id}-ear)" filter="url(#${id}-shade)"/><path d="M32-37 Q38-54 49-63 Q52-49 43-33Z" fill="url(#${id}-inner)"/></g>
        <path d="M-55-7 C-55-37-32-50-4-49 C28-53 53-32 55-6 C61 18 43 42 13 46 C-19 52-50 37-55 16 C-59 6-57-1-55-7Z" fill="url(#${id}-face)" filter="url(#${id}-shade)"/>
        <path d="M-52 2 C-52-14-40-27-28-25 C-17-25-9-15 0-3 C9-15 17-25 28-25 C42-26 54-10 54 4 C53 32 28 45 3 45 C-22 47-52 30-52 2Z" fill="url(#${id}-cream)"/>
        <path d="M-8-48 Q-7-30 0-12 Q7-30 9-48 Q0-50-8-48Z" fill="#f4f8f7"/>
        <g data-part="eyeL"><ellipse rx="7.8" ry="10" fill="url(#${id}-eye)"/><ellipse rx="3.6" ry="6.5" fill="#1b3249"/><ellipse cx="-2.1" cy="-3.8" rx="2.2" ry="2.9" fill="#fffdf7"/><ellipse cx="2.5" cy="4" rx="1" ry="1.2" fill="#d8f0fa" opacity=".7"/></g>
        <g data-part="eyeR"><ellipse rx="7.8" ry="10" fill="url(#${id}-eye)"/><ellipse rx="3.6" ry="6.5" fill="#1b3249"/><ellipse cx="-2.1" cy="-3.8" rx="2.2" ry="2.9" fill="#fffdf7"/><ellipse cx="2.5" cy="4" rx="1" ry="1.2" fill="#d8f0fa" opacity=".7"/></g>
        <path data-part="lidL" d="M-33-5 Q-26 0-19-5" fill="none" stroke="#52677d" stroke-width="2.3" stroke-linecap="round"/>
        <path data-part="lidR" d="M19-5 Q26 0 33-5" fill="none" stroke="#52677d" stroke-width="2.3" stroke-linecap="round"/>
        <ellipse cx="-39" cy="13" rx="9" ry="4" fill="#e8ad96" opacity=".4"/><ellipse cx="39" cy="13" rx="9" ry="4" fill="#e8ad96" opacity=".4"/>
        <ellipse cx="0" cy="23" rx="27" ry="19" fill="url(#${id}-cream)"/>
        <ellipse data-part="mouth" cx="0" cy="32" rx="6" ry="5" fill="#b57b70" opacity="0"/>
        <path d="M-9 15 Q-2 10 8 14 C10 18 4 23 0 23 C-5 23-10 19-9 15Z" fill="url(#${id}-nose)"/><ellipse cx="-2" cy="15" rx="3.2" ry="1.1" fill="#adbec9" opacity=".5"/>
        <path d="M0 23V28 M0 28 Q-7 35-12 28 M0 28 Q7 35 12 28" fill="none" stroke="#637991" stroke-width="1.6" stroke-linecap="round"/>
      </g>
      <g data-part="pawL"><ellipse rx="19" ry="10" fill="url(#${id}-cream)" filter="url(#${id}-shade)"/><path d="M-5 3V7 M3 4V8" stroke="#8d9eae" opacity=".55" stroke-width="1.2" stroke-linecap="round"/></g>
      <g data-part="pawR"><ellipse rx="17" ry="9" fill="url(#${id}-cream)" filter="url(#${id}-shade)"/><path d="M-5 3V7 M3 4V8" stroke="#8d9eae" opacity=".55" stroke-width="1.2" stroke-linecap="round"/></g>
    </g></svg>`;
  }
  class Pet {
    constructor(container, options = {}) {
      if (!container) throw new TypeError('Motchi needs a presentation container');
      this.container=container;this.compact=!!options.compact;this.id=`motchi-pet-${++serial}`;container.innerHTML=artwork(this.id);
      this.svg=container.querySelector('svg');this.parts=Object.fromEntries([...container.querySelectorAll('[data-part]')].map(e=>[e.dataset.part,e]));
      this.state='idle';this.hovered=false;this.engaged=false;this.pose={...resting};this.ear=-9;this.tail=-12;
      this.phase=0;this.age=0;this.last=0;this.frame=0;this.dead=false;this.paused=false;this.recentEvents=new Set();
      this.motion=matchMedia('(prefers-reduced-motion: reduce)');this.reducedOverride=options.reducedMotion ?? null;
      this.visibility=()=>{this.last=0;this.schedule();};
      this.preference=()=>{this.render(0);this.schedule();};
      this.motion.addEventListener('change',this.preference);document.addEventListener('visibilitychange',this.visibility);
      // The embedded preview can report a visible target as nonintersecting.
      // Use page visibility and the host's explicit pause signal for suspension.
      this.render(0);this.schedule();
    }
    get reduced(){return this.motion.matches || this.reducedOverride===true;}
    get visualState(){return this.state==='idle'?(this.engaged?'standing':this.hovered?'hover':'idle'):this.state;}
    setEngaged(value){
      this.engaged=!!value;
      if(!this.engaged&&['listening','thinking','speaking'].includes(this.state))this.state='idle';
      this.svg.setAttribute('aria-label',`Husky Motchi · ${names[this.visualState]}`);this.render(0);this.schedule();
    }
    setState(state, eventId){
      if(!Object.hasOwn(expressions,state)||state==='hover')throw new TypeError(`Unknown Motchi state: ${state}`);
      if(eventId&&this.recentEvents.has(eventId))return false;
      if(eventId){this.recentEvents.add(eventId);if(this.recentEvents.size>100)this.recentEvents.delete(this.recentEvents.values().next().value);}
      if(this.state===state&&state!=='complete')return false;
      this.state=state;this.age=0;this.svg.setAttribute('aria-label',`Husky Motchi · ${names[this.visualState]}`);this.render(0);this.schedule();return true;
    }
    setHover(value){this.hovered=!!value;this.svg.setAttribute('aria-label',`Husky Motchi · ${names[this.visualState]}`);this.render(0);this.schedule();}
    setReducedMotion(value){this.reducedOverride=value;this.last=0;this.render(0);this.schedule();}
    setPaused(value){this.paused=!!value;this.last=0;this.render(0);this.schedule();}
    schedule(){
      if(this.frame){cancelAnimationFrame(this.frame);this.frame=0;}
      const status=this.dead?'disposed':this.paused?'paused':this.reduced?'reduced':document.hidden?'hidden':'running';
      this.container.dataset.motionState=status;
      if(status!=='running')return;
      this.frame=requestAnimationFrame(now=>{this.frame=0;const dt=this.last?Math.min(.05,(now-this.last)/1000):0;this.last=now;this.phase+=dt;this.age+=dt;this.render(dt);this.schedule();});
    }
    render(dt){
      const reduced=this.reduced||this.paused,state=this.visualState;
      const p={...(this.engaged?standing:resting),...(expressions[state]||{})},k=reduced?1:1-Math.exp(-dt*9);
      for(const key of Object.keys(p))this.pose[key]+=(p[key]-this.pose[key])*k;
      const a=this.pose,t=this.phase,breath=reduced?0:Math.sin(t*1.42)*.85;
      const celebrate=state==='complete'&&!reduced?Math.max(0,1-this.age/2.1):0;
      const hop=celebrate&&this.engaged?Math.pow(Math.sin(Math.min(1,this.age/1.25)*Math.PI*2),2)*4*celebrate:0;
      const nod=reduced?0:Math.sin(t*.73)*.55;
      const earFlick=!reduced&&t%11.7>10.9?Math.sin((t%11.7-10.9)*Math.PI/.8)*3:0;
      this.ear+=(a.ear+earFlick-this.ear)*(reduced?1:1-Math.exp(-dt*7));
      this.tail+=(a.tail-this.tail)*(reduced?1:1-Math.exp(-dt*8));
      const wag=reduced?0:Math.sin(t*(celebrate?18:state==='hover'?7:2.2))*(celebrate?17*celebrate:state==='idle'?1.2:4);
      const tr=(part,value)=>this.parts[part].setAttribute('transform',value);
      tr('lift',`translate(0 ${f(-hop)})`);
      tr('body',`translate(${f(a.bodyX)} ${f(a.bodyY-breath*.3)}) scale(${f(a.bodySX)} ${f(a.bodySY+breath*.008)})`);
      tr('head',`translate(${f(a.headX)} ${f(a.headY-breath+nod)}) rotate(${f(a.headR+(state==='question'&&!reduced?Math.sin(t*.65)*1.2:0))})`);
      tr('collar',`translate(${f(a.headX+4)} ${f(a.headY+37-breath)}) rotate(${f(a.headR*.4)})`);
      tr('earL',`rotate(${f(this.ear)} -31 -31)`);tr('earR',`rotate(${f(-this.ear*.72)} 35 -30)`);
      tr('tail',`translate(${f(a.bodyX+39)} ${f(a.bodyY+1)}) rotate(${f(this.tail+wag)} 0 0)`);
      tr('rearFarLeg',`translate(${f(a.rearRX)} 198) scale(1 ${f(a.legs)})`);
      tr('rearFarPaw',`translate(${f(a.rearRX)} 198)`);
      tr('rearLeg',`translate(${f(a.rearLX)} 201) scale(1 ${f(a.legs)})`);
      tr('backPaw',`translate(${f(a.rearLX)} 201)`);
      tr('frontFarLeg',`translate(${f(a.pawRX)} 199) scale(1 ${f(a.legs)})`);
      tr('frontLeg',`translate(${f(a.pawLX)} 201) scale(1 ${f(a.legs)})`);
      tr('pawL',`translate(${f(a.pawLX)} 201)`);tr('pawR',`translate(${f(a.pawRX)} 202)`);
      const blinkAge=t%5.8,blink=reduced?1:blinkAge>5.5?Math.abs((blinkAge-5.65)/.15):1;
      const eye=Math.max(.035,a.eye*Math.min(1,blink));
      tr('eyeL',`translate(-26 -7) scale(1 ${f(eye)})`);tr('eyeR',`translate(26 -7) scale(1 ${f(eye)})`);
      this.parts.eyeL.setAttribute('opacity',a.eye<.22?'0':'1');this.parts.eyeR.setAttribute('opacity',a.eye<.22?'0':'1');
      this.parts.lidL.setAttribute('opacity',a.eye<.22?'1':'0');this.parts.lidR.setAttribute('opacity',a.eye<.22?'1':'0');
      const mouth=state==='speaking'&&!reduced?.4+.6*Math.abs(Math.sin(t*9)):celebrate*.6;
      this.parts.mouth.setAttribute('opacity',f(mouth));tr('mouth',`translate(0 ${f(32*(1-mouth))}) scale(1 ${f(Math.max(.1,mouth))})`);
      this.parts.shadow.setAttribute('rx',f(82-hop*.7));this.parts.shadow.setAttribute('opacity',f(.15-hop*.004));
      if(this.compact)this.svg.setAttribute('viewBox',`45 ${f(75-60*a.legs)} 225 ${f(145+60*a.legs)}`);
      this.container.dataset.pose=state;
      this.container.dataset.posture=this.engaged?'standing':'lying';
    }
    destroy(){this.dead=true;if(this.frame)cancelAnimationFrame(this.frame);this.motion.removeEventListener('change',this.preference);document.removeEventListener('visibilitychange',this.visibility);this.container.replaceChildren();}
  }
  globalThis.MotchiPet=Object.freeze({mount:(container,options)=>new Pet(container,options),artwork:()=>artwork(`motchi-art-${++serial}`),states:Object.freeze(Object.keys(expressions).filter(s=>s!=='hover'))});
})();
