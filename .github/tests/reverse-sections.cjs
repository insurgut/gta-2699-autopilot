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
   window.nativePath=Array.from({length:7},(_,i)=>[i*20,0,0,i===3?1:0,0,1]);
   window.commands=[];window.rejectNext=false;window.holdReplies=false;window.pendingReplies=[];
   window.emit=p=>District.update(p);
   window.chrome.webview={addEventListener(){},postMessage(command){
    commands.push(command);const p=command.split('|');if(p[0]!=='reverseSection')return;
    const reject=rejectNext;rejectNext=false;
    const reply=()=>{
     if(reject){emit({reverseSectionSaved:{token:p[7],id:p[2],error:'Не удалось сохранить направление участка.'}});return;}
     for(let i=Number(p[3])+1;i<=Number(p[4])+1;++i)nativePath[i][5]=Number(p[5]);
     emit({path:nativePath.map(p=>p.slice()),points:nativePath.length});
     emit({reverseSectionSaved:{token:p[7],id:p[2]}});
    };
    if(holdReplies)pendingReplies.push(reply);else setTimeout(reply,50);
   }};
  });
  await page.goto('file:///'+path.resolve(process.env.APIL_SOURCE,'ui/index.html').replaceAll('\\','/'));
  await page.waitForFunction(()=>window.District);
  await page.evaluate(()=>{emit({connected:true,selectedRoute:'one',routeColor:'#60aaff',path:nativePath.map(p=>p.slice()),points:7,routes:[{id:'one',name:'Маршрут 1',color:'#60aaff',points:7}]});District.navigate('route');});
  const toggle=page.locator('[data-reverse-section=toggle]'),forward=page.locator('[data-reverse-section=forward]');
  const count=()=>page.evaluate(()=>commands.filter(c=>c.startsWith('reverseSection|save|')).length);
  const saved=()=>page.waitForFunction(()=>!document.querySelector('[data-reverse-section=forward]').disabled);
  async function drag(from,to){
   await page.locator('#route-canvas').scrollIntoViewIfNeeded();
   const pos=await page.evaluate(([from,to])=>{const r=document.querySelector('#route-canvas').getBoundingClientRect();return [from,to].map(x=>{const p=testEditor.project([x,0]);return {x:r.x+p[0],y:r.y+p[1]};});},[from,to]);
   await page.mouse.move(pos[0].x,pos[0].y);await page.mouse.down();
   await page.mouse.move(pos[1].x,pos[1].y,{steps:10});await page.mouse.up();
  }
  assert.equal(await page.locator('[data-reverse=toggle],[data-reverse=meters],.reverse-maneuver-controls').count(),0,'retired point/distance UI is removed');
  await toggle.click();assert.equal(await toggle.getAttribute('aria-pressed'),'true');
  await drag(25,85);await saved();
  assert.equal(await count(),1);
  assert.deepEqual(await page.evaluate(()=>nativePath.map(p=>p[5])),[1,1,-1,-1,-1,-1,1]);
  assert.equal(await page.locator('#section-popup').isVisible(),false,'marking must not open the speed editor');
  assert.equal(await toggle.getAttribute('aria-pressed'),'true');
  assert.deepEqual(await page.evaluate(()=>nativePath.map(p=>p[0])),[0,20,40,60,80,100,120]);
  assert.equal(await page.evaluate(()=>nativePath[3][3]),1,'obstacle policy remains unchanged');

  await forward.click();await saved();
  assert.deepEqual(await page.evaluate(()=>nativePath.map(p=>p[5])),[1,1,1,1,1,1,1]);
  await drag(85,25);await saved();assert.equal(await count(),3,'either mouse drag direction selects the same interval');
  assert.deepEqual(await page.evaluate(()=>commands.filter(c=>c.startsWith('reverseSection|')).at(-1).split('|').slice(3,7)),['1','4','-1','7']);
  await toggle.click();assert.equal(await toggle.getAttribute('aria-pressed'),'false');
  const before=await count();await drag(5,15);assert.equal(await count(),before,'off mode cannot mark reverse');
  assert.equal(await page.locator('#section-popup').isVisible(),true,'normal speed selection still works');

  await toggle.click();await page.evaluate(()=>{holdReplies=true;rejectNext=false;});await drag(105,115);
  await page.evaluate(()=>emit({reverseSectionSaved:{token:'stale',id:'one'}}));
  assert.equal(await forward.isDisabled(),true);
  await toggle.click();await page.evaluate(()=>{holdReplies=false;pendingReplies.shift()();});
  await page.waitForFunction(()=>nativePath[6][5]===-1);
  assert.equal(await toggle.getAttribute('aria-pressed'),'false','acknowledgment cannot turn marking on again');

  await toggle.click();await page.evaluate(()=>rejectNext=true);await drag(5,15);
  await page.waitForFunction(()=>document.querySelector('.route-overview-toolbar [role=status]').textContent==='Не удалось сохранить направление участка.');
  assert.equal(await page.evaluate(()=>nativePath[1][5]),1);
  await drag(5,15);await saved();assert.equal(await page.evaluate(()=>nativePath[1][5]),-1);
  await toggle.click();
  await page.locator('#route-canvas').screenshot({path:process.env.APIL_SCREENSHOT||'reverse-sections.png'});
  await toggle.click();await page.evaluate(()=>District.navigate('settings'));
  assert.equal(await toggle.getAttribute('aria-pressed'),'false');
  await page.evaluate(()=>District.navigate('route'));await toggle.click();await page.evaluate(()=>emit({playing:true}));
  assert.equal(await toggle.isDisabled(),true);assert.equal(await toggle.getAttribute('aria-pressed'),'false');
  assert.equal(await page.evaluate(()=>commands.some(c=>c.startsWith('reverse|')||c==='action|103')),false,'no ruler/distance commands or immediate driving');
  assert.deepEqual(errors,[]);
  console.log('PASS: LMB route ranges, forward reset, off mode, unchanged geometry, retained policies, reversed drag, delayed/stale replies, retry, page/play cleanup and no retired system');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exit(1)});
