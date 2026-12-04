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
   window.commands=[];window.rulerLabels=[];
   const text=CanvasRenderingContext2D.prototype.fillText;
   CanvasRenderingContext2D.prototype.fillText=function(value,...args){rulerLabels.push(value);return text.call(this,value,...args);};
   window.chrome.webview={addEventListener(){},postMessage(c){commands.push(c);}};
  });
  await page.goto('file:///'+path.resolve(process.env.APIL_SOURCE,'ui/index.html').replaceAll('\\','/'));
  await page.waitForFunction(()=>window.District);
  await page.evaluate(()=>{District.update({connected:true,selectedRoute:'one',routeColor:'#60aaff',position:[40,0],heading:[1,0],vehicleHalfLength:2,points:3,path:[[0,0,0,0,0,0],[40,0,0,0,0,0],[80,0,0,0,0,0]],routes:[{id:'one',name:'Маршрут 1',color:'#60aaff',points:3}]});District.navigate('route');});
  const toggle=page.locator('[data-reverse=toggle]'),meters=page.locator('[data-reverse=meters]');
  await toggle.click();
  assert.equal(await page.evaluate(()=>commands.filter(c=>c.startsWith('reverse|preview|')).at(-1)),'reverse|preview|1|5');
  await page.evaluate(()=>{rulerLabels=[];testEditor.draw();});
  assert.ok(await page.evaluate(()=>['0 м','5 м','10 м','20 м'].every(x=>rulerLabels.includes(x))));
  await meters.fill('7.5');
  assert.equal(await page.evaluate(()=>commands.filter(c=>c.startsWith('reverse|preview|')).at(-1)),'reverse|preview|1|7.5');
  assert.equal(await page.evaluate(()=>commands.some(c=>c.startsWith('reverse|set|'))),false,'ruler updates must not save a route point');
  await page.evaluate(()=>{rulerLabels=[];testEditor.draw();});
  assert.ok(await page.evaluate(()=>rulerLabels.includes('7.5 м')));
  const before=await page.evaluate(()=>commands.filter(c=>c.startsWith('reverse|preview|')).length);
  await page.evaluate(()=>{for(let i=0;i<10;i++)District.update({position:[40+i*.01,0],speed:0});});
  assert.equal(await page.evaluate(()=>commands.filter(c=>c.startsWith('reverse|preview|')).length),before,'telemetry updates must not spam preview commands');
  await page.locator('#route-canvas').screenshot({path:process.env.APIL_SCREENSHOT||'reverse-ruler.png'});
  await toggle.click();
  assert.equal(await page.evaluate(()=>commands.filter(c=>c.startsWith('reverse|preview|')).at(-1)),'reverse|preview|0|7.5');
  await page.evaluate(()=>{rulerLabels=[];testEditor.draw();});
  assert.equal(await page.evaluate(()=>rulerLabels.includes('5 м')),false);
  await toggle.click();await page.evaluate(()=>District.navigate('settings'));
  assert.equal(await page.evaluate(()=>commands.filter(c=>c.startsWith('reverse|preview|')).at(-1)),'reverse|preview|0|7.5');
  await page.evaluate(()=>District.navigate('route'));await toggle.click();
  await page.evaluate(()=>District.update({playing:true}));
  assert.equal(await toggle.getAttribute('aria-pressed'),'false');
  assert.equal(await page.evaluate(()=>commands.filter(c=>c.startsWith('reverse|preview|')).at(-1)),'reverse|preview|0|7.5');
  assert.equal(await page.evaluate(()=>commands.some(c=>c==='action|103')),false);
  assert.deepEqual(errors,[]);
  console.log('PASS: ruler activation, 1/5 metre labels, selected distance, live preview without route writes, no telemetry spam, toggle/page/play cleanup and no driving command');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exit(1)});
