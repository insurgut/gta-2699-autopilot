const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const path=require('node:path');
(async()=>{
 const browser=await chromium.launch({...(process.env.APIL_CHROME?{executablePath:process.env.APIL_CHROME}:{}),headless:true});
 const page=await browser.newPage({viewport:{width:1200,height:950}});
 const errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.addInitScript(()=>{
   const point=(x,y=0)=>[x,y,0,1,0,0];
   window.testRoutes=[{id:'a',name:'Маршрут A',color:'#60aaff',points:[point(0),point(100),point(200)]},
     {id:'b',name:'Маршрут B',color:'#ffb54d',points:[point(100),point(200),point(300)]},
     {id:'c',name:'Маршрут C',color:'#63e6a0',points:[point(0,100),point(100,100),point(200,100)]}];
   window.commands=[];
   window.emit=payload=>window.District.update(payload);
   const publish=(extra={})=>emit({routes:testRoutes.map(r=>({...r,points:r.points.length})),...extra});
   window.chrome.webview={addEventListener(){},postMessage(command){
     commands.push(command);const p=command.split('|');
     if(p[1]==='mapAll')setTimeout(()=>emit({routeMapOverview:{token:p[2],routes:testRoutes}}),0);
     if(p[1]==='mergeAt')setTimeout(()=>{
       testRoutes.push({id:'joined',name:'Склеенный маршрут 1',color:'#baa5ff',points:[point(0),point(100),point(200),point(300)]});
       publish({selectedRoute:'joined',message:'Маршруты объединены в новый. Исходные сохранены.'});
     },0);
     if(p[1]==='delete')setTimeout(()=>{testRoutes=testRoutes.filter(r=>r.id!==p[2]);publish({selectedRoute:'a',message:'Маршрут удалён.'});},0);
   }};
 });
 await page.goto('file:///'+path.resolve(process.env.APIL_SOURCE||'apil-build','ui/index.html').replaceAll('\\','/'));
 await page.waitForFunction(()=>window.District);
 await page.evaluate(()=>{
   emit({connected:true,selectedRoute:'a',routes:testRoutes.map(r=>({...r,points:r.points.length})),
     path:[[0,0,0,0,0],[100,0,0,0,0],[200,0,0,0,0]],points:3});
   District.navigate('route');
 });
 const show=page.locator('[data-overview=show]'),edit=page.locator('[data-overview=edit]');
 await show.click();
 await page.waitForFunction(()=>document.querySelector('.route-overview-toolbar [role=status]').textContent.includes('3'));
 assert.equal(await show.getAttribute('aria-pressed'),'true');
 await edit.click();assert.equal(await edit.getAttribute('aria-pressed'),'true');
 async function clickWorld(x,y){
   await page.locator('#route-canvas').scrollIntoViewIfNeeded();
   await page.locator('#route-canvas').press('Home');
   await page.waitForTimeout(200);
   const box=await page.locator('#route-canvas').boundingBox();
   const scale=Math.min(box.width/400,box.height/200,5);
   await page.mouse.click(box.x+box.width/2+(x-150)*scale,box.y+box.height/2-(y-50)*scale);
 }
 await clickWorld(100,0);await clickWorld(100,0);
 if(process.env.APIL_SCREENSHOT)await page.screenshot({path:process.env.APIL_SCREENSHOT});
 assert.match(await page.locator('.route-overview-toolbar [role=status]').textContent(),/Стык выбран/);

 await edit.click();
 await page.waitForFunction(()=>commands.some(x=>x.startsWith('route|mergeAt|'))&&document.querySelector('[data-overview=edit]').getAttribute('aria-pressed')==='false');
 assert.equal(await page.evaluate(()=>commands.find(x=>x.startsWith('route|mergeAt|'))),'route|mergeAt|a|b|1|0|3|3');
 await page.locator('[data-route-delete=joined]').click();
 await page.waitForFunction(()=>!testRoutes.some(r=>r.id==='joined'));
 await page.waitForFunction(()=>document.querySelector('.route-overview-toolbar [role=status]').textContent.includes('3'));
 await edit.click();await clickWorld(100,0);await page.locator('[data-overview=cancel]').click();
 assert.equal(await edit.getAttribute('aria-pressed'),'false');
 assert.equal(await page.evaluate(()=>commands.filter(x=>x.startsWith('route|mergeAt|')).length),1);
 // Invalid elevated/remote connection must not produce a save command.
 await edit.click();await clickWorld(100,0);await clickWorld(0,100);
 await edit.click();assert.equal(await edit.getAttribute('aria-pressed'),'true');
 assert.equal(await page.evaluate(()=>commands.filter(x=>x.startsWith('route|mergeAt|')).length),1);
 await page.keyboard.press('Escape');
 assert.equal(await edit.getAttribute('aria-pressed'),'false');
 await edit.click();await edit.click();
 assert.equal(await edit.getAttribute('aria-pressed'),'false');
 assert.equal(await page.locator('.route-map-dock').evaluate(el=>el.classList.contains('is-joining')),false);
 await page.evaluate(()=>emit({playing:true}));assert.equal(await edit.isDisabled(),true);
 assert.deepEqual(errors,[]);
 console.log('PASS: all routes, two map clicks, save on toggle off, deletion refresh, cancel, invalid join, busy state');
 await browser.close();
})().catch(e=>{console.error(e);process.exit(1)});
