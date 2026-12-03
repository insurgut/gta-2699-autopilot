  // Saved route overview and up to eight sequential joins, committed together.
  let overviewVisible=false,overviewEditing=false,overviewFirst=null,chainDraft=null;
  let overviewRoutes=[],overviewToken=0,overviewLoading=false,overviewSignature='',overviewFitPending=false;
  const overviewBar=document.createElement('div');overviewBar.className='route-overview-toolbar';
  overviewBar.innerHTML='<button type="button" class="button button-small" data-overview="show" aria-pressed="false">Все маршруты</button><button type="button" class="button button-small" data-overview="edit" aria-pressed="false">Отладка маршрутов</button><button type="button" class="button button-small" data-overview="cancel" hidden>Отмена</button><span role="status" aria-live="polite"></span>';
  sentinel.before(overviewBar);
  const overviewButton=name=>overviewBar.querySelector('[data-overview="'+name+'"]');
  const overviewStatus=text=>{overviewBar.querySelector('[role="status"]').textContent=text;};
  const routeListSignature=()=>JSON.stringify(getState().routes.map(r=>[r.id,r.name,r.color,r.points]));
  const chainPanel=document.createElement('div');chainPanel.className='map-join-panel route-chain-panel';chainPanel.hidden=true;
  chainPanel.innerHTML='<strong>Последовательная склейка</strong><p data-chain="status" role="status"></p><div data-chain="pairs" class="route-chain-pairs"></div><div class="map-join-actions"><button type="button" class="button button-small" data-chain="continue">Продолжить склейку</button><button type="button" class="button button-small" data-chain="undo">Назад</button></div><button type="button" class="button button-primary button-small" data-chain="save">Сохранить маршрут</button>';
  stage.append(chainPanel);
  for(const name of ['pointerdown','pointermove','pointerup','click','dblclick','wheel'])chainPanel.addEventListener(name,e=>e.stopPropagation());
  const chainButton=name=>chainPanel.querySelector('[data-chain="'+name+'"]');
  const pairName=n=>String.fromCharCode(65+n*2)+'→'+String.fromCharCode(66+n*2);
  const busyOverview=()=>{const s=getState();return s.playing||s.recording||s.gpsDriving;};
  function syncOverview(){
      const saving=!!chainDraft?.saving;
      overviewButton('show').setAttribute('aria-pressed',String(overviewVisible));
      overviewButton('show').disabled=overviewEditing||saving||!!joinDraft?.saving;
      overviewButton('edit').setAttribute('aria-pressed',String(overviewEditing));
      overviewButton('edit').textContent=overviewEditing?'Выключить отладку и сохранить':'Отладка маршрутов';
      overviewButton('edit').disabled=busyOverview()||overviewLoading||saving||!!joinDraft?.saving||getState().routes.length<2;
      overviewButton('cancel').hidden=!overviewEditing;overviewButton('cancel').disabled=saving;
  }
  function clearRouteChain(){
      chainDraft=null;overviewFirst=null;chainPanel.hidden=true;
  }
  function renderRouteChain(message=''){
      const d=chainDraft;chainPanel.hidden=!d;
      if(!d){syncOverview();return;}
      const n=d.steps.length;
      const hint=d.saving?'Сохранение маршрута…':d.error||message||
          (d.phase==='entry'?`Выбери ${String.fromCharCode(66+n*2)}: вход на другом маршруте.`:
          n===8?'Готово 8 из 8 склеек. Сохрани маршрут.':
          `Готово ${n} из 8. Сохрани или выбери ${String.fromCharCode(65+n*2)} на продолжении выделенного пути.`);
      chainButton('status').textContent=hint;
      chainButton('pairs').textContent=d.steps.map((_,i)=>pairName(i)).join(' · ');
      chainButton('save').textContent=`Сохранить маршрут · склеек ${n}/8`;
      chainButton('save').disabled=!n||d.phase==='entry'||d.saving||busyOverview();
      chainButton('continue').disabled=!n||n>=8||d.phase==='entry'||d.saving||busyOverview();
      chainButton('continue').textContent=n>=8?'Лимит: 8 склеек':`Продолжить: ${pairName(n)}`;
      chainButton('undo').disabled=d.saving;
      overviewStatus(hint);syncOverview();
  }
  function requestOverview(fitView=false){
      overviewLoading=true;overviewRoutes=[];overviewSignature=routeListSignature();
      overviewFitPending=fitView;const token=String(++overviewToken);
      overviewStatus('Загрузка всех маршрутов…');syncOverview();send(['route','mapAll',token].join('|'));
      setTimeout(()=>{if(overviewLoading&&token===String(overviewToken)){
          overviewLoading=false;overviewStatus('Маршруты не загрузились. Выключи и включи показ снова.');syncOverview();
      }},10000);
  }
  function receiveAllRoutes(reply){
      if(reply.token!==String(overviewToken)||!overviewVisible)return;
      overviewLoading=false;
      if(reply.error){overviewStatus(reply.error);syncOverview();return;}
      if(!Array.isArray(reply.routes)||reply.routes.some(r=>typeof r.id!=='string'||!Array.isArray(r.points)||
          r.points.length<2||r.points.length>100000||r.points.some(p=>!Array.isArray(p)||p.length!==6||!p.every(Number.isFinite)))){
          overviewStatus('Не удалось прочитать маршруты.');syncOverview();return;
      }
      overviewRoutes=reply.routes;if(overviewFitPending)fitOverview();
      overviewStatus(overviewEditing?'Выбери A: точку выхода первого маршрута.':`Маршрутов на карте: ${overviewRoutes.length}`);
      syncOverview();draw();
  }
  function fitOverview(){
      if(!overviewRoutes.length)return;
      let minX=Infinity,maxX=-Infinity,minY=Infinity,maxY=-Infinity;
      for(const r of overviewRoutes)for(const p of r.points){minX=Math.min(minX,p[0]);maxX=Math.max(maxX,p[0]);minY=Math.min(minY,p[1]);maxY=Math.max(maxY,p[1]);}
      pendingFit=false;framedSection=null;
      view={x:(minX+maxX)/2,y:(minY+maxY)/2,scale:Math.min((width||700)/Math.max(100,maxX-minX+100),(height||440)/Math.max(100,maxY-minY+100),5)};
  }
  function cancelOverview(){
      if(chainDraft?.saving)return;
      clearRouteChain();overviewEditing=false;cancelMapJoin(false);syncOverview();
      overviewStatus('Склейка отменена. Исходные маршруты сохранены.');draw();
  }
  overviewButton('show').onclick=()=>{
      overviewVisible=!overviewVisible;
      if(overviewVisible)requestOverview(true);
      else {++overviewToken;overviewLoading=false;overviewRoutes=[];overviewStatus('');}
      syncOverview();draw();
  };
  overviewButton('edit').onclick=()=>{
      if(overviewEditing){
          if(!chainDraft){cancelOverview();return;}
          saveRouteChain();return;
      }
      cancelMapJoin(false);clearRouteChain();closeJoinPopups();overviewEditing=true;overviewVisible=true;
      dock.classList.add('is-joining');heldOpen=true;syncExpansion();
      if(!overviewRoutes.length||overviewSignature!==routeListSignature())requestOverview(true);
      else overviewStatus('Выбери A: точку выхода первого маршрута.');
      syncOverview();draw();
  };
  overviewButton('cancel').onclick=cancelOverview;
  function nearestOverviewPoint(routes,projectPoint,x,y,excludedId=null,entry=false,minIndex=1){
      let best=null,gap=20;
      for(const r of routes){
          if(r.id===excludedId)continue;
          const from=entry?0:minIndex,to=r.points.length-(entry?1:0);
          for(let i=from;i<to;++i){const p=projectPoint(r.points[i]),dist=Math.hypot(p[0]-x,p[1]-y);
              if(dist<gap){gap=dist;best={route:r,index:i};}}
      }
      return best;
  }
  // CHAIN_MATH_BEGIN
  function appendPreview(a,exit,b,entry){
      const reason=joinCheck(a,exit,b,entry);if(reason)return {error:reason};
      const points=a.slice(0,exit+1),same=joinDistance(a[exit],b[entry])<=.05;
      if(same){const seam=points[exit].slice();seam[4]+=b[entry][4];seam[5]+=b[entry][5];points[exit]=seam;}
      return {points:points.concat(b.slice(entry+(same?1:0))),seam:exit+(same?0:1)};
  }
  // CHAIN_MATH_END
  function pickOverviewPoint(x,y){
      if(overviewLoading||chainDraft?.saving)return false;
      let d=chainDraft;
      if(d&&d.steps.length>=8){renderRouteChain();return false;}
      if(!d||d.phase!=='entry'){
          const routes=d?[{id:d.tailId,points:d.points}]:overviewRoutes;
          const hit=nearestOverviewPoint(routes,project,x,y,null,false,d?d.minExit+1:1);
          if(!hit)return false;
          if(!d){d=chainDraft={firstId:hit.route.id,firstCount:hit.route.points.length,tailId:hit.route.id,
              points:hit.route.points,minExit:0,steps:[],history:[],marks:[],saving:false};}
          d.exit=hit.index;d.phase='entry';d.error='';overviewFirst=hit;
          renderRouteChain();draw();return true;
      }
      const hit=nearestOverviewPoint(overviewRoutes,project,x,y,d.tailId,true);
      if(!hit)return false;
      const result=appendPreview(d.points,d.exit,hit.route.points,hit.index);
      if(result.error){d.error=result.error;renderRouteChain();draw();return true;}
      d.history.push({points:d.points,tailId:d.tailId,minExit:d.minExit,marks:d.marks.slice()});
      d.marks=d.marks.concat([{a:d.points[d.exit],b:hit.route.points[hit.index]}]);
      d.steps.push({exit:d.exit,target:hit.route.id,entry:hit.index,count:hit.route.points.length});
      d.points=result.points;d.minExit=result.seam;d.tailId=hit.route.id;d.phase='ready';d.error='';overviewFirst=null;
      renderRouteChain();draw();return true;
  }
  chainButton('continue').onclick=()=>{if(chainDraft&&!chainDraft.saving&&chainDraft.steps.length<8){chainDraft.phase='exit';chainDraft.error='';renderRouteChain();draw();}};
  chainButton('undo').onclick=()=>{
      const d=chainDraft;if(!d||d.saving)return;
      if(d.phase==='entry'){d.phase='exit';d.error='';overviewFirst=null;if(!d.steps.length)clearRouteChain();}
      else if(d.steps.length){const previous=d.history.pop();d.steps.pop();Object.assign(d,previous);d.phase='exit';d.error='';}
      else clearRouteChain();
      renderRouteChain();draw();
  };
  function saveRouteChain(){
      const d=chainDraft;if(!d||d.saving||busyOverview())return;
      if(d.phase==='entry'){d.error='Заверши текущую пару или нажми «Назад», чтобы сохранить готовые склейки.';renderRouteChain();return;}
      if(!d.steps.length){cancelOverview();return;}
      d.saving=true;d.error='';d.token='chain-'+Date.now()+'-'+(++joinSerial);
      const command=['route','mergeChain',d.token,d.firstId,d.firstCount];
      for(const step of d.steps)command.push(step.exit,step.target,step.entry,step.count);
      renderRouteChain();send(command.join('|'));
      setTimeout(()=>{if(chainDraft===d&&d.saving){chainButton('status').textContent='Ожидаю подтверждение сохранения…';}},10000);
  }
  chainButton('save').onclick=saveRouteChain;
  function receiveRouteChain(reply){
      const d=chainDraft;if(!d||!d.saving||reply.token!==d.token)return;
      if(reply.error){d.saving=false;d.error=reply.error;renderRouteChain();return;}
      if(typeof reply.id!=='string'||!reply.id){d.saving=false;d.error='Не удалось подтвердить сохранение.';renderRouteChain();return;}
      clearRouteChain();overviewEditing=false;cancelMapJoin(false);requestOverview(false);draw();
  }
  function drawOverview(){
      const d=chainDraft;
      for(const r of overviewRoutes){
          const c=/^#[0-9a-f]{6}$/i.test(r.color)?r.color:'#aaa';
          strokeJoinPath(r.points,0,r.points.length-1,c,d?.steps.length ? .35 : .85,3,false,true);
          if(overviewEditing&&(!d||d.phase==='entry')){
              ctx.save();ctx.fillStyle=c;let previous=null;
              for(const point of r.points){const q=project(point);
                  if(q[0]<0||q[0]>width||q[1]<0||q[1]>height||previous&&Math.hypot(q[0]-previous[0],q[1]-previous[1])<10)continue;
                  ctx.beginPath();ctx.arc(q[0],q[1],2.5,0,Math.PI*2);ctx.fill();previous=q;}
              ctx.restore();
          }
          const pos=project(r.points[0]);ctx.save();ctx.font='12px sans-serif';ctx.lineWidth=3;ctx.strokeStyle='#202326';ctx.fillStyle=c;
          ctx.strokeText(r.name,pos[0]+8,pos[1]-8);ctx.fillText(r.name,pos[0]+8,pos[1]-8);ctx.restore();
      }
      if(!d)return;
      strokeJoinPath(d.points,0,d.points.length-1,'#63e6a0',1,5,false,true);
      for(let i=0;i<d.marks.length;++i){const m=d.marks[i];
          const p=project(m.a),q=project(m.b);
          if(Math.hypot(p[0]-q[0],p[1]-q[1])<18)drawJoinPoint(m.a,'#63e6a0',pairName(i));
          else {drawJoinPoint(m.a,'#60aaff',String.fromCharCode(65+i*2));drawJoinPoint(m.b,'#ffb54d',String.fromCharCode(66+i*2));}
      }
      if(d.phase==='entry')drawJoinPoint(d.points[d.exit],'#60aaff',String.fromCharCode(65+d.steps.length*2));
  }
  function updateOverview(){
      if(overviewEditing&&busyOverview()&&!chainDraft?.saving)cancelOverview();
      if(overviewVisible&&overviewSignature!==routeListSignature()&&!chainDraft?.saving){
          if(overviewEditing)cancelOverview();requestOverview(false);
      }
      syncOverview();
  }
