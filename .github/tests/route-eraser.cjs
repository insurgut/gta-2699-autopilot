const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const path=require('node:path');
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.APIL_CHROME,headless:true});
 try{
  const page=await browser.newPage({viewport:{width:1360,height:1100}}),errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.addInitScript(()=>{
   Object.defineProperty(window,'RouteEditor',{configurable:true,get(){return this.editorFactory;},set(value){const create=value.create;value.create=function(...args){window.testEditor=create.apply(this,args);return testEditor;};this.editorFactory=value;}});
   window.nativePath=Array.from({length:13},(_,i)=>[i*10,0,i===7?30:0,i===7?1:0,0,i>=6&&i<=9?-1:1]);
   window.commands=[];window.rejectNext=false;window.holdReplies=false;window.pendingReplies=[];window.revision=1;window.routeHistory=null;
   window.emit=p=>District.update(p);
   window.chrome.webview={addEventListener(){},postMessage(command){
    commands.push(command);const p=command.split('|');if(p[0]!=='erase')return;
    const reject=rejectNext;rejectNext=false;
    const reply=()=>{
     if(reject){emit({routeErased:{id:p[2],token:p.at(-1),error:'Ошибка записи'}});return;}
     if(p[1]==='save'){
      routeHistory=nativePath.map(p=>p.slice());const removed=new Set();
      for(const range of p[5].split(',')){const [a,b]=range.split('-').map(Number);for(let i=a;i<=b;i++)removed.add(i);}
      nativePath=nativePath.filter((_,i)=>!removed.has(i));revision++;
     }else if(p[1]==='undo'){nativePath=routeHistory;routeHistory=null;revision++;}
     if(p[1]!=='preview')emit({path:nativePath.map(p=>p.slice()),points:nativePath.length});
     emit({routeErased:{id:p[2],token:p.at(-1),revision:String(revision),canUndo:Boolean(routeHistory)}});
    };if(holdReplies)pendingReplies.push(reply);else setTimeout(reply,40);
   }};
  });
  await page.goto('file:///'+path.resolve(process.env.APIL_SOURCE,'ui/index.html').replaceAll('\\','/'));
  await page.waitForFunction(()=>window.District);
  await page.evaluate(()=>{emit({connected:true,selectedRoute:'one',routeColor:'#60aaff',path:nativePath.map(p=>p.slice()),points:13,routes:[{id:'one',name:'Склеенный маршрут 1',color:'#60aaff',points:13}]});District.navigate('route');});
  const toggle=page.locator('[data-eraser=toggle]'),undo=page.locator('[data-eraser=undo]'),canvas=page.locator('#route-canvas');
  const count=()=>page.evaluate(()=>commands.filter(c=>c.startsWith('erase|save|')).length);
  async function point(x,y=0){await canvas.scrollIntoViewIfNeeded();return page.evaluate(([x,y])=>{const r=document.querySelector('#route-canvas').getBoundingClientRect(),p=testEditor.project([x,y]);return {x:r.x+p[0],y:r.y+p[1]};},[x,y]);}
  async function drag(a,b,y=0){const p=await point(a,y),q=await point(b,y);await page.mouse.move(p.x,p.y);await page.mouse.down();await page.mouse.move(q.x,q.y,{steps:10});await page.mouse.up();}
  async function ready(){await page.waitForFunction(()=>!document.querySelector('[data-eraser=toggle]').disabled);}
  await toggle.click();await ready();assert.equal(await toggle.getAttribute('aria-pressed'),'true');
  assert.equal(await page.locator('[data-reverse-section=toggle]').isDisabled(),true);
  await drag(0,20);await ready();assert.equal(await count(),1);
  assert.deepEqual(await page.evaluate(()=>nativePath.map(p=>p[0])),[30,40,50,60,70,80,90,100,110,120]);
  assert.deepEqual(await page.evaluate(()=>nativePath.find(p=>p[0]===70)),[70,0,30,1,0,-1],'surviving direction and speed policies retained');
  assert.equal(await page.locator('#section-popup').isVisible(),false);
  assert.equal(await undo.isDisabled(),false);await undo.click();await ready();assert.equal(await page.evaluate(()=>nativePath.length),13);
  assert.equal(await undo.isDisabled(),true);
  // A middle stroke removes just brushed points, with survivors reconnecting.
  await drag(40,50);await ready();assert.equal(await page.evaluate(()=>nativePath.some(p=>p[0]===40||p[0]===50)),false);
  await undo.click();await ready();
  // Escape cancels a held stroke, leaving geometry unchanged.
  const p=await point(50);await page.mouse.move(p.x,p.y);await page.mouse.down();await page.keyboard.press('Escape');await page.mouse.up();
  assert.equal(await page.evaluate(()=>nativePath.length),13);
  const before=await count();await drag(0,120);assert.equal(await count(),before,'cannot delete all points');
  await page.evaluate(()=>rejectNext=true);await drag(100,120);await ready();assert.equal(await page.evaluate(()=>nativePath.length),13);
  assert.match(await page.locator('.route-overview-toolbar [role=status]').textContent(),/Ошибка записи/);
  await page.evaluate(()=>holdReplies=true);await drag(100,120);
  await page.evaluate(()=>emit({routeErased:{id:'one',token:'stale',revision:'wrong'}}));assert.equal(await toggle.isDisabled(),true);
  await page.evaluate(()=>{holdReplies=false;pendingReplies.shift()();});await ready();assert.equal(await page.evaluate(()=>nativePath.length),10);
  await undo.click();await ready();
  await drag(0,20,50);assert.equal(await page.evaluate(()=>nativePath.length),13,'off-route stroke is a no-op');
  if(process.env.APIL_SCREENSHOT){const pos=await point(60);await page.mouse.move(pos.x,pos.y);await canvas.screenshot({path:process.env.APIL_SCREENSHOT});}
  await toggle.click();const off=await count();await drag(0,20);assert.equal(await count(),off,'off mode cannot erase');
  await toggle.click();await ready();await page.evaluate(()=>District.navigate('settings'));assert.equal(await toggle.getAttribute('aria-pressed'),'false');
  await page.evaluate(()=>District.navigate('route'));await toggle.click();await ready();await page.evaluate(()=>emit({playing:true}));
  assert.equal(await toggle.getAttribute('aria-pressed'),'false');assert.equal(await toggle.isDisabled(),true);
  assert.deepEqual(errors,[]);
  console.log('PASS: eraser brush, endpoint/middle removal, retained reverse/speed policies, undo, no whole-route deletion, Escape, error/retry, stale replies, off-route/off-mode and page/play cleanup');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exit(1)});
