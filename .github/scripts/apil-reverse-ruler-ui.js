  let reversePreviewSignature='';
  function syncReversePreview(){
      const s=getState(),active=reverseEnabled&&!busyOverview()&&Boolean(s.connected);
      const raw=Number(reverseMetersInput.value),meters=Number.isFinite(raw)&&raw>=1&&raw<=100?raw:5;
      const signature=String(active)+'|'+meters+'|'+s.selectedRoute;
      if(signature!==reversePreviewSignature){
          reversePreviewSignature=signature;send(['reverse','preview',active?'1':'0',meters].join('|'));
      }
  }
  function stopReversePreview(){
      reverseEnabled=false;syncReverse();draw();
  }
  reverseMetersInput.addEventListener('input',()=>{syncReversePreview();draw();});
  function drawReverseRuler(){
      if(!reverseEnabled||!getState().connected)return;
      const s=getState(),heading=s.heading||[0,1],length=Math.hypot(...heading);
      if(length<.5)return;
      const fx=heading[0]/length,fy=heading[1]/length,half=Math.max(.5,s.vehicleHalfLength||2.5);
      const selected=Number(reverseMetersInput.value)||5;
      const extent=Math.min(100,Math.max(20,Math.ceil((selected+5)/5)*5));
      const point=(meters,side=0)=>project([s.position[0]-fx*(half+meters)+fy*side,s.position[1]-fy*(half+meters)-fx*side]);
      const line=(a,b,color,width)=>{ctx.beginPath();ctx.moveTo(...a);ctx.lineTo(...b);ctx.strokeStyle='#101820';ctx.lineWidth=width+3;ctx.stroke();ctx.strokeStyle=color;ctx.lineWidth=width;ctx.stroke();};
      ctx.save();ctx.lineCap='round';
      line(point(0),point(extent),'#62d5ff',2);
      const tick=(meter,chosen=false)=>{
          const major=meter%5===0,wide=chosen?1.5:major?1.1:.55;
          line(point(meter,-wide),point(meter,wide),chosen?'#ffb941':major?'#b7eeff':'#62d5ff',chosen?4:2);
          if(!major&&!chosen)return;
          const p=point(meter,wide);ctx.font='bold 12px sans-serif';ctx.textAlign='left';
          ctx.lineWidth=3;ctx.strokeStyle='#101820';ctx.fillStyle=chosen?'#ffc655':'#e1f8ff';
          const text=Number(meter.toFixed(1))+' м';ctx.strokeText(text,p[0]+5,p[1]+4);ctx.fillText(text,p[0]+5,p[1]+4);
      };
      for(let meter=0;meter<=extent;++meter)tick(meter,Math.abs(meter-selected)<.01);
      if(Math.abs(selected-Math.round(selected))>.01)tick(selected,true);
      const car=project(s.position);ctx.fillStyle='#fff';ctx.beginPath();ctx.arc(...car,5,0,Math.PI*2);ctx.fill();
      ctx.restore();
  }
