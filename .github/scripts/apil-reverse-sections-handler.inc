        }else if(parts.size()>=2&&parts[0]==L"reverseSection"&&parts[1]==L"save"){
            const auto token=parts.size()==8?parts[7]:L"",id=parts.size()>2?parts[2]:L"";
            auto reply=[&](const std::wstring& error){
                std::wostringstream packet;packet<<L"{\"reverseSectionSaved\":{\"token\":"<<jsonString(token)<<L",\"id\":"<<jsonString(id);
                if(!error.empty())packet<<L",\"error\":"<<jsonString(error);
                packet<<L"}}";webUi.send(packet.str());
            };
            if(parts.size()!=8||token.empty()||token.size()>64){reply(L"Недопустимый участок заднего хода.");return;}
            if(mode!=Mode::Idle||overlay.selecting()||gpsDriving||selectedRoute>=routeCatalog.entries.size()||
               id!=std::wstring(routeCatalog.entries[selectedRoute].id.begin(),routeCatalog.entries[selectedRoute].id.end())){
                reply(L"Останови проезд и выбери сохранённый маршрут.");return;
            }
            size_t from=0,to=0;float unusedSpeed=0;bool unusedIgnore=false;
            if((parts[5]!=L"-1"&&parts[5]!=L"1")||
               !parseSectionEdit(parts[3],parts[4],L"0",L"0",parts[6],route.size(),from,to,unusedSpeed,unusedIgnore)){
                reply(L"Маршрут изменился. Выдели участок заново.");return;
            }
            auto edited=route;
            if(!editReverseRouteSection(edited,from,to,parts[5]==L"-1"?-1:1)||
               !routeCatalog.writeSectionSettings(selectedRoute,edited)){
                reply(L"Не удалось сохранить направление участка.");return;
            }
            route=std::move(edited);applyRecordedPace();routeManuallySelected=true;++routeVisualRevision;
            message=parts[5]==L"-1"?L"Задний ход сохранён на выделенном участке.":L"Передний ход восстановлен на участке.";
            updateWebState();reply(L"");return;
