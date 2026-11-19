// Actual painter recovery after the browser discards an idle canvas backing store.
const fs=require('fs'),path=require('path'),os=require('os'),assert=require('assert/strict'),{createRequire}=require('module');
(async()=>{
 const build=path.resolve(process.env.MOTCHI_PREPARED_SOURCE),req=createRequire(path.join(build,'src/apps/desktop/package.json'));
 const {createServer}=await import(req.resolve('vite')),{chromium}=req(path.join(build,'node_modules/@playwright/test'));
 const root=fs.mkdtempSync(path.join(os.tmpdir(),'motchi-mark-recovery-'));
 fs.writeFileSync(path.join(root,'index.html'),'<canvas id="mark"></canvas><script type="module" src="/fixture.ts"></script>');
 fs.writeFileSync(path.join(root,'fixture.ts'),`import {paintMark} from '/@fs/${build}/src/packages/hud/src/bots/mark-painter.ts';
 const canvas=document.querySelector('canvas')!,ctx=canvas.getContext('2d')!,artwork=document.createElement('canvas');artwork.width=artwork.height=32;artwork.getContext('2d')!.fillRect(0,0,32,32);
 window.ready=0;window.lost=0;window.painter=paintMark(canvas,ctx,{actor:{state:{},invalidate(){},due:Infinity} as any,key:'fixture',light:false,artwork,form:null,sheet:null,props:{current:{size:24,enabled:false,outline:0}},localAim:{current:[0,0]},onReady:()=>window.ready++,onLost:()=>window.lost++});
 window.pixels=()=>Array.from(ctx.getImageData(0,0,canvas.width,canvas.height).data).filter((v,i)=>i%4===3&&v>0).length;`);
 const server=await createServer({root,configFile:false,server:{host:'127.0.0.1',port:0,fs:{allow:[root,build]}},resolve:{alias:{react:req.resolve('react')}},esbuild:{jsx:'automatic'}});let browser;
 try{
  await server.listen();browser=await chromium.launch({headless:true,executablePath:process.env.MOTCHI_TEST_BROWSER||chromium.executablePath()});const page=await browser.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.goto('http://127.0.0.1:'+server.httpServer.address().port);await page.waitForFunction(()=>window.ready===1);assert(await page.evaluate(()=>pixels())>0);
  for(const kind of ['visibilitychange','resize','pageshow','contextrestored']){
   const count=await page.evaluate(kind=>{const c=document.querySelector('canvas');c.width=c.width;if(kind==='visibilitychange')document.dispatchEvent(new Event(kind));else if(kind==='contextrestored')c.dispatchEvent(new Event(kind));else window.dispatchEvent(new Event(kind));return pixels()},kind);
   assert(count>0,kind+' must repaint an unchanged idle mark');
  }
  await page.evaluate(()=>document.querySelector('canvas').dispatchEvent(new Event('contextlost',{cancelable:true})));assert.equal(await page.evaluate(()=>lost),1);
  await page.evaluate(()=>document.querySelector('canvas').dispatchEvent(new Event('contextrestored')));assert.equal(await page.evaluate(()=>ready),2);
  await page.evaluate(()=>{painter.dispose();window.dispatchEvent(new Event('pageshow'))});assert.deepEqual(errors,[]);
  console.log('PASS: idle mark redraw on visibility, resize, page restore and context recovery; fallback and cleanup');
 }finally{if(browser)await browser.close();await server.close();fs.rmSync(root,{recursive:true,force:true})}
})().catch(e=>{console.error(e);process.exitCode=1});
