        }else if(parts.size()>=2&&parts[0]==L"reverse"&&parts[1]==L"set"){
            const std::wstring token=parts.size()==8?parts[7]:L"",id=parts.size()>2?parts[2]:L"";
            auto reply=[&](const std::wstring& error,size_t index=0){
                std::wostringstream packet;packet<<L"{\"reverseManeuver\":{\"token\":"<<jsonString(token)<<L",\"id\":"<<jsonString(id);
                if(!error.empty())packet<<L",\"error\":"<<jsonString(error);
                else packet<<L",\"point\":"<<index;
                packet<<L"}}";webUi.send(packet.str());
            };
            if(parts.size()!=8||token.empty()||token.size()>64){reply(L"Недопустимый запрос манёвра.");return;}
            if(mode!=Mode::Idle||overlay.selecting()||gpsDriving||selectedRoute>=routeCatalog.entries.size()||
               id!=std::wstring(routeCatalog.entries[selectedRoute].id.begin(),routeCatalog.entries[selectedRoute].id.end())){
                reply(L"Останови проезд и выбери сохранённый маршрут.");return;
            }
            size_t edge=0,count=0,index=0;float t=0,meters=0;
            try{
                size_t used=0;
                if(parts[3].empty()||parts[3].find_first_not_of(L"0123456789")!=std::wstring::npos||
                   parts[6].empty()||parts[6].find_first_not_of(L"0123456789")!=std::wstring::npos)throw 0;
                edge=std::stoull(parts[3]);count=std::stoull(parts[6]);
                t=std::stof(parts[4],&used);if(used!=parts[4].size())throw 0;
                meters=std::stof(parts[5],&used);if(used!=parts[5].size())throw 0;
            }catch(...){reply(L"Укажи расстояние от 1 до 100 метров.");return;}
            std::vector<Point> edited;
            if(count!=route.size()||!setReverseManeuver(route,edge,t,meters,edited,index)){
                reply(L"Точка изменилась или расстояние недопустимо. Выбери точку ещё раз (1–100 м).");return;
            }
            if(!routeCatalog.writeSectionSettings(selectedRoute,edited)){reply(L"Не удалось сохранить манёвр.");return;}
            route=std::move(edited);applyRecordedPace();++routeVisualRevision;
            message=meters>0?L"Манёвр задним ходом сохранён.":L"Манёвр задним ходом удалён.";
            updateWebState();reply(L"",index);return;
