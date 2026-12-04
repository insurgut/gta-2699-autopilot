const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const path=require('node:path');
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.APIL_CHROME,headless:true});
 try{
  const page=await browser.newPage({viewport:{width:1360,height:1000}}),errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.addInitScript(()=>{
   Object.defineProperty(window,'RouteEditor',{configurable:true,get(){return this.editorFactory;},set(value){const create=value.create;value.create=function(...args){window.testEditor=create.apply(this,args);return testEditor;};this.editorFactory=value;}});
   window.nativePath=[0,20,40,80].map(x=>[x,0,0,0,0,0]);window.commands=[];
   window.rejectNext=false;window.holdReplies=false;window.pendingReplies=[];
   window.emit=p=>District.update(p);
   window.chrome.webview={addEventListener(){},postMessage(command){
    commands.push(command);const p=command.split('|');if(p[0]!=='reverse'||p[1]!=='set')return;
    const reject=rejectNext;rejectNext=false;
    const reply=()=>{
     if(reject){emit({reverseManeuver:{token:p[7],id:p[2],error:'Не удалось сохранить манёвр.'}});return;}
     let edge=Number(p[3]),t=Number(p[4]),meters=Number(p[5]),index;
     if(t<=.001)index=edge;else if(t>=.999)index=edge+1;
     else{index=edge+1;const a=nativePath[edge],b=nativePath[edge+1],q=b.slice();q[0]=a[0]+(b[0]-a[0])*t;q[1]=a[1]+(b[1]-a[1])*t;q[5]=0;nativePath.splice(index,0,q);}
     nativePath[index][5]=meters;
     emit({path:nativePath.map(p=>p.slice()),points:nativePath.length,routes:[{id:'one',name:'Маршрут 1',color:'#60aaff',points:nativePath.length}]});
     emit({reverseManeuver:{token:p[7],id:p[2],point:index}});
    };
    if(holdReplies)pendingReplies.push(reply);else setTimeout(reply,50);
   }};
  });
  await page.goto('file:///'+path.resolve(process.env.APIL_SOURCE,'ui/index.html').replaceAll('\\','/'));
  await page.waitForFunction(()=>window.District);
  await page.evaluate(()=>{emit({connected:true,selectedRoute:'one',routeColor:'#60aaff',path:nativePath.map(p=>p.slice()),points:4,routes:[{id:'one',name:'Маршрут 1',color:'#60aaff',points:4}]});District.navigate('route');});
  const toggle=page.locator('[data-reverse=toggle]'),meters=page.locator('[data-reverse=meters]');
  const status=page.locator('.route-overview-toolbar [role=status]');
  const count=()=>page.evaluate(()=>commands.filter(c=>c.startsWith('reverse|set|')).length);
  async function clickAt(x){
   await page.locator('#route-canvas').scrollIntoViewIfNeeded();
   const pos=await page.evaluate(x=>{const [a,b]=testEditor.project([x,0]),r=document.querySelector('#route-canvas').getBoundingClientRect();return {x:r.x+a,y:r.y+b};},x);
   await page.mouse.click(pos.x,pos.y);
  }
  await toggle.click();assert.equal(await toggle.getAttribute('aria-pressed'),'true');
  assert.equal(await meters.inputValue(),'5');
  await clickAt(30);await page.waitForFunction(()=>nativePath.length===5&&nativePath[2][5]===5);
  await page.waitForFunction(()=>!document.querySelector('[data-reverse=meters]').disabled);
  assert.equal(await toggle.getAttribute('aria-pressed'),'true','saving a point must keep marking mode on');
  assert.equal(await count(),1);
  await toggle.click();assert.equal(await toggle.getAttribute('aria-pressed'),'false');
  assert.equal(await page.evaluate(()=>commands.some(c=>c==='action|103')),false,'marking never starts the car');
  await toggle.click();await clickAt(30);await meters.fill('9.5');await toggle.click();
  await page.waitForFunction(()=>nativePath[2][5]===9.5);
  assert.equal(await toggle.getAttribute('aria-pressed'),'false');
  assert.equal(await count(),2);

  // A native error keeps the selected point available for retry.
  await toggle.click();await page.evaluate(()=>rejectNext=true);await clickAt(50);
  await page.waitForFunction(()=>document.querySelector('.route-overview-toolbar [role=status]').textContent==='Не удалось сохранить манёвр.');
  assert.equal(await meters.isEnabled(),true);
  await meters.fill('6');await meters.press('Tab');
  await page.waitForFunction(()=>nativePath.some(p=>Math.abs(p[0]-50)<.01&&p[5]===6));
  await page.waitForFunction(()=>!document.querySelector('[data-reverse=meters]').disabled);

  // An unrelated acknowledgment must not unlock an outstanding change.
  await page.evaluate(()=>holdReplies=true);await meters.fill('7');await meters.press('Tab');
  await page.evaluate(()=>emit({reverseManeuver:{token:'old',id:'one',point:0}}));
  assert.equal(await meters.isDisabled(),true);
  await toggle.click();assert.equal(await toggle.getAttribute('aria-pressed'),'false');
  await page.evaluate(()=>{holdReplies=false;pendingReplies.shift()();});
  await page.waitForFunction(()=>nativePath.some(p=>Math.abs(p[0]-50)<.01&&p[5]===7));

  await toggle.click();await clickAt(30);assert.equal(await meters.inputValue(),'9.5');
  await page.locator('[data-reverse=remove]').click();await page.waitForFunction(()=>nativePath.filter(p=>p[5]>0).length===1);
  await page.waitForFunction(()=>!document.querySelector('[data-reverse=meters]').disabled);
  await toggle.click();
  await page.locator('#route-canvas').screenshot({path:process.env.APIL_SCREENSHOT||'reverse-preview.png'});
  await page.evaluate(()=>emit({playing:true}));assert.equal(await toggle.isDisabled(),true);
  await page.evaluate(()=>emit({playing:false}));
  await toggle.click();await meters.fill('0');const before=await count();await clickAt(65);
  assert.equal(await count(),before);assert.match(await status.textContent(),/1.*100/);
  await meters.fill('5');await toggle.click();
  assert.deepEqual(errors,[]);
  console.log('PASS: marking toggle, exact map point, distance edits, exit while saving, no immediate driving, failure/retry, stale replies, deletion, invalid distance and playing lock');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exit(1)});
