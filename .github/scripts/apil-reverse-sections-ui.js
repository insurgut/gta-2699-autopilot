  let reverseSectionsEnabled=false,reverseSectionPending=null,reverseSectionSerial=0,reverseSectionRoute='';
  const reverseSectionsToggle=document.createElement('button');reverseSectionsToggle.type='button';
  reverseSectionsToggle.className='button button-small';reverseSectionsToggle.dataset.reverseSection='toggle';
  reverseSectionsToggle.textContent='Задний ход';reverseSectionsToggle.setAttribute('aria-pressed','false');
  const reverseSectionsForward=document.createElement('button');reverseSectionsForward.type='button';
  reverseSectionsForward.className='button button-small';reverseSectionsForward.dataset.reverseSection='forward';
  reverseSectionsForward.textContent='Вернуть участок вперёд';reverseSectionsForward.hidden=true;
  overviewBar.insertBefore(reverseSectionsToggle,overviewBar.querySelector('[role=status]'));
  overviewBar.insertBefore(reverseSectionsForward,overviewBar.querySelector('[role=status]'));
  function syncReverseSections(){
      const s=getState(),busy=busyOverview();
      reverseSectionsToggle.disabled=busy||!s.selectedRoute||Boolean(chainDraft)||Boolean(joinDraft)||correctionSaving||Boolean(pendingSectionEdit);
      reverseSectionsToggle.setAttribute('aria-pressed',String(reverseSectionsEnabled));
      reverseSectionsForward.hidden=!reverseSectionsEnabled;
      reverseSectionsForward.disabled=busy||!selection||Boolean(reverseSectionPending);
      canvas.classList.toggle('route-reverse-sections-active',reverseSectionsEnabled);
      if(reverseSectionsEnabled){overviewButton('show').disabled=true;overviewButton('edit').disabled=true;correctionButton.disabled=true;}
  }
  function stopReverseSections(){
      reverseSectionsEnabled=false;
      if(drag?.reverseSection){drag=null;}
      syncOverview();syncCorrection();syncReverseSections();draw();
  }
  function saveReverseSection(direction){
      const s=getState();
      if(!reverseSectionsEnabled||!selection||reverseSectionPending||busyOverview()||!s.selectedRoute)return;
      const token='reverse-section-'+Date.now()+'-'+(++reverseSectionSerial);
      reverseSectionPending={token,id:s.selectedRoute,from:selection.from,to:selection.to,direction};
      reverseSectionPending.timer=setTimeout(()=>{
          if(reverseSectionPending?.token!==token)return;
          reverseSectionPending=null;overviewStatus('Нет подтверждения записи. Выдели участок ещё раз.');syncReverseSections();
      },10000);
      overviewStatus('Сохранение направления участка…');syncReverseSections();
      send(['reverseSection','save',s.selectedRoute,selection.from,selection.to,direction,s.path.length,token].join('|'));
  }
  function receiveReverseSection(reply){
      const request=reverseSectionPending;
      if(!request||request.token!==reply.token||request.id!==reply.id)return;
      clearTimeout(request.timer);reverseSectionPending=null;
      if(getState().selectedRoute!==reply.id)return;
      overviewStatus(reply.error||('Участок '+(request.from+1)+'–'+(request.to+1)+': '+(request.direction<0?'задний ход сохранён.':'передний ход восстановлен.')));
      syncReverseSections();draw();
  }
  reverseSectionsToggle.onclick=()=>{
      if(reverseSectionsEnabled){stopReverseSections();selection=hoverSection=null;overviewStatus('Разметка заднего хода выключена. Участки сохранены.');draw();return;}
      if(busyOverview()||!getState().selectedRoute||chainDraft||joinDraft||correctionSaving)return;
      if(correctionEnabled&&!stopCorrection())return;
      overviewVisible=overviewEditing=false;overviewRoutes=[];
      popup.hidden=true;selection=hoverSection=null;
      reverseSectionsEnabled=true;heldOpen=true;syncExpansion();syncOverview();syncReverseSections();
      overviewStatus('Зажми ЛКМ на линии и протяни по нужному участку. Отпусти ЛКМ для сохранения.');draw();
  };
  reverseSectionsForward.onclick=()=>saveReverseSection(1);
  function updateReverseSections(){
      const id=getState().selectedRoute;
      if(id!==reverseSectionRoute){
          reverseSectionRoute=id;reverseSectionsEnabled=false;
          if(reverseSectionPending){clearTimeout(reverseSectionPending.timer);reverseSectionPending=null;}
      }
      if(busyOverview())reverseSectionsEnabled=false;
      syncReverseSections();
  }
  function drawReverseSectionLabels(){
      const p=getState().path;
      for(let i=1;i<p.length;){
          if(p[i][5]!==-1){++i;continue;}
          let j=i;while(j+1<p.length&&p[j+1][5]===-1)++j;
          const middle=Math.floor((i+j)/2),a=screen[middle-1],b=screen[middle];
          const x=(a[0]+b[0])/2,y=(a[1]+b[1])/2;
          ctx.save();ctx.font='bold 12px sans-serif';ctx.lineWidth=4;ctx.strokeStyle='#151b22';ctx.fillStyle='#ffcb75';
          ctx.strokeText('R',x+5,y-7);ctx.fillText('R',x+5,y-7);ctx.restore();i=j+1;
      }
  }
