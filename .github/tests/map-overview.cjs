const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const path=require('node:path');
(async()=>{
 const browser=await chromium.launch({...(process.env.APIL_CHROME?{executablePath:process.env.APIL_CHROME}:{}),headless:true});
 try{
 const page=await browser.newPage({viewport:{width:1280,height:1000}});
 const errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.addInitScript(()=>{
   const point=(x,y=0)=>[x,y,0,1,0,0,0];
   window.testRoutes=Array.from({length:10},(_,i)=>({id:'r'+i,name:'Маршрут '+i,color:['#60aaff','#ffb54d','#63e6a0'][i%3],
     points:[point(i*100),point((i+1)*100),point((i+2)*100)]}));
   testRoutes.push({id:'far',name:'Другая дорога',color:'#f55',points:[point(0,100),point(100,100),point(200,100)]});
   window.commands=[];window.saved=0;window.rejectNext=false;
   window.emit=payload=>window.District.update(payload);
   window.publish=(extra={})=>emit({routes:testRoutes.map(r=>({...r,points:r.points.length})),...extra});
   window.chrome.webview={addEventListener(){},postMessage(command){
     commands.push(command);const p=command.split('|');
     if(p[1]==='mapAll')setTimeout(()=>emit({routeMapOverview:{token:p[2],routes:testRoutes}}),0);
     if(p[1]==='mergeChain')setTimeout(()=>{
       if(rejectNext){rejectNext=false;emit({routeChainSaved:{token:p[2],error:'Не удалось сохранить маршрут.'}});return;}
       const id='joined'+(++saved);
       testRoutes.push({id,name:'Склеенный маршрут '+saved,color:'#baa5ff',points:[point(0),point(1100)]});
       publish({selectedRoute:id,message:'Склеенный маршрут сохранён.'});
       emit({routeChainSaved:{token:'stale',id:'wrong'}});
       emit({routeChainSaved:{token:p[2],id}});
     },50);
     if(p[1]==='delete')setTimeout(()=>{testRoutes=testRoutes.filter(r=>r.id!==p[2]);publish({selectedRoute:'r0',message:'Маршрут удалён.'});},0);
   }};
 });
 await page.goto('file:///'+path.resolve(process.env.APIL_SOURCE||'apil-build','ui/index.html').replaceAll('\\','/'));
 await page.waitForFunction(()=>window.District);
 await page.evaluate(()=>{publish({connected:true,selectedRoute:'r0',path:[[0,0,0,0,0],[100,0,0,0,0],[200,0,0,0,0]],points:3});District.navigate('route');});
 const show=page.locator('[data-overview=show]'),edit=page.locator('[data-overview=edit]');
 const pairs=page.locator('[data-chain=pairs]'),save=page.locator('[data-chain=save]');
 const more=page.locator('[data-chain=continue]'),undo=page.locator('[data-chain=undo]');
 const count=()=>page.evaluate(()=>commands.filter(x=>x.startsWith('route|mergeChain|')).length);
 const label=n=>String.fromCharCode(65+n*2)+'→'+String.fromCharCode(66+n*2);
 await show.click();
 await page.waitForFunction(()=>document.querySelector('.route-overview-toolbar [role=status]').textContent.includes('11'),null,{timeout:3000});
 async function clickWorld(x,y=0){
   const canvas=page.locator('#route-canvas');await canvas.scrollIntoViewIfNeeded();await canvas.press('Home');
   await page.waitForTimeout(180);
   const box=await canvas.boundingBox(),scale=Math.min(box.width/1200,box.height/200,5);
   await page.mouse.click(box.x+box.width/2+(x-550)*scale,box.y+box.height/2-(y-50)*scale);
 }
 async function join(n){await clickWorld(n*100);await clickWorld(n*100);
   assert.equal(await pairs.textContent(),Array.from({length:n},(_,i)=>label(i)).join(' · '));
   assert.equal(await save.isEnabled(),true);
 }
 async function waitClosed(){await page.waitForFunction(()=>document.querySelector('[data-overview=edit]').getAttribute('aria-pressed')==='false');
   await page.waitForFunction(()=>!document.querySelector('[data-overview=edit]').disabled);}
 async function removeLast(){const id=await page.evaluate(()=>'joined'+saved);await page.locator('[data-route-delete='+id+']').click();
   await page.waitForFunction(id=>!testRoutes.some(r=>r.id===id),id);await page.waitForFunction(()=>!document.querySelector('[data-overview=edit]').disabled);}
 await edit.click();await join(1);assert.equal(await count(),0);await edit.click();await waitClosed();
 assert.deepEqual(await page.evaluate(()=>commands.find(x=>x.startsWith('route|mergeChain|')).split('|').slice(3)),['r0','3','1','r1','0','3']);
 await removeLast();
 // Four pairs, no intermediate native saves; map clicks continue directly.
 await edit.click();for(let n=1;n<=4;n++)await join(n);
 assert.equal(await count(),1);await save.click();await waitClosed();
 assert.equal(await page.evaluate(()=>commands.filter(x=>x.startsWith('route|mergeChain|')).at(-1).split('|').length),21);
 await removeLast();
 // All eight pairs, explicit continue, undo, and a ninth join blocked.
 await edit.click();for(let n=1;n<=8;n++){if(n>1)await more.click();await join(n);}
 assert.equal(await more.isDisabled(),true);assert.match(await pairs.textContent(),/O→P/);
 await undo.click();assert.equal(await save.isEnabled(),true);await join(8);
 await clickWorld(900);await clickWorld(900);assert.equal(await pairs.textContent(),Array.from({length:8},(_,i)=>label(i)).join(' · '));
 if(process.env.APIL_SCREENSHOT)await page.screenshot({path:process.env.APIL_SCREENSHOT});
 await page.evaluate(()=>rejectNext=true);await save.click();
 await page.waitForFunction(()=>document.querySelector('[data-chain=status]').textContent==='Не удалось сохранить маршрут.');
 assert.match(await pairs.textContent(),/O→P/);assert.equal(await save.isEnabled(),true);
 await save.click();await waitClosed();
 const packet=await page.evaluate(()=>commands.filter(x=>x.startsWith('route|mergeChain|')).at(-1).split('|'));
 assert.equal(packet.length,37);
 for(let n=1;n<=8;n++)assert.deepEqual(packet.slice(5+(n-1)*4,9+(n-1)*4),[String(n),'r'+n,'0','3']);
 await removeLast();
 // Incomplete/invalid next pair cannot silently save or erase confirmed joins.
 const before=await count();await edit.click();await join(1);await more.click();await clickWorld(200);await clickWorld(0,100);
 assert.equal(await save.isDisabled(),true);await edit.click();assert.equal(await edit.getAttribute('aria-pressed'),'true');assert.equal(await count(),before);
 await undo.click();assert.equal(await pairs.textContent(),'A→B');assert.equal(await save.isEnabled(),true);
 await page.keyboard.press('Escape');assert.equal(await edit.getAttribute('aria-pressed'),'false');assert.equal(await count(),before);
 await edit.click();await edit.click();assert.equal(await edit.getAttribute('aria-pressed'),'false');
 // The older map button must open the same eight-join editor.
 await page.getByRole('button',{name:'Соединить на карте',exact:true}).click();
 assert.equal(await edit.getAttribute('aria-pressed'),'true');
 await join(1);await join(2);await page.keyboard.press('Escape');
 assert.equal(await page.evaluate(()=>commands.some(x=>x.startsWith('route|mapPair|')||x.startsWith('route|mergeAt|'))),false);
 await page.evaluate(()=>publish({playing:true}));assert.equal(await edit.isDisabled(),true);
 assert.deepEqual(errors,[]);
 console.log('PASS: 1/4/8 joins, AB..OP, direct continuation, continue button, undo, max 8, atomic save, native error retry, delete, cancel and invalid pairs');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exit(1)});
