        }else if(parts.size()>=2&&parts[0]==L"section"&&(parts[1]==L"save"||parts[1]==L"reset")){
            const bool reset=parts[1]==L"reset";
            const size_t expected=reset?7:9;
            const std::wstring token=parts.size()==expected?parts.back():L"";
            const std::wstring id=parts.size()>2?parts[2]:L"";
            auto reply=[&](const std::wstring& error){
                std::wostringstream packet;
                packet<<L"{\"sectionEdit\":{\"token\":"<<jsonString(token)<<L",\"id\":"<<jsonString(id);
                if(!error.empty())packet<<L",\"error\":"<<jsonString(error);
                packet<<L"}}";webUi.send(packet.str());
            };
            if(parts.size()!=expected||token.empty()||token.size()>64){reply(L"Недопустимый запрос сохранения участка.");return;}
            if(mode!=Mode::Idle||overlay.selecting()||selectedRoute>=routeCatalog.entries.size()||
               id!=std::wstring(routeCatalog.entries[selectedRoute].id.begin(),routeCatalog.entries[selectedRoute].id.end())){
                reply(L"Сначала останови проезд и выбери маршрут.");return;
            }
            size_t a=0,b=0;float kmh=0;bool ignore=false;
            if(!parseSectionEdit(parts[3],parts[4],reset?L"0":parts[5],reset?L"0":parts[6],
                                 parts[reset?5:7],route.size(),a,b,kmh,ignore)){
                reply(L"Недопустимые параметры участка.");return;
            }
            auto edited=route;
            if(!editRouteSection(edited,a,b,kmh,ignore,!reset&&parts[6]==L"keep")){
                reply(L"Недопустимые параметры участка.");return;
            }
            if(reset)for(size_t i=a+1;i<=b+1;++i)edited[i].noRecordedBraking=false;
            // Write the same geometry the editor displays, including recovered Enter markers.
            // Reset retains the route-wide pace setting, like the existing clear operation.
            const bool saved=reset?routeCatalog.writeSectionSettings(selectedRoute,edited):routeCatalog.update(selectedRoute,edited);
            if(!saved){reply(L"Не удалось сохранить участок.");return;}
            route=std::move(edited);routeInputs.pace=routeCatalog.entries[selectedRoute].input.pace;
            applyRecordedPace();++routeVisualRevision;
            message=reset?L"Настройки участка удалены.":L"Параметры участка сохранены.";
            // Deliver the persisted values before acknowledging this exact request.
            updateWebState();reply(L"");return;
