const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const path=require('node:path');
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.APIL_CHROME,headless:true});
 try{
  const page=await browser.newPage({viewport:{width:1280,height:1000}}),errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.addInitScript(()=>{
   Object.defineProperty(window,'RouteEditor',{configurable:true,get(){return this.editorFactory;},set(value){const create=value.create;value.create=function(...args){window.testEditor=create.apply(this,args);return testEditor;};this.editorFactory=value;}});
   window.commands=[];window.savedPath=Array.from({length:7},(_,i)=>[i*20,0,0,i===2?1:0,0]);
   window.pendingReplies=[];window.holdReplies=false;window.failNext=false;
   window.emit=payload=>District.update(payload);
   const stroke=CanvasRenderingContext2D.prototype.stroke;
   window.strokes=[];
   CanvasRenderingContext2D.prototype.stroke=function(...args){strokes.push({color:this.strokeStyle,width:this.lineWidth});return stroke.apply(this,args);};
   window.chrome.webview={addEventListener(){},postMessage(command){
    commands.push(command);const p=command.split('|');
    if(p[0]!=='section')return;
    const modern=p[1]==='save'||p[1]==='reset',reset=p[1]==='reset';
    const id=modern?p[2]:p[1],from=Number(p[modern?3:2]),to=Number(p[modern?4:3]);
    const token=modern?p.at(-1):null;
    const reject=failNext;failNext=false;
    const reply=()=>{
     if(reject){emit({sectionEdit:{token,id,error:'Не удалось сохранить участок.'}});return;}
     const kmh=reset?0:Number(p[modern?5:4]),ignore=reset?'0':p[modern?6:5];
     for(let i=from+1;i<=to+1;i++){savedPath[i][2]=kmh;if(ignore!=='keep')savedPath[i][3]=Number(ignore);if(reset)savedPath[i][4]=0;}
     emit({path:savedPath.map(p=>p.slice()),message:reset?'Настройки участка удалены.':'Параметры участка сохранены.'});
     if(modern)emit({sectionEdit:{token,id}});
    };
    if(holdReplies)pendingReplies.push(reply);else setTimeout(reply,50);
   }};
  });
  await page.goto('file:///'+path.resolve(process.env.APIL_SOURCE,'ui/index.html').replaceAll('\\','/'));
  await page.waitForFunction(()=>window.District);
  await page.evaluate(()=>{emit({connected:true,selectedRoute:'one',routeColor:'#3158ad',routes:[{id:'one',name:'Маршрут 1',color:'#3158ad',points:7}],path:savedPath.map(p=>p.slice()),points:7});District.navigate('route');});
  const speed=page.locator('#section-speed'),apply=page.locator('#section-apply');
  async function select(from,to){await page.evaluate(([from,to])=>{testEditor.select(from,to);const popup=document.querySelector('#section-popup');popup.hidden=false;popup.style.left='650px';popup.style.top='80px';},[from,to]);}
  const saveCount=()=>page.evaluate(()=>commands.filter(c=>c.startsWith('section|')).length);
  await select(0,2);await speed.fill('70');await apply.click();
  assert.equal(await saveCount(),1,'speed alone must save across mixed obstacle rules');
  await page.waitForFunction(()=>savedPath[1][2]===70);
  assert.deepEqual(await page.evaluate(()=>savedPath.slice(1,4).map(p=>p[3])),[0,1,0]);
  await page.waitForFunction(()=>!document.querySelector('#section-editor').disabled);
  assert.equal(await speed.inputValue(),'70');

  // Old success messages and mismatched acknowledgments must not finish a new save.
  await page.evaluate(()=>holdReplies=true);await speed.fill('90');await apply.click();
  await page.evaluate(()=>{emit({message:'Параметры участка сохранены.',speed:12});emit({sectionEdit:{id:'one',token:'old-request'}});});
  assert.equal(await speed.inputValue(),'90');assert.equal(await apply.isDisabled(),true);
  await page.evaluate(()=>{holdReplies=false;pendingReplies.shift()();});
  await page.waitForFunction(()=>!document.querySelector('#section-editor').disabled);
  assert.equal(await speed.inputValue(),'90');

  // Editing boundaries after entering speed must preserve the draft on blur.
  await speed.fill('110');await page.locator('#section-to').fill('4');await apply.click();
  await page.waitForFunction(()=>savedPath[4][2]===110);
  assert.deepEqual(await page.evaluate(()=>commands.filter(c=>c.startsWith('section|')).at(-1).split('|').slice(3,7)),['0','3','110','keep']);
  await page.waitForFunction(()=>!document.querySelector('#section-editor').disabled);

  // Save failure retains the value for retry; no misleading success notice.
  await page.evaluate(()=>failNext=true);await speed.fill('80');await apply.click();
  await page.waitForFunction(()=>document.querySelector('#section-feedback').textContent==='Не удалось сохранить участок.');
  assert.equal(await speed.inputValue(),'80');assert.equal(await apply.isEnabled(),true);
  await apply.click();await page.waitForFunction(()=>savedPath[1][2]===80);
  await page.waitForFunction(()=>!document.querySelector('#section-editor').disabled);

  // Repeated edits, explicit obstacle changes, reset and persisted-value reopening.
  for(const value of [25,50,100,65]){await speed.fill(String(value));await apply.click();await page.waitForFunction(v=>savedPath[1][2]===v,value);await page.waitForFunction(()=>!document.querySelector('#section-editor').disabled);}
  await page.locator('#section-obstacles').selectOption('1');await speed.fill('75');await apply.click();
  await page.waitForFunction(()=>savedPath[4][2]===75);await page.waitForFunction(()=>!document.querySelector('#section-editor').disabled);
  assert.deepEqual(await page.evaluate(()=>savedPath.slice(1,5).map(p=>p[3])),[1,1,1,1]);
  await select(0,3);assert.equal(await speed.inputValue(),'75');

  // Custom speed stays conspicuous without hover or selection, even on a white route.
  await page.evaluate(()=>{testEditor.select(5,5);document.querySelector('#section-popup').hidden=true;strokes=[];testEditor.draw();});
  assert.ok(await page.evaluate(()=>strokes.some(s=>s.width===5)),'custom speed uses a thicker line');
  const dark='#3158ad',bright=await page.evaluate(()=>testEditor.color('#3158ad',[0,0,25,0,0]));
  const channels=c=>[1,3,5].map(i=>parseInt(c.slice(i,i+2),16));
  assert.ok(channels(bright).every((c,i)=>c>channels(dark)[i]),'every RGB channel brightens');
  await page.locator('#route-canvas').screenshot({path:process.env.APIL_SCREENSHOT||'section-speed.png'});
  await select(0,3);await page.locator('#section-reset').click();
  await page.waitForFunction(()=>savedPath.slice(1,5).every(p=>p[2]===0&&p[3]===0));
  await page.waitForFunction(()=>!document.querySelector('#section-editor').disabled);
  assert.equal(await speed.inputValue(),'0');
  assert.deepEqual(errors,[]);
  console.log('PASS: mixed obstacle policies, delayed/stale acknowledgments, draft boundaries, save error/retry, repeated saves, explicit rules, reset and brighter/thicker speed sections');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exit(1)});
