const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const path=require('node:path');
(async()=>{
 const browser=await chromium.launch({...(process.env.APIL_CHROME?{executablePath:process.env.APIL_CHROME}:{}),headless:true});
 try{
 const page=await browser.newPage({viewport:{width:1280,height:1000}}),errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 await page.addInitScript(()=>{
   window.originalPoints=[[0,0,10,0,0,0],[100,0,10,0,0,0],[200,0,10,0,0,0]];
   window.nativePoints=originalPoints.map(p=>p.slice());window.commands=[];window.rejectNext=false;
   window.nativeToken=null;window.nativeSerial=0;window.appliedTokens=[];window.lastSaveReply=null;
   window.emit=payload=>District.update(payload);
   window.chrome.webview={addEventListener(){},postMessage(command){
     commands.push(command);const p=command.split('|');
     if(p[1]==='correctionPreview')setTimeout(()=>{nativeToken=p[3];emit({routeCorrection:{kind:'preview',token:p[3],points:nativePoints}});},0);
     if(p[1]==='correct')setTimeout(()=>{
       if(rejectNext){rejectNext=false;emit({routeCorrection:{kind:'saved',token:p[3],error:'Не удалось сохранить маршрут.'}});return;}
       if(p[3]!==nativeToken||Number(p[10])!==nativePoints.length){emit({routeCorrection:{kind:'saved',token:p[3],error:'Устаревший запрос.'}});return;}
       appliedTokens.push(p[3]);nativeToken='native-next-'+(++nativeSerial);
       const edge=Number(p[4]),t=Number(p[5]),dx=Number(p[6]),dy=Number(p[7]),radius=Number(p[9]);
       const arcs=[0];for(let i=1;i<nativePoints.length;i++)arcs.push(arcs[i-1]+Math.hypot(...nativePoints[i].slice(0,3).map((v,k)=>v-nativePoints[i-1][k])));
       const center=arcs[edge]+(arcs[edge+1]-arcs[edge])*t,points=[],samples=[];
       for(let i=0;i<nativePoints.length;i++){
         points.push(nativePoints[i].slice());samples.push(arcs[i]);
         if(i+1>=nativePoints.length||arcs[i+1]-arcs[i]<.0001)continue;
         for(const offset of [-radius,-radius/2,0,radius/2,radius]){const s=center+offset;
           if(s<=arcs[i]+.0001||s>=arcs[i+1]-.0001)continue;
           const q=nativePoints[i+1].slice(),f=(s-arcs[i])/(arcs[i+1]-arcs[i]);for(let k=0;k<3;k++)q[k]=nativePoints[i][k]+(q[k]-nativePoints[i][k])*f;points.push(q);samples.push(s);
         }
       }
       for(let i=0;i<points.length;i++){const w=Math.max(0,1-Math.abs(samples[i]-center)/radius),f=w*w*(3-2*w);points[i][0]+=dx*f;points[i][1]+=dy*f;}
       nativePoints=points;
       emit({path:points.map(p=>[p[0],p[1],p[3],p[4],p[5]]),routes:[{id:'one',name:'Маршрут 1',color:'#60aaff',points:points.length}]});
       lastSaveReply={kind:'saved',token:p[3],nextToken:nativeToken,points};
       emit({routeCorrection:lastSaveReply});
     },50);
   }};
 });
 await page.goto('file:///'+path.resolve(process.env.APIL_SOURCE||'apil-build','ui/index.html').replaceAll('\\','/'));
 await page.waitForFunction(()=>window.District);
 await page.evaluate(()=>{emit({connected:true,selectedRoute:'one',routes:[{id:'one',name:'Маршрут 1',color:'#60aaff',points:3}],path:originalPoints.map(p=>[p[0],p[1],0,0,0]),points:3});District.navigate('route');});
 const toggle=page.locator('[data-correction=toggle]'),canvas=page.locator('#route-canvas');
 const count=()=>page.evaluate(()=>commands.filter(c=>c.startsWith('route|correct|')).length);
 await toggle.click();await page.waitForFunction(()=>!document.querySelector('[data-correction=radius]').disabled);
 assert.equal(await toggle.getAttribute('aria-pressed'),'true');
 await canvas.scrollIntoViewIfNeeded();await canvas.press('Home');await page.waitForTimeout(200);
 async function screen(x,y=0){const box=await canvas.boundingBox();const scale=Math.min(box.width/300,box.height/100,5);return {x:box.x+box.width/2+(x-100)*scale,y:box.y+box.height/2-y*scale,scale};}
 async function begin(x,y=0){const pos=await screen(x,y);await page.mouse.move(pos.x,pos.y);await page.mouse.down({button:'right'});return pos;}
 // Sparse line: insert the actual grab point, leave both distant ends fixed.
 const start=await begin(50);await page.mouse.move(start.x,start.y-20*start.scale,{steps:5});
 assert.equal(await count(),0);
 if(process.env.APIL_SCREENSHOT)await page.screenshot({path:process.env.APIL_SCREENSHOT});
 await page.mouse.up({button:'right'});await page.waitForFunction(()=>nativePoints.length===6);
 await page.waitForFunction(()=>!document.querySelector('[data-correction=radius]').disabled);
 const saved=await page.evaluate(()=>nativePoints);assert.equal(saved[0][1],0);assert.equal(saved[5][1],0);
 assert.ok(Math.abs(saved[2][0]-50)<.05&&Math.abs(saved[2][1]-20)<.05&&saved[2][2]===10);
 const packet=await page.evaluate(()=>commands.find(c=>c.startsWith('route|correct|')).split('|'));
 assert.equal(packet[8],'local');assert.equal(packet[10],'3');assert.equal(await count(),1);
 // Escape and lost capture cancel, click without movement and misses do not save.
 await begin(100);await page.mouse.move((await screen(100)).x+20,(await screen(100)).y-20);await page.keyboard.press('Escape');await page.mouse.up({button:'right'});
 assert.equal(await count(),1);
 await begin(100);await page.evaluate(()=>{const c=document.querySelector('#route-canvas');for(let id=1;id<=5;id++)if(c.hasPointerCapture(id))c.releasePointerCapture(id);});await page.mouse.up({button:'right'});assert.equal(await count(),1);
 await begin(100);await page.mouse.up({button:'right'});assert.equal(await count(),1);
 await begin(100,50);await page.mouse.up({button:'right'});assert.equal(await count(),1);
 // Failure rolls preview back and the next drag can succeed on the same route.
 await page.evaluate(()=>rejectNext=true);
 let pos=await begin(100);await page.mouse.move(pos.x+10,pos.y-10);await page.mouse.up({button:'right'});
 await page.waitForFunction(()=>document.querySelector('.route-overview-toolbar [role=status]').textContent==='Не удалось сохранить маршрут.');
 assert.deepEqual(await page.evaluate(()=>nativePoints),saved);
 pos=await begin(100);await page.mouse.move(pos.x+10,pos.y-10);await page.mouse.up({button:'right'});
 await page.waitForFunction(()=>nativeSerial===2&&!document.querySelector('[data-correction=radius]').disabled);
 assert.equal(await count(),3);
 // The same editing session must remain ready after every acknowledgment.
 // No extra preview request, mode toggle or page navigation is needed.
 for(let i=0;i<25;i++){
   const first=await page.evaluate(()=>nativePoints[0].slice());
   const previousCount=await count();
   const previousReply=await page.evaluate(()=>lastSaveReply);
   pos=await begin(first[0],first[1]);
   await page.mouse.move(pos.x+4,pos.y-3);await page.mouse.up({button:'right'});
   await page.waitForFunction(n=>nativeSerial===n&&!document.querySelector('[data-correction=radius]').disabled,3+i);
   assert.equal(await count(),previousCount+1);
   assert.equal(await toggle.getAttribute('aria-pressed'),'true');
   await page.evaluate(reply=>{emit({routeCorrection:reply});emit({speed:0,message:'Кадр карты обновлён.'});},previousReply);
   assert.equal(await page.evaluate(()=>commands.filter(c=>c.startsWith('route|correctionPreview|')).length),1);
 }
 assert.equal(await page.evaluate(()=>new Set(appliedTokens).size),27);
 assert.equal(await page.evaluate(()=>nativePoints.at(-1)[0]),200);
 assert.equal(await page.evaluate(()=>nativePoints.at(-1)[1]),0);
 await toggle.click();assert.equal(await toggle.getAttribute('aria-pressed'),'false');
 await page.evaluate(()=>emit({playing:true}));assert.equal(await toggle.isDisabled(),true);
 assert.deepEqual(errors,[]);
 console.log('PASS: 27 successful corrections in one session, no reload/toggle, stale acknowledgments, rollback/retry, local geometry, cancel and busy state');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exit(1)});
