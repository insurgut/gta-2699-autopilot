const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const path=require('node:path');
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.APIL_CHROME,headless:true});
 try{
  const page=await browser.newPage({viewport:{width:1360,height:1000}}),errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.addInitScript(()=>{
   window.commands=[];window.strokes=[];window.responseMode='pending';
   window.routes=[
    {id:'a',name:'Маршрут A',color:'#60aaff',points:[[0,0,10,1,0,0,0],[50,0,10,1,0,0,70],[100,0,10,1,0,0,70]]},
    {id:'b',name:'Маршрут B',color:'#f55a88',points:[[50,0,10,1,0,0,0],[100,0,10,1,0,0,0],[150,0,10,1,0,0,0]]}
   ];
   const stroke=CanvasRenderingContext2D.prototype.stroke;
   CanvasRenderingContext2D.prototype.stroke=function(...args){strokes.push({color:this.strokeStyle,width:this.lineWidth});return stroke.apply(this,args);};
   window.emit=p=>District.update(p);
   window.respond=(token,mode)=>{
    if(mode==='error'){emit({routeMapOverview:{token,error:'Не удалось загрузить список маршрутов.'}});return;}
    let data=routes.map(r=>({...r,points:r.points.map(p=>mode==='legacy'?p.slice(0,6):p.slice())}));
    if(mode==='invalid')data[0].points[0][6]='bad';
    emit({routeMapOverview:{token,routes:data}});
   };
   window.chrome.webview={addEventListener(){},postMessage(c){
    commands.push(c);const p=c.split('|');if(p[0]==='route'&&p[1]==='mapAll'&&responseMode!=='pending')setTimeout(()=>respond(p[2],responseMode),0);
   }};
  });
  await page.goto('file:///'+path.resolve(process.env.APIL_SOURCE,'ui/index.html').replaceAll('\\','/'));
  await page.waitForFunction(()=>window.District);
  await page.evaluate(()=>{emit({connected:true,selectedRoute:'a',routeColor:'#9b59ff',points:3,path:[[0,0,0,0,0,1],[50,0,0,0,0,1],[100,0,0,0,0,1]],routes:routes.map(r=>({...r,points:r.points.length}))});District.navigate('route');});
  const show=page.locator('[data-overview=show]'),edit=page.locator('[data-overview=edit]'),status=page.locator('.route-overview-toolbar [role=status]');
  const token=()=>page.evaluate(()=>commands.filter(c=>c.startsWith('route|mapAll|')).at(-1).split('|')[2]);
  async function selectedVisible(){assert.ok(await page.evaluate(()=>strokes.some(s=>s.color==='#9b59ff')),'selected route must remain visible during load/error');}
  await page.evaluate(()=>strokes=[]);await show.click();await selectedVisible();
  await page.evaluate(t=>respond(t,'error'),await token());await selectedVisible();assert.match(await status.textContent(),/Не удалось/);
  // Entering debug after failure must issue a fresh request, not use a stale catalog.
  await page.evaluate(()=>responseMode='native');const previous=await token();await edit.click();
  await page.waitForFunction(()=>document.querySelector('.route-overview-toolbar [role=status]').textContent.includes('Выбери A'));
  assert.notEqual(await token(),previous);
  assert.ok(await page.evaluate(()=>strokes.some(s=>s.color==='#60aaff')&&strokes.some(s=>s.color==='#f55a88')),'native 7-field routes are drawn');
  await page.locator('#route-canvas').screenshot({path:process.env.APIL_SCREENSHOT||'overview-schema.png'});
  await page.locator('[data-overview=cancel]').click();await show.click();
  await page.evaluate(()=>responseMode='legacy');await show.click();
  await page.waitForFunction(()=>document.querySelector('.route-overview-toolbar [role=status]').textContent.includes('Маршрутов на карте: 2'));
  await show.click();await page.evaluate(()=>responseMode='native');await show.click();
  await page.waitForFunction(()=>document.querySelector('.route-overview-toolbar [role=status]').textContent.includes('Маршрутов на карте: 2'));
  const current=await token();await page.evaluate(t=>{strokes=[];respond(t,'invalid');},current);
  assert.match(await status.textContent(),/Не удалось прочитать/);
  assert.ok(await page.evaluate(()=>strokes.some(s=>s.color==='#60aaff')),'last valid overview stays visible on malformed reply');
  await page.evaluate(t=>respond(String(Number(t)-1),'native'),current);
  assert.match(await status.textContent(),/Не удалось прочитать/,'stale response cannot replace the failure state');
  await edit.click();
  await page.waitForFunction(()=>document.querySelector('.route-overview-toolbar [role=status]').textContent.includes('Выбери A'));
  assert.deepEqual(errors,[]);
  console.log('PASS: real native 7-field schema, legacy 6-field schema, loading/error fallback, retained valid overview, stale replies and debug retry');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exit(1)});
