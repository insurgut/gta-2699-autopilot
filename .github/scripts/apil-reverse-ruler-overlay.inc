        if(reverseRulerEnabled&&s.valid&&s.cameraValid&&!picking&&now>=s.sampleBeat&&now-s.sampleBeat<1500){
            const auto ticks=reverseRulerTicks({s.position.x,s.position.y,s.position.z,0},s.forward.x,s.forward.y,
                                             s.ownHalfLength>0?s.ownHalfLength:2.5f,reverseRulerMeters);
            const int clipped=clipRoute(),saved=SaveDC(dc);
            HPEN dark=CreatePen(PS_SOLID,5,RGB(12,18,24));
            HPEN minor=CreatePen(PS_SOLID,2,RGB(98,213,255));
            HPEN major=CreatePen(PS_SOLID,3,RGB(183,238,255));
            HPEN selected=CreatePen(PS_SOLID,4,RGB(255,185,65));
            auto stroke=[&](Point a,Point b,HPEN pen){
                POINT p{},q{};if(!project(s,{a.x,a.y,a.z},w,h,p)||!project(s,{b.x,b.y,b.z},w,h,q))return;
                SelectObject(dc,dark);MoveToEx(dc,p.x,p.y,nullptr);LineTo(dc,q.x,q.y);
                SelectObject(dc,pen);MoveToEx(dc,p.x,p.y,nullptr);LineTo(dc,q.x,q.y);
            };
            POINT previousLabel{},chosenLabel{};bool haveLabel=false,haveChosen=false;
            for(const auto& tick:ticks)if(tick.selected)
                haveChosen=project(s,{tick.right.x,tick.right.y,tick.right.z},w,h,chosenLabel);
            for(size_t i=0;i<ticks.size();++i){
                const auto& tick=ticks[i];
                if(i&&tick.meters==ticks[i-1].meters+1)stroke(ticks[i-1].center,tick.center,minor);
                stroke(tick.left,tick.right,tick.selected?selected:tick.major?major:minor);
                POINT label{};
                if(!(tick.major||tick.selected)||!project(s,{tick.right.x,tick.right.y,tick.right.z},w,h,label))continue;
                if(!tick.selected&&haveChosen&&std::hypot(float(label.x-chosenLabel.x),float(label.y-chosenLabel.y))<50)continue;
                if(!tick.selected&&haveLabel&&std::hypot(float(label.x-previousLabel.x),float(label.y-previousLabel.y))<40)continue;
                wchar_t text[40]{};
                if(std::abs(tick.meters-std::round(tick.meters))<.01f)swprintf(text,40,L"%.0f м",tick.meters);
                else swprintf(text,40,L"%.1f м",tick.meters);
                const int count=lstrlenW(text),x=label.x+6,y=label.y-9;
                SetTextColor(dc,RGB(10,12,16));TextOutW(dc,x-1,y,text,count);TextOutW(dc,x+1,y,text,count);
                TextOutW(dc,x,y-1,text,count);TextOutW(dc,x,y+1,text,count);
                SetTextColor(dc,tick.selected?RGB(255,198,85):RGB(225,248,255));TextOutW(dc,x,y,text,count);
                previousLabel=label;haveLabel=true;
            }
            if(saved)RestoreDC(dc,saved);
            if(clipped)RestoreDC(dc,clipped);
            DeleteObject(dark);DeleteObject(minor);DeleteObject(major);DeleteObject(selected);
        }
