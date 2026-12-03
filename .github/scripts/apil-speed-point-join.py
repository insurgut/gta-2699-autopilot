#!/usr/bin/env python3
"""APIL 0.2.17: cruise diagnostics, route progression and explicit map joins."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from tempfile import TemporaryDirectory
import os, subprocess

def apply_map_join(files,version):
    """0.2.18: select two routes on the existing city map without changing selection."""
    if tuple(map(int,version.split('.')))>=(0,2,18):
        print('Already applied map join',version)
        return
    assert version=='0.2.17',version
    def patch(path,old,new):
        src=files[path].decode('utf-8-sig')
        assert src.count(old)==1,(path,src.count(old),old[:150])
        files[path]=src.replace(old,new,1).encode('utf-8')

    # A one-shot, separately typed reply. Do not select either route, or
    # resend entire route geometries with the normal live telemetry.
    anchor=r'''        }else if((parts.size()==3||parts.size()==4||parts.size()==8)&&parts[0]==L"route"){'''
    native=r'''        }else if(parts.size()==5&&parts[0]==L"route"&&parts[1]==L"mapPair"){
            std::wostringstream packet;
            packet<<std::setprecision(9)<<L"{\"routeJoinPreview\":{\"token\":"<<jsonString(parts[4]);
            auto fail=[&](const wchar_t* reason){
                packet<<L",\"error\":"<<jsonString(std::wstring(reason))<<L"}}";
                webUi.send(packet.str());
            };
            if(mode!=Mode::Idle||overlay.selecting()){
                fail(L"Останови запись, проезд и выбор точки через End.");return;
            }
            size_t first=SIZE_MAX,second=SIZE_MAX;
            for(size_t i=0;i<routeCatalog.entries.size();++i){
                const auto& id=routeCatalog.entries[i].id;
                std::wstring w(id.begin(),id.end());
                if(w==parts[2])first=i;
                if(w==parts[3])second=i;
            }
            if(first==SIZE_MAX||second==SIZE_MAX||first==second){
                fail(L"Выбери два разных сохранённых маршрута.");return;
            }
            const auto& a=routeCatalog.entries[first];const auto& b=routeCatalog.entries[second];
            const auto aa=inputEnterMarkers(a.points,a.input),bb=inputEnterMarkers(b.points,b.input);
            if(aa.size()<2||bb.size()<2||aa.size()>100000||bb.size()>100000){
                fail(L"Недопустимое количество точек маршрута.");return;
            }
            auto writePoints=[&](const std::vector<Point>& points){
                bool comma=false;
                for(const auto& p:points){
                    if(comma)packet<<L",";
                    packet<<L"["<<p.x<<L","<<p.y<<L","<<p.z<<L","<<p.direction
                          <<L","<<p.enterCount<<L","<<p.waitMs<<L"]";
                    comma=true;
                }
            };
            packet<<L",\"a\":[";writePoints(aa);
            packet<<L"],\"b\":[";writePoints(bb);
            packet<<L"]}}";webUi.send(packet.str());return;
'''
    patch('src/controller.cpp',anchor,native+anchor)
    # Use the same on-map selection and native mergeAt implementation as before.
    patch('ui/app.js','''     tools.append(select,join,hint,pointJoin,pointHint);''',
'''     const mapJoin=document.createElement('button');mapJoin.type='button';
     mapJoin.className='button button-primary button-small';mapJoin.textContent='Соединить на карте';
     mapJoin.disabled=state.playing||state.recording||state.gpsDriving;
     mapJoin.onclick=()=>{
         if(select.value){
             routeLinkDraft=null;
             routeEditor.beginMapJoin(first.id,select.value);
         }
     };
     tools.append(select,mapJoin,join,hint,pointJoin,pointHint);''')
    patch('ui/app.js','''function update(next){
    if(next.tripPoints)''',
'''function update(next){
    if(next.routeJoinPreview){routeEditor.receiveMapJoin(next.routeJoinPreview);return;}
    if(next.tripPoints)''')
    patch('ui/app.js','''currentPage=page;document.querySelectorAll('[data-panel]')''',
'''if(page!=='route')routeEditor.cancelMapJoin(false);currentPage=page;document.querySelectorAll('[data-panel]')''')

    editor=r'''
  // APIL map join: original saved-route ids and original vertex indices.
  // JOIN_MATH_BEGIN
  const joinDistance=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1],a[2]-b[2]);
  function joinCheck(a,i,b,j){
      if(!Number.isInteger(i)||!Number.isInteger(j)||i<1||i>=a.length||j<0||j>=b.length-1)
          return 'Выбери выход после старта A и вход до финиша B.';
      if(i+1+b.length-j>100000)return 'Слишком много точек в новом маршруте.';
      const end=a[i],start=b[j],gap=joinDistance(end,start);
      if(gap>3)return 'Расстояние больше 3 м. Выбери соседние точки.';
      if(Math.abs(end[2]-start[2])>1)return 'Разная высота дороги.';
      if(end[3]!==b[j+1][3])return 'Не совпадает передача движения.';
      let ai=i,bi=j;
      while(ai>0&&joinDistance(end,a[ai])<.2)--ai;
      while(bi+1<b.length&&joinDistance(start,b[bi])<.2)++bi;
      const ax=end[0]-a[ai][0],ay=end[1]-a[ai][1],bx=b[bi][0]-start[0],by=b[bi][1]-start[1];
      const al=Math.hypot(ax,ay),bl=Math.hypot(bx,by);
      if(al<.1||bl<.1||ax*bx+ay*by<-.05*al*bl)return 'Не совпадает направление маршрутов.';
      if(gap>.25){
          const dx=start[0]-end[0],dy=start[1]-end[1],dl=Math.hypot(dx,dy);
          if(dl<.1||ax*dx+ay*dy<.25*al*dl||bx*dx+by*dy<.25*bl*dl)
              return 'Стык не продолжается по направлению движения.';
      }
      if(gap<=.05&&(end[4]+start[4]>255||end[5]+start[5]>86400000))
          return 'Слишком много действий или ожиданий в точке стыка.';
      return '';
  }
  function snapJoin(a,i,b){
      const nearby=[];
      for(let j=0;j<b.length-1;j++){
          const gap=joinDistance(a[i],b[j]);
          if(gap<=3)nearby.push({j,gap});
      }
      nearby.sort((x,y)=>x.gap-y.gap||x.j-y.j);
      for(const {j} of nearby.slice(0,32))if(!joinCheck(a,i,b,j))return j;
      return null;
  }
  // JOIN_MATH_END
  const joinColors=['#60aaff','#ffb54d'];
  let joinDraft=null,joinSerial=0;
  const joinPanel=document.createElement('div');
  joinPanel.className='map-join-panel';
  joinPanel.hidden=true;
  joinPanel.setAttribute('aria-label','Соединение маршрутов на карте');
  joinPanel.innerHTML='<div class="map-join-head"><strong>Соединение маршрутов</strong><button type="button" class="button button-small" data-join="cancel" aria-label="Отменить соединение">×</button></div><div class="map-join-legend"><span><i class="map-join-a"></i><b data-join-name="a"></b></span><span><i class="map-join-b"></i><b data-join-name="b"></b></span></div><div class="map-join-actions"><button type="button" class="button button-small" data-join="exit">Выход A</button><button type="button" class="button button-small" data-join="entry">Вход B</button><button type="button" class="button button-small" data-join="fit">Оба маршрута</button><button type="button" class="button button-small" data-join="reset">Сброс</button></div><p data-join-status role="status"></p><button type="button" class="button button-primary button-small" data-join="save">Создать маршрут</button>';
  stage.append(joinPanel);
  const joinButton=name=>joinPanel.querySelector('[data-join="'+name+'"]');
  for(const name of ['pointerdown','pointermove','pointerup','click','dblclick','wheel'])
      joinPanel.addEventListener(name,e=>e.stopPropagation());
  function closeJoinPopups(){
      popup.hidden=true;waitPopup.hidden=true;endpointPopup.hidden=true;
      selection=null;hoverSection=null;framedSection=null;drag=null;showSelection();
  }
  function beginMapJoin(first,second){
      const s=getState();
      if(first===second||s.playing||s.recording||s.gpsDriving||joinDraft?.saving)return;
      const a=s.routes.find(r=>r.id===first),b=s.routes.find(r=>r.id===second);
      if(!a||!b)return;
      const token=String(++joinSerial);
      joinDraft={first,second,token,nameA:a.name,nameB:b.name,a:null,b:null,
          exit:null,entry:null,phase:'exit',saving:false,status:'Загрузка маршрутов…'};
      closeJoinPopups();
      joinPanel.hidden=false;dock.classList.add('is-joining');heldOpen=true;syncExpansion();
      content.scrollTo({top:0,behavior:'smooth'});
      renderJoinPanel();
      send(['route','mapPair',first,second,token].join('|'));
      setTimeout(()=>{
          if(joinDraft?.token===token&&!joinDraft.a){
              joinDraft.status='Не удалось получить маршруты. Закрой редактор и открой снова.';
              renderJoinPanel();
          }
      },6000);
  }
  function receiveMapJoin(reply){
      const d=joinDraft;
      if(!d||reply.token!==d.token)return;
      if(reply.error){d.status=reply.error;renderJoinPanel();return;}
      if(!Array.isArray(reply.a)||!Array.isArray(reply.b)||reply.a.length<2||reply.b.length<2||
          reply.a.some(p=>!Array.isArray(p)||p.length<6||!p.every(Number.isFinite))||
          reply.b.some(p=>!Array.isArray(p)||p.length<6||!p.every(Number.isFinite))){
          d.status='Не удалось прочитать координаты маршрутов.';renderJoinPanel();return;
      }
      d.a=reply.a;d.b=reply.b;d.status='';
      fitJoinView();renderJoinPanel();draw();
  }
  function cancelMapJoin(redraw=true){
      if(!joinDraft)return;
      joinDraft=null;joinPanel.hidden=true;dock.classList.remove('is-joining');
      markerLayer.style.visibility='';endpointLayer.style.visibility='';syncExpansion();
      pendingFit=true;
      if(redraw)draw();
  }
  function fitJoinView(){
      const d=joinDraft;
      if(!d?.a||!d.b)return;
      pendingFit=false;framedSection=null;
      let minX=Infinity,maxX=-Infinity,minY=Infinity,maxY=-Infinity;
      for(const points of [d.a,d.b])for(const q of points){
          minX=Math.min(minX,q[0]);maxX=Math.max(maxX,q[0]);
          minY=Math.min(minY,q[1]);maxY=Math.max(maxY,q[1]);
      }
      view={x:(minX+maxX)/2,y:(minY+maxY)/2,
          scale:Math.min((width||700)/Math.max(100,maxX-minX+100),
                         (height||440)/Math.max(100,maxY-minY+100),5)};
  }
  function renderJoinPanel(){
      const d=joinDraft;if(!d)return;
      const ready=!!(d.a&&d.b),both=ready&&d.exit!==null&&d.entry!==null;
      const reason=both?joinCheck(d.a,d.exit,d.b,d.entry):'';
      joinPanel.querySelector('[data-join-name="a"]').textContent=d.nameA;
      joinPanel.querySelector('[data-join-name="b"]').textContent=d.nameB;
      joinButton('exit').textContent=d.exit===null?'Выход A':'Выход A · '+(d.exit+1);
      joinButton('entry').textContent=d.entry===null?'Вход B':'Вход B · '+(d.entry+1);
      for(const [name,phase] of [['exit','exit'],['entry','entry']])
          joinButton(name).setAttribute('aria-pressed',String(d.phase===phase));
      for(const name of ['exit','entry','fit','reset'])joinButton(name).disabled=!ready||d.saving;
      joinButton('cancel').disabled=d.saving;
      joinButton('save').disabled=!both||!!reason||d.saving;
      joinPanel.querySelector('[data-join-status]').textContent=d.status||
          (!ready?'Загрузка маршрутов…':both?
              (reason||'Стык '+joinDistance(d.a[d.exit],d.b[d.entry]).toFixed(2)+' м · можно сохранить'):
              d.phase==='exit'?'Нажми на синюю точку выхода A.':'Нажми на оранжевую точку входа B.');
  }
  function pickJoinPoint(x,y){
      const d=joinDraft;if(!d?.a||!d.b||d.saving)return false;
      const exit=d.phase==='exit',points=exit?d.a:d.b;
      let best=-1,gap=20;
      for(let i=exit?1:0;i<points.length-(exit?0:1);++i){
          const pos=project(points[i]),dist=Math.hypot(pos[0]-x,pos[1]-y);
          if(dist<gap){best=i;gap=dist;}
      }
      if(best<0)return false;
      d.status='';
      if(exit){d.exit=best;d.entry=snapJoin(d.a,best,d.b);d.phase='entry';}
      else {d.entry=best;if(d.exit===null)d.phase='exit';}
      renderJoinPanel();draw();return true;
  }
  function strokeJoinPath(points,from,to,color,alpha,lineWidth,dashed,arrows){
      if(from>=to)return;
      ctx.save();ctx.globalAlpha=alpha;ctx.strokeStyle=color;ctx.fillStyle=color;
      ctx.lineWidth=lineWidth;ctx.setLineDash(dashed?[7,4]:[]);
      ctx.beginPath();ctx.moveTo(...project(points[from]));
      for(let i=from+1;i<=to;i++)ctx.lineTo(...project(points[i]));
      ctx.stroke();ctx.setLineDash([]);
      if(arrows){
          let walked=0;
          for(let i=from+1;i<=to;i++){
              const a=project(points[i-1]),b=project(points[i]),dx=b[0]-a[0],dy=b[1]-a[1],len=Math.hypot(dx,dy);
              if(len<.1)continue;
              walked+=len;if(walked<55)continue;walked=0;
              const x=(a[0]+b[0])/2,y=(a[1]+b[1])/2;
              if(x<0||x>width||y<0||y>height)continue;
              ctx.save();ctx.translate(x,y);ctx.rotate(Math.atan2(dy,dx));
              ctx.beginPath();ctx.moveTo(5,0);ctx.lineTo(-4,-4);ctx.lineTo(-4,4);ctx.closePath();
              ctx.fill();ctx.restore();
          }
      }
      ctx.restore();
  }
  function drawJoinPoint(point,color,label){
      const [x,y]=project(point);ctx.save();ctx.fillStyle=color;ctx.strokeStyle='#fff';ctx.lineWidth=2;
      ctx.beginPath();ctx.arc(x,y,6,0,Math.PI*2);ctx.fill();ctx.stroke();
      ctx.font='bold 11px sans-serif';ctx.textAlign='center';ctx.lineWidth=3;ctx.strokeStyle='#202326';
      ctx.strokeText(label,x,y-10);ctx.fillStyle='#fff';ctx.fillText(label,x,y-10);ctx.restore();
  }
  function drawMapJoin(){
      const d=joinDraft;if(!d?.a||!d.b)return;
      const [a,b]=[d.a,d.b];
      strokeJoinPath(a,0,a.length-1,joinColors[0],d.exit===null?1:.25,6,false,d.exit===null);
      strokeJoinPath(b,0,b.length-1,joinColors[1],d.entry===null?1:.25,4,true,d.entry===null);
      if(d.exit!==null)strokeJoinPath(a,0,d.exit,joinColors[0],1,6,false,true);
      if(d.entry!==null)strokeJoinPath(b,d.entry,b.length-1,joinColors[1],1,4,true,true);
      if(d.exit!==null&&d.entry!==null){
          const p=project(a[d.exit]),q=project(b[d.entry]);
          const color=joinCheck(a,d.exit,b,d.entry)?'#ff6565':'#63e6a0';
          ctx.save();ctx.strokeStyle=color;ctx.lineWidth=3;ctx.setLineDash([4,3]);
          ctx.beginPath();ctx.moveTo(...p);ctx.lineTo(...q);ctx.stroke();ctx.setLineDash([]);
          if(Math.hypot(p[0]-q[0],p[1]-q[1])<12){
              ctx.beginPath();ctx.arc(p[0],p[1],11,0,Math.PI*2);ctx.stroke();
          }
          ctx.restore();
      }
      if(d.exit!==null)drawJoinPoint(a[d.exit],joinColors[0],'A');
      if(d.entry!==null)drawJoinPoint(b[d.entry],joinColors[1],'B');
  }
  function updateMapJoin(){
      const d=joinDraft,s=getState();if(!d)return;
      if(s.playing||s.recording||s.gpsDriving||!s.routes.some(r=>r.id===d.first)||!s.routes.some(r=>r.id===d.second)){
          cancelMapJoin(false);return;
      }
      if(d.saving){
          if(s.selectedRoute!==d.baselineRoute&&s.message?.startsWith('Маршруты объединены в новый.')){
              cancelMapJoin(false);return;
          }
          if(s.message!==d.baselineMessage&&/^(Точки перехода|Маршрут изменился|Не удалось|Сначала |Выбери |Слишком много)/.test(s.message||'')){
              d.saving=false;d.status=s.message;renderJoinPanel();
          }
      }
  }
  joinButton('exit').onclick=()=>{if(joinDraft){joinDraft.phase='exit';joinDraft.status='';renderJoinPanel();}};
  joinButton('entry').onclick=()=>{if(joinDraft){joinDraft.phase='entry';joinDraft.status='';renderJoinPanel();}};
  joinButton('fit').onclick=()=>{fitJoinView();draw();};
  joinButton('reset').onclick=()=>{if(joinDraft){joinDraft.exit=null;joinDraft.entry=null;joinDraft.phase='exit';joinDraft.status='';renderJoinPanel();draw();}};
  joinButton('cancel').onclick=()=>cancelMapJoin();
  joinButton('save').onclick=()=>{
      const d=joinDraft,s=getState();
      if(!d?.a||!d.b||d.saving||s.playing||s.recording||s.gpsDriving)return;
      const reason=joinCheck(d.a,d.exit,d.b,d.entry);if(reason){d.status=reason;renderJoinPanel();return;}
      d.saving=true;d.status='Создание нового маршрута…';
      d.baselineRoute=s.selectedRoute;d.baselineMessage=s.message;
      renderJoinPanel();
      send(['route','mergeAt',d.first,d.second,d.exit,d.entry,d.a.length,d.b.length].join('|'));
      setTimeout(()=>{
          if(joinDraft===d&&d.saving){
              d.saving=false;d.status='Проверь результат в списке маршрутов. '+(getState().message||'');
              renderJoinPanel();
          }
      },5000);
  };
'''
    patch('ui/route-editor.js','''const project=q=>''',editor+'''const project=q=>''')
    patch('ui/route-editor.js','''const open=pinned&&(heldOpen);''','''const open=pinned&&(heldOpen||dock.classList.contains('is-joining'));''')
    patch('ui/route-editor.js','''function fit(city=false){pendingFit=false;''','''function fit(city=false){if(!city&&joinDraft?.a&&joinDraft.b){fitJoinView();draw();return;}pendingFit=false;''')
    patch('ui/route-editor.js','''   for(let i=0;i+1<p.length;i++){const a=screen[i]''',
'''   if(joinDraft?.a&&joinDraft.b){
       markerLayer.style.visibility='hidden';endpointLayer.style.visibility='hidden';
       drawMapJoin();
   }else{
   markerLayer.style.visibility='';endpointLayer.style.visibility='';
   for(let i=0;i+1<p.length;i++){const a=screen[i]''')
    patch('ui/route-editor.js','''drawWaitMarkers();drawEndpoints();''','''drawWaitMarkers();drawEndpoints();}''')
    patch('ui/route-editor.js','''function update(){const state=getState(),next=''', '''function update(){updateMapJoin();const state=getState(),next=''')
    patch('ui/route-editor.js','''const pan=e.button===1||e.shiftKey;if(!pan&&(s.playing||s.recording))return;''',
'''let pan=e.button===1||e.shiftKey;
    if(joinDraft&&!pan){
        if(pickJoinPoint(x,y)){e.preventDefault();return;}
        pan=true;
    }
    if(!pan&&(s.playing||s.recording))return;''')
    patch('ui/route-editor.js', '''return {draw,update,project,select(from,to)''',
'''return {draw,update,project,beginMapJoin,receiveMapJoin,cancelMapJoin,select(from,to)''')
    patch('ui/route-editor.js', '''if(event.key!=='Escape')return;''',
'''if(event.key!=='Escape')return;if(joinDraft&&!joinDraft.saving){cancelMapJoin();return;}''')

    files['ui/css/district.css']+=r'''
/* Route pairing uses the original map and map navigation. */
.map-join-panel{position:absolute;z-index:12;left:8px;top:8px;max-width:min(360px,calc(100% - 48px));padding:10px;border:1px solid #63666a;border-radius:12px;background:#232629ed;box-shadow:0 6px 20px #0005;color:#f5f5f5;pointer-events:auto;font-size:12px}
.map-join-panel[hidden]{display:none}
.map-join-head,.map-join-legend,.map-join-actions{display:flex;align-items:center;gap:6px;flex-wrap:wrap}
.map-join-head{justify-content:space-between}
.map-join-legend{margin:5px 0 8px;align-items:flex-start}
.map-join-legend span{display:flex;gap:5px;align-items:center;min-width:0;max-width:100%}
.map-join-legend b{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:145px;font-weight:500}
.map-join-legend i{width:15px;height:4px;flex:none;border-radius:2px}
.map-join-a{background:#60aaff}.map-join-b{background:#ffb54d}
.map-join-panel [aria-pressed=true]{outline:1px solid #f4f4f4}
.map-join-panel p{margin:7px 0;line-height:1.35;min-height:16px}
.map-join-panel [data-join=save]{width:100%}
.map-join-panel button:disabled{opacity:.5}
.route-map-dock.is-joining .route-map-expand{display:none}
'''.encode('utf-8')
    for path in ('src/apil_release.hpp','ui/app.js','ui/index.html'):
        src=files[path].decode('utf-8-sig')
        assert version in src,path
        files[path]=src.replace(version,'0.2.18').encode('utf-8')
    # Test the pure preview validation against representative 3D joins and
    # verify syntax of both actual UI files before writing the source archive.
    tests=r'''
const assert=require('node:assert/strict');
const p=(x,y=0,z=0,d=1)=>[x,y,z,d,0,0];
const a=[p(0),p(10),p(20),p(30)],b=[p(-10),p(10),p(25),p(40)];
assert.equal(joinCheck(a,1,b,1),'');
assert.equal(snapJoin(a,1,b),1);
assert.notEqual(joinCheck(a,0,b,1),'');
assert.notEqual(joinCheck(a,1,b,3),'');
assert.notEqual(joinCheck(a,1,[p(0),p(10,4),p(25,4)],1),'');
assert.notEqual(joinCheck(a,1,[p(0),p(10,0,2),p(25,0,2)],1),'');
assert.notEqual(joinCheck(a,1,[p(0),p(10),p(0)],1),'');
assert.notEqual(joinCheck(a,1,[p(0),p(10),p(25,0,0,-1)],1),'');
assert.equal(snapJoin(a,1,[p(50),p(60)]),null);
console.log('Map join preview tests passed');
'''
    with TemporaryDirectory() as folder:
        root=Path(folder)
        for name in ('ui/app.js','ui/route-editor.js'):
            p=root/Path(name).name;p.write_bytes(files[name])
            subprocess.run(['node','--check',str(p)],check=True)
        helper=editor.split('// JOIN_MATH_BEGIN',1)[1].split('// JOIN_MATH_END',1)[0]
        subprocess.run(['node','-e',helper+tests],check=True)
    tmp=archive.with_suffix('.0.2.18.tmp')
    with ZipFile(tmp,'w',compression=ZIP_DEFLATED,compresslevel=6) as z:
        for name,body in sorted(files.items()):z.writestr(name,body)
    with ZipFile(tmp) as z:
        assert z.testzip() is None and b'0.2.18' in z.read('src/apil_release.hpp')
    os.replace(tmp,archive)
    print('APIL 0.2.18: simultaneous map route selection, snap and join preview')

archive=Path("source/APIL-source.zip")
with ZipFile(archive) as z:
    assert z.testzip() is None
    files={i.filename:z.read(i) for i in z.infolist() if not i.is_dir()}
version=files['src/apil_release.hpp'].decode().split('apilVersion[]="',1)[1].split('"',1)[0]
if tuple(map(int,version.split('.')))>=(0,2,17):
    apply_map_join(files,version)
    raise SystemExit(0)
assert version=="0.2.16",version
def change(path,old,new):
    s=files[path].decode('utf-8-sig')
    if s.count(old)!=1:
        raise RuntimeError(f'{path}: expected one anchor, found {s.count(old)}: {old[:140]}')
    files[path]=s.replace(old,new,1).encode('utf-8')

# A single long edge used to be rejected BEFORE advancing, permanently
# stranding the cursor. Bound the total walk, not the first completed edge.
change('src/route_progress_lock.hpp',
'''        traveled+=current.length;
        if(traveled>45.0f)break;
        ++i;''',
'''        traveled+=current.length;
        ++i;
        if(traveled>45.0f)break;''')
change('src/route_progress_lock.hpp',
'''const bool duplicate=current.length<.01f&&current.gap<=1.2f;''',
'''const bool duplicate=current.length<.01f&&
            (current.gap<=1.2f||(next.raw>=0&&next.gap<=2.5f));''')

# Preview only route geometry, with a wider chord and median rejection of
# isolated recording jitter. Keep real bends, stops and explicit policies.
change('src/speed_profile.hpp',
''' for(size_t i=3;i+3<samples.size();i++){auto a=samples[i-3],b=samples[i],c=samples[i+3];float ax=b.x-a.x,ay=b.y-a.y,bx=c.x-b.x,by=c.y-b.y;
  if(std::hypot(ax,ay)<1||std::hypot(bx,by)<1)continue;
  float angle=std::abs(std::atan2(ax*by-ay*bx,ax*bx+ay*by));
  float mix=std::clamp((angle-10*3.14159265359f/180)/(10*3.14159265359f/180),0.0f,1.0f);mix=mix*mix*(3-2*mix);if(mix<=0)continue;
  float curvature=angle/6,turn=std::min(cap,std::sqrt(3.2f/std::max(.001f,curvature)));turn=cap+(turn-cap)*mix;
  float before=std::max(0.0f,float(i)*2-6);result=std::min(result,std::sqrt(turn*turn+2*3.2f*before));
 }''',
''' const size_t chord=5;
 auto bend=[&](size_t i){
    auto a=samples[i-chord],b=samples[i],c=samples[i+chord];
    const float ax=b.x-a.x,ay=b.y-a.y,bx=c.x-b.x,by=c.y-b.y;
    if(std::hypot(ax,ay)<1||std::hypot(bx,by)<1)return 0.0f;
    return std::abs(std::atan2(ax*by-ay*bx,ax*bx+ay*by));
 };
 for(size_t i=chord;i+chord<samples.size();++i){
    float angle=bend(i);
    if(i>chord&&i+chord+1<samples.size()){
        const float left=bend(i-1),right=bend(i+1);
        angle=std::max(std::min(left,angle),std::min(std::max(left,angle),right));
    }
    float mix=std::clamp((angle-12*3.14159265359f/180)/(12*3.14159265359f/180),0.0f,1.0f);
    mix=mix*mix*(3-2*mix);if(mix<=0)continue;
    const float curvature=angle/10.0f;
    float turn=std::min(cap,std::sqrt(3.2f/std::max(.001f,curvature)));turn=cap+(turn-cap)*mix;
    const float before=std::max(0.0f,float(i)*2-10.0f);
    result=std::min(result,std::sqrt(turn*turn+2*3.2f*before));
 }''')
change('src/speed_profile.hpp','struct SpeedDemand {',r'''// Clear cruise must use the real local target, not a stale acceleration ramp.
 // A small positive pedal floor overcomes drag at modest speed deficits.
inline float routeThrottleDuty(float actual,float requested,float filtered,bool cruise){
    if(!cruise)return std::clamp((filtered-actual)*.6f,0.0f,1.0f);
    const float error=requested-actual-.25f;
    if(error<=0)return 0;
    return std::clamp(.24f+error*.65f,0.0f,1.0f);
}
struct SpeedDemand {''')
change('src/driving.hpp',
'''struct DriveOutput {float steering,targetSpeed,error;size_t segment;bool arrived;};''',
'''struct DriveOutput {float steering,targetSpeed,error;size_t segment;bool arrived;
    float policyCap=1e9f,curveCap=1e9f,stopCap=1e9f;};''')
change('src/driving.hpp',
'''    float target=anticipate?anticipatedSpeed(r,bestI,projected,speed,cap,end):cap;
    target=std::min(target,routeSpeedAheadCap(r,bestI,pos,defaultCap,end));''',
'''    float curveCap=anticipate?anticipatedSpeed(r,bestI,projected,speed,cap,end):cap;
    const float policyCap=routeSpeedAheadCap(r,bestI,projected,defaultCap,end);
    float target=std::min(curveCap,policyCap);''')
change('src/driving.hpp',
'''            target=std::min(target,bendSpeedLimit(angle,std::hypot(dx,dy),cap,best));
        if(std::abs(angle)>1.4f)target=std::min(target,3.0f);
    }
    // Measure remaining path length, rather than distance through a corner.
    float remaining=distance(pos,r[bestI+1]);
    for(size_t j=bestI+1;j<end;j++)remaining+=distance(r[j],r[j+1]);
    target=std::min(target,std::sqrt(2*stopDeceleration*std::max(0.0f,remaining-1.0f)));''',
'''            curveCap=std::min(curveCap,bendSpeedLimit(angle,std::hypot(dx,dy),cap,best));
        if(std::abs(angle)>1.4f)curveCap=std::min(curveCap,3.0f);
    }
    target=std::min(target,curveCap);
    // Only scan as far as a stop could affect the current target.
    const float deceleration=std::max(.1f,stopDeceleration);
    const float necessary=target*target/(2*deceleration)+1.0f;
    float remaining=distance(projected,r[bestI+1]);
    for(size_t j=bestI+1;j<end&&remaining<necessary;j++)remaining+=distance(r[j],r[j+1]);
    const float stopCap=remaining>=necessary?1e9f:
        std::sqrt(2*deceleration*std::max(0.0f,remaining-1.0f));
    target=std::min(target,stopCap);''')
change('src/driving.hpp',
'''    return {steering,arrived?0:target,best,bestI,arrived};''',
'''    return {steering,arrived?0:target,best,bestI,arrived,policyCap,curveCap,stopCap};''')

# The merge is a new canonical route: no runtime nearest-route jumps and no
# artificial finish at the transition. Original route files remain untouched.
change('src/route_merge.hpp',
'''    if(a.size()<2||b.size()<2||a.size()+b.size()>100000)return false;''',
'''    if(a.size()<2||b.size()<2||a.size()+b.size()>100000)return false;
    if(a.back().direction!=b[1].direction)return false;''')
files['src/route_merge.hpp']+=r'''
inline bool mergeRouteAt(const std::vector<Point>&a,size_t exit,
                         const std::vector<Point>&b,size_t entry,std::vector<Point>&out){
    if(a.size()<2||b.size()<2||exit==0||exit>=a.size()||entry>=b.size()-1)return false;
    std::vector<Point> prefix(a.begin(),a.begin()+exit+1);
    std::vector<Point> suffix(b.begin()+entry,b.end());
    return mergeRoutePoints(prefix,suffix,out);
}
'''.encode()
path='src/controller.cpp'
change(path,
'''float traceTarget=0,traceSteer=0,traceError=0;''',
'''float traceTarget=0,traceSteer=0,traceError=0;
 const wchar_t* traceSpeedReason=L"";
 float traceRawTarget=0,traceGasDuty=0,traceBrakeDuty=0,fullGasStartSpeed=0;
 uint64_t fullGasSince=0;''')
change(path,
'''void release(){cancelHorn();speedDemand.reset();routeCruiseBrake.reset();''',
'''void release(){cancelHorn();speedDemand.reset();routeCruiseBrake.reset();fullGasSince=0;traceGasDuty=traceBrakeDuty=0;''')
change(path,
'''        if(radarEnabled()&&smartEnabled(improvements.trafficPrediction)&&trafficRisk.entity){output.targetSpeed''',
'''        if(!radarEnabled()||!smartEnabled(improvements.trafficPrediction)||!freshWaitScene)trafficRisk={};
        if(radarEnabled()&&smartEnabled(improvements.trafficPrediction)&&trafficRisk.entity){output.targetSpeed''')
change(path,
'''        const bool clearCruise=routeClearCruise(requestedTarget,localCap,
            !gpsDriving&&!enterApproachActive&&!obstacleNearby&&
            !forwardDetour.active()&&!trafficRisk.entity&&!output.arrived);
        output.targetSpeed=speedDemand.update(now,output.targetSpeed,speed,gpsDriving||smartEnabled(improvements.anticipatorySpeed));traceTarget=output.targetSpeed;traceSteer=output.steering;traceError=output.error;''',
'''        const bool clearCruise=routeClearCruise(requestedTarget,localCap,
            !gpsDriving&&!enterApproachActive&&!obstacleNearby&&!avoidance.blocked&&
            !forwardDetour.active()&&!trafficRisk.entity&&!output.arrived);
        traceRawTarget=requestedTarget;
        traceSpeedReason=L"Заданная скорость";
        if(!gpsDriving&&activeRoute.size()>1&&segment<activeRoute.size()-1){
            const auto& a=activeRoute[segment];const auto& b=activeRoute[segment+1];
            if(b.speedLimit>0)traceSpeedReason=L"Лимит участка";
            else if(recordedSpeedEdge(a,b))traceSpeedReason=L"Записанный темп";
            if(output.policyCap<localCap-.35f)traceSpeedReason=L"Ограничение впереди";
            if(output.curveCap<localCap-.35f&&output.curveCap<=output.policyCap&&output.curveCap<=output.stopCap)traceSpeedReason=L"Поворот";
            if(output.stopCap<localCap-.35f&&output.stopCap<=output.policyCap&&output.stopCap<=output.curveCap)traceSpeedReason=L"Остановка или финиш";
            if(forwardDetour.active())traceSpeedReason=L"Объезд";
            if(trafficRisk.entity&&trafficRisk.cap<=requestedTarget+.05f)traceSpeedReason=L"Трафик";
            if(enterApproachActive)traceSpeedReason=L"Подъезд к действию";
            if(avoidance.blocked)traceSpeedReason=L"Препятствие";
        }
        output.targetSpeed=speedDemand.update(now,output.targetSpeed,speed,gpsDriving||smartEnabled(improvements.anticipatorySpeed));
        if(clearCruise)output.targetSpeed=requestedTarget;
        traceTarget=output.targetSpeed;traceSteer=output.steering;traceError=output.error;''')
change(path,
'''                const float throttleError=output.targetSpeed-speed-(gpsDriving?.18f:(clearCruise?.25f:0));
                float throttle=std::clamp(throttleError*.6f,0.0f,1.0f);''',
'''                const float throttle=gpsDriving?std::clamp((output.targetSpeed-speed-.18f)*.6f,0.0f,1.0f):
                    routeThrottleDuty(speed,requestedTarget,output.targetSpeed,clearCruise);
                traceGasDuty=brake?0:throttle;traceBrakeDuty=brakeDuty;
                if(!gpsDriving&&clearCruise&&!brake&&throttle>=.99f&&requestedTarget-speed>2.0f){
                    if(!fullGasSince||speed>fullGasStartSpeed+.6f){fullGasSince=now;fullGasStartSpeed=speed;}
                    else if(now-fullGasSince>=3000)traceSpeedReason=L"Газ 100%: предел машины/игры или подъём";
                }else fullGasSince=0;''')
change(path,
r'''<<L",\"navigatorTarget\":"<<(mode==Mode::Drive?traceTarget:maximum())*3.6f''',
r'''<<L",\"speedReason\":"<<jsonString(mode==Mode::Drive&&!gpsDriving?traceSpeedReason:L"")
         <<L",\"rawTarget\":"<<(mode==Mode::Drive?traceRawTarget:maximum())*3.6f
         <<L",\"gasDuty\":"<<traceGasDuty*100<<L",\"brakeDuty\":"<<traceBrakeDuty*100
         <<L",\"navigatorTarget\":"<<(mode==Mode::Drive?traceTarget:maximum())*3.6f''')
change(path,
'''frame.reason=utf8(message);''',
'''frame.reason=utf8(message);
        if(mode==Mode::Drive&&!gpsDriving){
            frame.reason+=" | "+utf8(std::wstring(traceSpeedReason))+ " target="+std::to_string(traceRawTarget*3.6f)+
                " gas="+std::to_string(traceGasDuty*100)+" brake="+std::to_string(traceBrakeDuty*100);
        }''')
change(path,
'''        }else if((parts.size()==3||parts.size()==4)&&parts[0]==L"route"){''',
'''        }else if((parts.size()==3||parts.size()==4||parts.size()==8)&&parts[0]==L"route"){''')
change(path,
'''else if(parts[1]==L"merge"&&parts.size()==4&&index!=SIZE_MAX){''',
'''else if(((parts[1]==L"merge"&&parts.size()==4)||(parts[1]==L"mergeAt"&&parts.size()==8))&&index!=SIZE_MAX){''')
change(path,
'''                if(!mergeRoutePoints(inputEnterMarkers(a.points,a.input),inputEnterMarkers(b.points,b.input),merged)){
                    message=L"Финиш первого и старт второго должны совпадать по направлению и находиться не дальше 3 м.";updateWebState();return;
                }''',
'''                auto firstPoints=inputEnterMarkers(a.points,a.input);
                auto secondPoints=inputEnterMarkers(b.points,b.input);
                bool joined=false;
                if(parts[1]==L"mergeAt"){
                    auto parseIndex=[](const std::wstring& value,size_t& result){
                        if(value.empty()||value.find_first_not_of(L"0123456789")!=std::wstring::npos)return false;
                        try{const auto n=std::stoull(value);if(n>100000)return false;result=size_t(n);return true;}catch(...){return false;}
                    };
                    size_t exit=0,entry=0,firstCount=0,secondCount=0;
                    if(!parseIndex(parts[4],exit)||!parseIndex(parts[5],entry)||!parseIndex(parts[6],firstCount)||
                       !parseIndex(parts[7],secondCount)||firstCount!=firstPoints.size()||secondCount!=secondPoints.size()){
                        message=L"Маршрут изменился. Выбери обе точки заново.";updateWebState();return;
                    }
                    joined=mergeRouteAt(firstPoints,exit,secondPoints,entry,merged);
                }else joined=mergeRoutePoints(firstPoints,secondPoints,merged);
                if(!joined){
                    message=L"Точки перехода должны быть на одной дороге, совпадать по направлению и находиться не дальше 3 м.";updateWebState();return;
                }''')
# UI: use the existing map-selection state. The outgoing end of the selected
# segment and incoming start of the selected segment are explicit vertices.
path='ui/app.js'
change(path,"let routeSignature='';","let routeSignature='';let routeLinkDraft=null;")
change(path,
'''     tools.append(select,join,hint);''',
'''     const pointJoin=document.createElement('button');pointJoin.type='button';pointJoin.className='button button-small';
     pointJoin.disabled=state.playing||state.recording;
     pointJoin.textContent=routeLinkDraft?'Соединить в выбранной точке':'Запомнить точку выхода';
     pointJoin.onclick=()=>{
         const selected=routeEditor.selection;
         if(!selected||!state.path||state.path.length<2){hint.textContent='Сначала выбери отрезок на карте.';return;}
         if(!routeLinkDraft){
             routeLinkDraft={id:first.id,name:first.name,point:selected.to+1,count:state.path.length};
             routeSignature='';renderSavedRoutes();return;
         }
         if(routeLinkDraft.id===first.id){hint.textContent='Выбери второй маршрут в списке, затем его отрезок на карте.';return;}
         send(['route','mergeAt',routeLinkDraft.id,first.id,routeLinkDraft.point,selected.from,routeLinkDraft.count,state.path.length].join('|'));
         routeLinkDraft=null;routeSignature='';renderSavedRoutes();
     };
     const pointHint=document.createElement('p');pointHint.className='description';
     pointHint.textContent=routeLinkDraft?'Выход: '+routeLinkDraft.name+' · точка '+(routeLinkDraft.point+1)+'. Выбери другой маршрут, затем отрезок входа на карте.':'Для перехода внутри маршрута выбери отрезок на карте и запомни его конец.';
     tools.append(select,join,hint,pointJoin,pointHint);
     if(routeLinkDraft){
         const cancel=document.createElement('button');cancel.type='button';cancel.className='button button-small';cancel.textContent='Отменить выбор перехода';
         cancel.onclick=()=>{routeLinkDraft=null;routeSignature='';renderSavedRoutes();};tools.append(cancel);
     }''')
change(path,
'''setText(document.getElementById('navigator-target'),'Цель '+Math.round(state.navigatorTarget||0));''',
'''setText(document.getElementById('navigator-target'),'Цель '+Math.round(state.navigatorTarget||0)+(state.playing&&state.speedReason?' · '+state.speedReason:''));
     document.getElementById('navigator-target').title=state.playing?'Расчётная цель '+Math.round(state.rawTarget||0)+' км/ч · газ '+Math.round(state.gasDuty||0)+'% · тормоз '+Math.round(state.brakeDuty||0)+'%':'';''')
for path in ('src/apil_release.hpp','ui/app.js','ui/index.html'):
    s=files[path].decode('utf-8-sig')
    assert version in s,path
    files[path]=s.replace(version,'0.2.17').encode('utf-8')
files['src/speed_and_point_join_tests.cpp']=r'''
#include "driving.hpp"
#include "route_merge.hpp"
#include <cassert>
int main(){
    std::vector<Point> sparse{{0,0,0,20},{80,0,0,20},{160,0,0,20},{240,0,0,20}};
    assert(lockedRouteSegment(sparse,0,{90,0,0,0})==1);
    assert(driveOutput(sparse,0,{90,0,0,0},1,0,20,30).targetSpeed>29.9f);
    assert(routeThrottleDuty(19.44f,30,19.44f,true)==1);
    assert(routeThrottleDuty(19.44f,30,19.44f,false)==0);
    assert(routeThrottleDuty(20,20,20,true)==0);
    std::vector<Point> a{{0,0,0,20},{10,0,0,20},{20,0,0,20},{30,0,0,20}};
    std::vector<Point> b{{-10,0,0,20},{10,0,0,20},{25,0,0,20},{40,0,0,20}};
    a[1].speedLimit=8;b[2].noRecordedBraking=true;
    std::vector<Point> out;
    assert(mergeRouteAt(a,1,b,1,out));
    assert(out.size()==4&&out[1].speedLimit==8&&out[2].noRecordedBraking);
    assert(out.back().x==40&&a.size()==4&&b.size()==4);
    assert(!mergeRouteAt(a,0,b,1,out));
    assert(!mergeRouteAt(a,1,b,3,out));
    auto other=b;other[1].y=5;
    assert(!mergeRouteAt(a,1,other,1,out));
    auto reverse=b;reverse[2].direction=-1;
    assert(!mergeRouteAt(a,1,reverse,1,out));
}
'''.encode()
with TemporaryDirectory() as folder:
    root=Path(folder)
    for name,body in files.items():
        if name.startswith('src/') and name.endswith(('.hpp','.cpp','.h')) or name in ('ui/app.js','ui/route-editor.js'):
            p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(body)
    for test in ('speed_and_point_join_tests','straight_cruise_tests','cruise_braking_tests','route_lock_merge_tests','seamless_loop_tests','section_regressions_tests','no_recorded_braking_tests','no_braking_key_policy_tests','traffic_horn_tests'):
        exe=root/test
        subprocess.run(['g++','-std=c++17','-O2','-Wall','-Wextra','-I',str(root/'src'),str(root/'src'/f'{test}.cpp'),'-o',str(exe)],check=True)
        subprocess.run([str(exe)],check=True)
    subprocess.run(['node','--check',str(root/'ui/app.js')],check=True)
tmp=archive.with_suffix('.0.2.17.tmp')
with ZipFile(tmp,'w',compression=ZIP_DEFLATED,compresslevel=6) as z:
    for name,body in sorted(files.items()):z.writestr(name,body)
with ZipFile(tmp) as z:
    assert z.testzip() is None and b'0.2.17' in z.read('src/apil_release.hpp')
os.replace(tmp,archive)
print('APIL 0.2.17: cruise diagnostics, throttle, ordered progress and point-to-point route joins')

apply_map_join(files,'0.2.17')
