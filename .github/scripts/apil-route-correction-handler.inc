        }else if(parts.size()>=2&&parts[0]==L"route"&&(parts[1]==L"correctionPreview"||parts[1]==L"correct")){
            const bool preview=parts[1]==L"correctionPreview";
            const std::wstring token=parts.size()>3?parts[3]:L"";
            auto reply=[&](const std::wstring& error,const std::vector<Point>* points=nullptr){
                std::wostringstream packet;packet<<std::setprecision(9)<<L"{\"routeCorrection\":{\"token\":"<<jsonString(token)
                    <<L",\"kind\":"<<jsonString(preview?L"preview":L"saved");
                if(!error.empty())packet<<L",\"error\":"<<jsonString(error);
                if(points){packet<<L",\"points\":[";bool comma=false;
                    for(const auto& p:*points){if(comma)packet<<L",";comma=true;
                        packet<<L"["<<p.x<<L","<<p.y<<L","<<p.z<<L","<<p.speedLimit*3.6f<<L","<<(p.ignoreObstacles?1:0)<<L","<<(p.noRecordedBraking?1:0)<<L"]";}
                    packet<<L"]";
                }
                packet<<L"}}";webUi.send(packet.str());
            };
            if((preview&&parts.size()!=4)||(!preview&&parts.size()!=11)||token.empty()||token.size()>64){reply(L"Недопустимый запрос корректировки.");return;}
            if(mode!=Mode::Idle||overlay.selecting()||gpsDriving||selectedRoute>=routeCatalog.entries.size()){
                reply(L"Останови запись, проезд и выбор точки перед корректировкой.");return;
            }
            const auto& saved=routeCatalog.entries[selectedRoute];
            const std::wstring id(saved.id.begin(),saved.id.end());
            if(parts[2]!=id){reply(L"Маршрут изменился. Включи корректировку заново.");return;}
            auto source=inputEnterMarkers(saved.points,saved.input);
            if(preview){
                routeManuallySelected=true;routeCorrectionSession={token,id,routeVisualRevision};reply(L"",&source);return;
            }
            if(routeCorrectionSession.token!=token||routeCorrectionSession.id!=id||routeCorrectionSession.revision!=routeVisualRevision){
                reply(L"Маршрут изменился. Правка не сохранена. Включи корректировку заново.");return;
            }
            auto number=[](const std::wstring& text,float& value){
                try{size_t count=0;value=std::stof(text,&count);return count==text.size()&&std::isfinite(value);}catch(...){return false;}
            };
            float edge=0,t=0,dx=0,dy=0,radius=0,count=0;
            if(!number(parts[4],edge)||edge<0||std::floor(edge)!=edge||edge>=float(source.size()-1)||
               !number(parts[5],t)||!number(parts[6],dx)||!number(parts[7],dy)||
               parts[8]!=L"local"||!number(parts[9],radius)||!number(parts[10],count)||count!=float(source.size())){
                reply(L"Недопустимые параметры корректировки.");return;
            }
            std::vector<Point> edited;RouteInputs input;
            if(!correctRouteGeometry(source,saved.input,size_t(edge),t,dx,dy,parts[8]==L"whole",radius,edited,input)){
                reply(L"Не удалось применить корректировку: проверь величину смещения и количество точек.");return;
            }
            if(!routeCatalog.replaceGeometry(selectedRoute,edited,input)){
                reply(L"Не удалось сохранить маршрут. Исходная геометрия сохранена.");return;
            }
            routeInputs=routeCatalog.entries[selectedRoute].input;route=routeCatalog.entries[selectedRoute].points;applyRecordedPace();
            observedPassages.clear();grid.clear();detour.clear();forwardDetour.reset();lastGrid=0;
            ++routeVisualRevision;routeCorrectionSession={};
            message=L"Корректировка маршрута сохранена.";updateWebState();reply(L"",&route);return;
