  let reverseEnabled=false,reverseTarget=null,reversePending=null,reverseSerial=0,reverseRoute='';
  const reverseToggle=document.createElement('button');reverseToggle.type='button';
  reverseToggle.className='button button-small';reverseToggle.dataset.reverse='toggle';
  reverseToggle.textContent='Отъезд назад';reverseToggle.setAttribute('aria-pressed','false');
  const reverseControls=document.createElement('span');reverseControls.className='reverse-maneuver-controls';reverseControls.hidden=true;
  reverseControls.innerHTML='<label>Назад, м <input data-reverse="meters" aria-label="Расстояние отъезда назад, метры" type="number" min="1" max="100" step="0.5" value="5"></label><button type="button" class="button button-small" data-reverse="remove" hidden>Удалить точку</button>';
  overviewBar.insertBefore(reverseToggle,overviewBar.querySelector('[role=status]'));
  overviewBar.insertBefore(reverseControls,overviewBar.querySelector('[role=status]'));
  const reverseMetersInput=reverseControls.querySelector('[data-reverse=meters]');
  const reverseRemove=reverseControls.querySelector('[data-reverse=remove]');
  function syncReverse(){
      const s=getState(),busy=s.playing||s.recording||s.gpsDriving;
      reverseToggle.disabled=busy||!s.selectedRoute||!!chainDraft||!!joinDraft||correctionSaving||Boolean(pendingSectionEdit);
      reverseToggle.setAttribute('aria-pressed',String(reverseEnabled));
      reverseControls.hidden=!reverseEnabled;
      reverseMetersInput.disabled=Boolean(reversePending)||busy;
      reverseRemove.hidden=!reverseTarget;
      reverseRemove.disabled=Boolean(reversePending)||busy;
      canvas.classList.toggle('route-reverse-active',reverseEnabled);
      if(reverseEnabled){overviewButton('show').disabled=true;overviewButton('edit').disabled=true;correctionButton.disabled=true;}
  }
  function reverseDistance(){
      const meters=Number(reverseMetersInput.value);
      if(!reverseMetersInput.value.trim()||!Number.isFinite(meters)||meters<1||meters>100){
          overviewStatus('Укажи расстояние от 1 до 100 метров.');return null;
      }
      return meters;
  }
  function saveReverse(meters){
      const s=getState(),target=reverseTarget;
      if(!target||reversePending||busyOverview()||target.id!==s.selectedRoute)return;
      const token='reverse-'+Date.now()+'-'+(++reverseSerial);
      reversePending={token,id:s.selectedRoute,meters,target};
      reversePending.timer=setTimeout(()=>{
          if(reversePending?.token!==token)return;
          reversePending=null;overviewStatus('Нет подтверждения записи манёвра. Повтори выбор точки.');syncReverse();
      },10000);
      overviewStatus(meters?'Сохранение отъезда назад…':'Удаление манёвра…');syncReverse();
      send(['reverse','set',s.selectedRoute,target.edge,target.t,meters,s.path.length,token].join('|'));
  }
  function receiveReverseManeuver(reply){
      const request=reversePending;
      if(!request||request.token!==reply.token||request.id!==reply.id)return;
      clearTimeout(request.timer);reversePending=null;
      const s=getState();if(s.selectedRoute!==reply.id)return;
      if(reply.error){overviewStatus(reply.error);syncReverse();return;}
      if(request.meters>0&&Number.isInteger(reply.point)&&reply.point>=0&&reply.point<s.path.length){
          reverseTarget={id:reply.id,edge:Math.min(reply.point,s.path.length-2),t:reply.point===s.path.length-1?1:0,meters:request.meters};
          overviewStatus('Отъезд на '+request.meters+' м сохранён. Выключи кнопку, когда закончишь разметку.');
      }else{reverseTarget=null;overviewStatus('Отъезд назад удалён.');}
      syncReverse();draw();
  }
  function pickReversePoint(x,y){
      if(reversePending)return true;
      const s=getState(),meters=reverseDistance();if(meters===null)return true;
      for(let i=0;i<s.path.length;i++){
          if(!(s.path[i][5]>0))continue;
          const q=project(s.path[i]);if(Math.hypot(x-q[0],y-q[1])>13)continue;
          reverseTarget={id:s.selectedRoute,edge:Math.min(i,s.path.length-2),t:i===s.path.length-1?1:0,meters:s.path[i][5]};
          reverseMetersInput.value=s.path[i][5];
          overviewStatus('Точка выбрана. Измени метры или удали манёвр.');syncReverse();draw();return true;
      }
      const edge=nearest(x,y);if(edge<0){overviewStatus('Нажми рядом с линией маршрута.');return true;}
      const a=screen[edge],b=screen[edge+1],dx=b[0]-a[0],dy=b[1]-a[1],n=dx*dx+dy*dy;
      const t=n?Math.max(0,Math.min(1,((x-a[0])*dx+(y-a[1])*dy)/n)):0;
      reverseTarget={id:s.selectedRoute,edge,t,meters};saveReverse(meters);return true;
  }
  reverseToggle.onclick=()=>{
      if(reverseEnabled){
          const meters=reverseDistance();
          if(meters===null)return;
          if(reverseTarget&&!reversePending&&Math.abs(meters-reverseTarget.meters)>.001)saveReverse(meters);
          reverseEnabled=false;syncOverview();syncCorrection();syncReverse();
          if(!reversePending)overviewStatus('Разметка выключена. Сохранённые манёвры выполнятся при проезде маршрута.');
          draw();return;
      }
      if(busyOverview()||!getState().selectedRoute||chainDraft||joinDraft||correctionSaving)return;
      if(correctionEnabled&&!stopCorrection())return;
      overviewVisible=false;overviewEditing=false;overviewRoutes=[];
      selection=hoverSection=null;popup.hidden=true;
      reverseEnabled=true;heldOpen=true;syncExpansion();syncOverview();syncReverse();
      overviewStatus('Укажи метры и нажми точку на маршруте. Затем выключи «Отъезд назад».');draw();
  };
  reverseMetersInput.addEventListener('change',()=>{
      const meters=reverseDistance();if(meters!==null&&reverseTarget&&!reversePending&&Math.abs(meters-reverseTarget.meters)>.001)saveReverse(meters);
  });
  reverseRemove.onclick=()=>saveReverse(0);
  function updateReverse(){
      const s=getState();
      if(s.selectedRoute!==reverseRoute){
          reverseRoute=s.selectedRoute;reverseEnabled=false;reverseTarget=null;
          if(reversePending){clearTimeout(reversePending.timer);reversePending=null;}
      }
      if(busyOverview())reverseEnabled=false;
      syncReverse();
  }
  function drawReverseMarkers(){
      for(const p of getState().path)if(p[5]>0)drawJoinPoint(p,'#ffb54d','↶ '+p[5]+' м');
  }
