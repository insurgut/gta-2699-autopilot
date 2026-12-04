 let sectionEditSerial=0,pendingSectionEdit=null;
 function sectionBounds(){
     const from=Number($('section-from').value)-1,to=Number($('section-to').value)-1;
     return Number.isInteger(from)&&Number.isInteger(to)&&from>=0&&to>=from&&to<getState().path.length-1?{from,to}:null;
 }
 function receiveSectionEdit(reply){
     const request=pendingSectionEdit;
     if(!request||reply.token!==request.token||reply.id!==request.id)return;
     clearTimeout(request.timer);pendingSectionEdit=null;
     const s=getState();
     if(s.selectedRoute!==request.id)return;
     editor.disabled=s.playing||s.recording||!selection;
     if(reply.error){$('section-feedback').textContent=reply.error;return;}
     showSelection();
     $('section-feedback').textContent=request.reset?'Настройки участка удалены.':'Параметры участка сохранены.';
     if(overviewVisible)requestOverview(false);
     draw();
 }
 function apply(reset){
     const s=getState();
     if(pendingSectionEdit||!selection||s.playing||s.recording||!s.selectedRoute)return;
     const bounds=sectionBounds();
     if(!bounds){$('section-feedback').textContent='Укажи допустимые границы участка.';return;}
     const raw=$('section-speed').value.trim(),kmh=reset?0:Number(raw);
     const obstacle=$('section-obstacles').value,ignore=obstacle==='mixed'?'keep':obstacle;
     if(!reset&&(!raw||!Number.isFinite(kmh)||kmh<0||kmh>3600||!['0','1','keep'].includes(ignore))){
         $('section-feedback').textContent='Укажи скорость от 0 до 3600 км/ч.';return;
     }
     selection=bounds;
     const token='section-'+Date.now()+'-'+(++sectionEditSerial);
     pendingSectionEdit={token,id:s.selectedRoute,reset};
     pendingSectionEdit.timer=setTimeout(()=>{
         if(pendingSectionEdit?.token!==token)return;
         pendingSectionEdit=null;editor.disabled=getState().playing||getState().recording||!selection;
         $('section-feedback').textContent='Нет подтверждения сохранения. Повтори попытку.';
     },10000);
     editor.disabled=true;
     $('section-feedback').textContent=reset?'Удаление настроек...':'Сохранение...';
     send(reset?`section|reset|${s.selectedRoute}|${bounds.from}|${bounds.to}|${s.path.length}|${token}`:
         `section|save|${s.selectedRoute}|${bounds.from}|${bounds.to}|${kmh}|${ignore}|${s.path.length}|${token}`);
 }
