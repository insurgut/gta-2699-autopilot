  let correctionEnabled=false,correctionData=null,correctionDrag=null,correctionSaving=false,correctionLoading=false,correctionSerial=0;
  const correctionButton=document.createElement('button');correctionButton.type='button';correctionButton.className='button button-small';
  correctionButton.dataset.correction='toggle';correctionButton.textContent='Корректировка маршрута';correctionButton.setAttribute('aria-pressed','false');
  const correctionRadius=document.createElement('select');correctionRadius.dataset.correction='radius';correctionRadius.setAttribute('aria-label','Длина влияния правки в каждую сторону');
  correctionRadius.innerHTML='<option value="25">Участок: ±25 м</option><option value="50" selected>Участок: ±50 м</option><option value="100">Участок: ±100 м</option>';
  overviewBar.insertBefore(correctionButton,overviewBar.querySelector('[role=status]'));
  overviewBar.insertBefore(correctionRadius,overviewBar.querySelector('[role=status]'));
  function syncCorrection(){
      const s=getState(),busy=s.playing||s.recording||s.gpsDriving;
      correctionButton.setAttribute('aria-pressed',String(correctionEnabled));
      correctionButton.disabled=busy||!s.selectedRoute||correctionSaving||!!chainDraft?.saving||!!joinDraft?.saving;
      correctionRadius.hidden=!correctionEnabled;
      correctionRadius.disabled=correctionLoading||correctionSaving||!!correctionDrag;
      canvas.classList.toggle('route-correction-active',correctionEnabled);
      canvas.classList.toggle('route-correction-dragging',!!correctionDrag);
      if(correctionEnabled){overviewButton('show').disabled=true;overviewButton('edit').disabled=true;}
  }
  function abortCorrectionDrag(){
      const d=correctionDrag;correctionDrag=null;
      if(d&&canvas.hasPointerCapture(d.pointerId))canvas.releasePointerCapture(d.pointerId);
      syncCorrection();draw();
  }
  function stopCorrection(){
      if(correctionSaving)return false;
      correctionEnabled=false;correctionLoading=false;correctionData=null;++correctionSerial;
      dock.classList.remove('is-correcting');syncExpansion();
      abortCorrectionDrag();syncOverview();syncCorrection();return true;
  }
  function requestCorrection(){
      correctionLoading=true;correctionData=null;
      const id=getState().selectedRoute,token='correction-'+Date.now()+'-'+(++correctionSerial);
      correctionData={id,token,points:null};overviewStatus('Загрузка маршрута для корректировки…');syncCorrection();
      send(['route','correctionPreview',id,token].join('|'));
      setTimeout(()=>{if(correctionEnabled&&correctionData?.token===token&&correctionLoading){
          correctionLoading=false;overviewStatus('Не удалось загрузить маршрут. Выключи и включи корректировку снова.');syncCorrection();
      }},10000);
  }
  correctionButton.onclick=()=>{
      if(correctionEnabled){if(stopCorrection())overviewStatus('Корректировка выключена.');return;}
      if(busyOverview()||chainDraft?.saving||joinDraft?.saving||!getState().selectedRoute)return;
      cancelOverview();closeJoinPopups();overviewVisible=false;++overviewToken;overviewLoading=false;
      correctionEnabled=true;heldOpen=true;dock.classList.add('is-correcting');syncExpansion();requestCorrection();draw();
  };
  function receiveCorrection(reply){
      if(!correctionEnabled||reply.token!==correctionData?.token)return;
      correctionLoading=false;
      if(reply.error){
          if(correctionData.pendingOriginal)correctionData.points=correctionData.pendingOriginal;
          delete correctionData.pendingOriginal;
          correctionSaving=false;correctionDrag=null;overviewStatus(reply.error);syncCorrection();draw();return;
      }
      if(!Array.isArray(reply.points)||reply.points.length<2||reply.points.length>100000||
          reply.points.some(p=>!Array.isArray(p)||p.length!==6||!p.every(Number.isFinite))){
          correctionSaving=false;overviewStatus('Не удалось прочитать геометрию маршрута.');syncCorrection();return;
      }
      correctionData.points=reply.points;
      if(reply.kind==='saved'){
          correctionSaving=false;overviewStatus('Корректировка сохранена. Можно переместить маршрут ещё раз.');
          requestCorrection();
      }else overviewStatus('Зажми правую кнопку на линии, перемести её и отпусти для сохранения. Esc отменяет перетаскивание.');
      syncCorrection();draw();
  }
  // CORRECTION_MATH_BEGIN
  const correctionArcWeight=(arc,center,radius)=>{const w=Math.max(0,1-Math.abs(arc-center)/radius);return w*w*(3-2*w);};
  function correctionPreview(points,edge,t,dx,dy,whole,radius){
      const arcs=[0];for(let i=1;i<points.length;i++)arcs.push(arcs[i-1]+Math.hypot(points[i][0]-points[i-1][0],points[i][1]-points[i-1][1],points[i][2]-points[i-1][2]));
      const center=arcs[edge]+(arcs[edge+1]-arcs[edge])*t,result=[],samples=[];
      for(let i=0;i<points.length;i++){
          result.push(points[i].slice());samples.push(arcs[i]);
          if(whole||i+1>=points.length||arcs[i+1]-arcs[i]<.0001)continue;
          for(const offset of [-radius,-radius*.5,0,radius*.5,radius]){
              const arc=center+offset;if(arc<=arcs[i]+.0001||arc>=arcs[i+1]-.0001)continue;
              const f=(arc-arcs[i])/(arcs[i+1]-arcs[i]),p=points[i+1].slice();
              for(let k=0;k<3;k++)p[k]=points[i][k]+(p[k]-points[i][k])*f;
              result.push(p);samples.push(arc);
          }
      }
      for(let i=0;i<result.length;i++){
          const weight=whole?1:correctionArcWeight(samples[i],center,radius);
          result[i][0]+=dx*weight;result[i][1]+=dy*weight;
      }
      return result;
  }
  function nearestCorrection(points,projectPoint,x,y){
      let best=null,gap=20;
      for(let i=0;i+1<points.length;i++){
          const a=projectPoint(points[i]),b=projectPoint(points[i+1]),dx=b[0]-a[0],dy=b[1]-a[1],n=dx*dx+dy*dy;
          const t=n?Math.max(0,Math.min(1,((x-a[0])*dx+(y-a[1])*dy)/n)):0;
          const d=Math.hypot(x-a[0]-t*dx,y-a[1]-t*dy);
          if(d<gap){gap=d;best={edge:i,t};}
      }
      return best;
  }
  // CORRECTION_MATH_END
  function drawCorrection(){
      const points=correctionDrag?.preview||correctionData?.points;if(!points)return;
      strokeJoinPath(points,0,points.length-1,getState().routeColor||'#63e6a0',1,4,false,true);
      if(correctionDrag){const d=correctionDrag,a=d.points[d.edge],b=d.points[d.edge+1];
          drawJoinPoint([a[0]+(b[0]-a[0])*d.t+d.dx,a[1]+(b[1]-a[1])*d.t+d.dy], '#fff','Отпусти ПКМ — сохранить');}
  }
  stage.addEventListener('contextmenu',e=>{if(correctionEnabled)e.preventDefault();});
  stage.addEventListener('pointerdown',e=>{
      if(!correctionEnabled||e.target!==canvas)return;
      if(e.button!==2){if(e.button===0&&!e.shiftKey){e.preventDefault();e.stopImmediatePropagation();}return;}
      e.preventDefault();e.stopImmediatePropagation();
      if(correctionLoading||correctionSaving||busyOverview()||!correctionData?.points)return;
      const [x,y]=position(e),hit=nearestCorrection(correctionData.points,project,x,y);
      if(!hit){overviewStatus('Захвати линию маршрута правой кнопкой мыши.');return;}
      closeJoinPopups();const points=correctionData.points;
      correctionDrag={...hit,points,x,y,scale:view.scale,pointerId:e.pointerId,dx:0,dy:0,whole:false,radius:Number(correctionRadius.value),preview:points};
      canvas.setPointerCapture(e.pointerId);canvas.focus({preventScroll:true});syncCorrection();draw();
  },true);
  function moveCorrection(e){
      const d=correctionDrag;if(!d||e.pointerId!==d.pointerId)return;
      const [x,y]=position(e);d.dx=(x-d.x)/d.scale;d.dy=-(y-d.y)/d.scale;
      d.preview=correctionPreview(d.points,d.edge,d.t,d.dx,d.dy,d.whole,d.radius);draw();
  }
  stage.addEventListener('pointermove',e=>{if(correctionDrag){e.preventDefault();e.stopImmediatePropagation();moveCorrection(e);}},true);
  stage.addEventListener('pointerup',e=>{
      const d=correctionDrag;if(!d||e.pointerId!==d.pointerId||e.button!==2)return;
      e.preventDefault();e.stopImmediatePropagation();moveCorrection(e);correctionDrag=null;
      if(canvas.hasPointerCapture(e.pointerId))canvas.releasePointerCapture(e.pointerId);
      if(Math.hypot(d.dx,d.dy)*d.scale<2){overviewStatus('Маршрут не перемещён.');syncCorrection();draw();return;}
      if(busyOverview()||getState().selectedRoute!==correctionData?.id){abortCorrectionDrag();return;}
      correctionSaving=true;correctionData.pendingOriginal=d.points;correctionData.points=d.preview;overviewStatus('Сохранение корректировки…');syncCorrection();draw();
      send(['route','correct',correctionData.id,correctionData.token,d.edge,d.t,d.dx,d.dy,d.whole?'whole':'local',d.radius,d.points.length].join('|'));
  },true);
  stage.addEventListener('pointercancel',()=>{if(correctionDrag){abortCorrectionDrag();overviewStatus('Перетаскивание отменено.');}},true);
  canvas.addEventListener('lostpointercapture',()=>{if(correctionDrag){abortCorrectionDrag();overviewStatus('Перетаскивание отменено.');}});
  canvas.addEventListener('wheel',e=>{if(correctionDrag){e.preventDefault();e.stopImmediatePropagation();}},{capture:true,passive:false});
  canvas.addEventListener('keydown',e=>{
      if(correctionDrag&&(e.key==='Home'||e.key.startsWith('Arrow')||['+','=','-'].includes(e.key))){e.preventDefault();e.stopImmediatePropagation();}
  },true);
  document.addEventListener('keydown',e=>{if(e.key==='Escape'&&correctionDrag){e.preventDefault();e.stopImmediatePropagation();abortCorrectionDrag();overviewStatus('Перетаскивание отменено.');}},true);
  window.addEventListener('blur',()=>{if(correctionDrag)abortCorrectionDrag();});
  window.addEventListener('resize',()=>{if(correctionDrag)abortCorrectionDrag();});
  function updateCorrection(){
      if(correctionEnabled&&!correctionSaving&&(busyOverview()||getState().selectedRoute!==correctionData?.id))stopCorrection();
      syncCorrection();
  }
