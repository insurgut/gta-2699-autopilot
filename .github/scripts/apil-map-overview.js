  // Saved route overview and mouse-driven joining share the existing map camera.
  let overviewVisible=false,overviewEditing=false,overviewFirst=null;
  let overviewRoutes=[],overviewToken=0,overviewLoading=false,overviewSignature='';
  const overviewBar=document.createElement('div');
  overviewBar.className='route-overview-toolbar';
  overviewBar.innerHTML='<button type="button" class="button button-small" data-overview="show" aria-pressed="false">Все маршруты</button><button type="button" class="button button-small" data-overview="edit" aria-pressed="false">Отладка маршрутов</button><button type="button" class="button button-small" data-overview="cancel" hidden>Отмена</button><span role="status" aria-live="polite"></span>';
  sentinel.before(overviewBar);
  const overviewButton=name=>overviewBar.querySelector('[data-overview="'+name+'"]');
  const overviewStatus=text=>{overviewBar.querySelector('[role="status"]').textContent=text;};
  const routeListSignature=()=>JSON.stringify(getState().routes.map(r=>[r.id,r.name,r.color,r.points]));
  function syncOverview(){
      const s=getState(),busy=s.playing||s.recording||s.gpsDriving;
      overviewButton('show').setAttribute('aria-pressed',String(overviewVisible));
      overviewButton('show').disabled=overviewEditing||!!joinDraft?.saving;
      overviewButton('edit').setAttribute('aria-pressed',String(overviewEditing));
      overviewButton('edit').textContent=overviewEditing?'Выключить отладку и сохранить':'Отладка маршрутов';
      overviewButton('edit').disabled=busy||overviewLoading||!!joinDraft?.saving||s.routes.length<2;
      overviewButton('cancel').hidden=!overviewEditing;
      overviewButton('cancel').disabled=!!joinDraft?.saving;
  }
  function requestOverview(fitView=false){
      overviewLoading=true;overviewRoutes=[];overviewSignature=routeListSignature();
      const token=String(++overviewToken);
      overviewStatus('Загрузка всех маршрутов…');syncOverview();
      send(['route','mapAll',token].join('|'));
      overviewFitPending=fitView;
      setTimeout(()=>{
          if(overviewLoading&&token===String(overviewToken)){
              overviewLoading=false;
              overviewStatus('Маршруты не загрузились. Выключи и включи показ снова.');syncOverview();
          }
      },10000);
  }
  let overviewFitPending=false;
  function receiveAllRoutes(reply){
      if(reply.token!==String(overviewToken)||!overviewVisible)return;
      overviewLoading=false;
      if(reply.error){overviewStatus(reply.error);syncOverview();return;}
      if(!Array.isArray(reply.routes)||reply.routes.some(r=>typeof r.id!=='string'||
          !Array.isArray(r.points)||r.points.length<2||r.points.length>100000||
          r.points.some(p=>!Array.isArray(p)||p.length!==6||!p.every(Number.isFinite)))){
          overviewStatus('Не удалось прочитать маршруты.');syncOverview();return;
      }
      overviewRoutes=reply.routes;
      if(overviewFitPending)fitOverview();
      overviewStatus(overviewEditing?'Нажми точку выхода первого маршрута, затем точку входа второго.':`Маршрутов на карте: ${overviewRoutes.length}`);
      syncOverview();draw();
  }
  function fitOverview(){
      if(!overviewRoutes.length)return;
      let minX=Infinity,maxX=-Infinity,minY=Infinity,maxY=-Infinity;
      for(const r of overviewRoutes)for(const p of r.points){
          minX=Math.min(minX,p[0]);maxX=Math.max(maxX,p[0]);
          minY=Math.min(minY,p[1]);maxY=Math.max(maxY,p[1]);
      }
      pendingFit=false;framedSection=null;
      view={x:(minX+maxX)/2,y:(minY+maxY)/2,scale:Math.min(
          (width||700)/Math.max(100,maxX-minX+100),(height||440)/Math.max(100,maxY-minY+100),5)};
  }
  function cancelOverview(){
      if(joinDraft?.saving)return;
      overviewEditing=false;overviewFirst=null;
      cancelMapJoin(false);syncOverview();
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
          if(!overviewFirst&&!joinDraft){cancelOverview();overviewStatus('Склейка не выбрана.');return;}
          if(!joinDraft){overviewStatus('Выбери точку входа на втором маршруте или нажми «Отмена».');return;}
          const d=joinDraft,reason=joinCheck(d.a,d.exit,d.b,d.entry);
          if(reason){overviewStatus(reason);return;}
          joinButton('save').onclick();syncOverview();return;
      }
      cancelMapJoin(false);closeJoinPopups();overviewEditing=true;overviewFirst=null;
      dock.classList.add('is-joining');heldOpen=true;syncExpansion();
      overviewVisible=true;
      if(!overviewRoutes.length||overviewSignature!==routeListSignature())requestOverview(true);
      else overviewStatus('Нажми точку выхода первого маршрута, затем точку входа второго.');
      syncOverview();draw();
  };
  overviewButton('cancel').onclick=cancelOverview;
  // OVERVIEW_PICK_BEGIN
  function nearestOverviewPoint(routes,projectPoint,x,y,excludedId=null,entry=false){
      let best=null,gap=20;
      for(const r of routes){
          if(r.id===excludedId)continue;
          const from=entry?0:1,to=r.points.length-(entry?1:0);
          for(let i=from;i<to;++i){
              const p=projectPoint(r.points[i]),d=Math.hypot(p[0]-x,p[1]-y);
              if(d<gap){gap=d;best={route:r,index:i};}
          }
      }
      return best;
  }
  // OVERVIEW_PICK_END
  function pickOverviewPoint(x,y){
      if(overviewLoading||joinDraft?.saving)return false;
      const first=overviewFirst;
      const hit=nearestOverviewPoint(overviewRoutes,project,x,y,first?.route.id,!!first);
      if(!hit)return false;
      if(!first){
          overviewFirst=hit;
          overviewStatus(`Выход: ${hit.route.name}, точка ${hit.index+1}. Нажми точку входа другого маршрута.`);
      }else{
          const a=first.route,b=hit.route;
          joinDraft={first:a.id,second:b.id,token:String(++joinSerial),nameA:a.name,nameB:b.name,
              a:a.points,b:b.points,exit:first.index,entry:hit.index,phase:'entry',saving:false,status:'',fromOverview:true};
          joinPanel.hidden=false;renderJoinPanel();
          overviewStatus(joinCheck(a.points,first.index,b.points,hit.index)||'Стык выбран. Выключи отладку, чтобы сохранить новый маршрут.');
      }
      draw();return true;
  }
  function drawOverview(){
      for(const r of overviewRoutes){
          const active=overviewFirst?.route.id===r.id;
          const c=/^#[0-9a-f]{6}$/i.test(r.color)?r.color:'#aaa';
          strokeJoinPath(r.points,0,r.points.length-1,c,joinDraft?.fromOverview ? .35 : .9,active?5:3,false,true);
          if(overviewEditing&&!joinDraft){
              ctx.save();ctx.fillStyle=c;
              let previous=null;
              for(const point of r.points){
                  const q=project(point);
                  if(q[0]<0||q[0]>width||q[1]<0||q[1]>height)continue;
                  if(previous&&Math.hypot(q[0]-previous[0],q[1]-previous[1])<10)continue;
                  ctx.beginPath();ctx.arc(q[0],q[1],2.5,0,Math.PI*2);ctx.fill();previous=q;
              }
              ctx.restore();
          }
          const p=r.points[0],pos=project(p);
          ctx.save();ctx.font='12px sans-serif';ctx.lineWidth=3;ctx.strokeStyle='#202326';ctx.fillStyle=c;
          ctx.strokeText(r.name,pos[0]+8,pos[1]-8);ctx.fillText(r.name,pos[0]+8,pos[1]-8);ctx.restore();
      }
      if(overviewFirst&&!joinDraft)drawJoinPoint(overviewFirst.route.points[overviewFirst.index],'#60aaff','A');
  }
  function updateOverview(){
      const s=getState();
      if(overviewEditing&&(s.playing||s.recording||s.gpsDriving))cancelOverview();
      if(overviewVisible&&overviewSignature!==routeListSignature()){
          if(overviewEditing&&!joinDraft?.saving)cancelOverview();
          requestOverview(false);
      }
      syncOverview();
  }
