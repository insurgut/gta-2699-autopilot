        }else if(parts.size()>=2&&parts[0]==L"route"&&parts[1]==L"mergeChain"){
            const std::wstring token=parts.size()>2?parts[2]:L"";
            static std::wstring lastChainToken,lastChainReply;
            if(!token.empty()&&token==lastChainToken){webUi.send(lastChainReply);return;}
            auto reply=[&](const std::wstring& error,const std::wstring& id=L""){
                std::wostringstream packet;
                packet<<L"{\"routeChainSaved\":{\"token\":"<<jsonString(token);
                if(!error.empty())packet<<L",\"error\":"<<jsonString(error);
                else packet<<L",\"id\":"<<jsonString(id);
                packet<<L"}}";
                if(error.empty()){lastChainToken=token;lastChainReply=packet.str();}
                webUi.send(packet.str());
            };
            if(parts.size()<9||parts.size()>37||(parts.size()-5)%4!=0||token.empty()||token.size()>64){
                reply(L"Недопустимая цепочка: выбери от 1 до 8 склеек.");return;
            }
            if(mode!=Mode::Idle||overlay.selecting()||gpsDriving){reply(L"Сначала останови запись, проезд и выбор точки.");return;}
            auto indexFor=[&](const std::wstring& id){
                for(size_t i=0;i<routeCatalog.entries.size();++i){
                    const auto& value=routeCatalog.entries[i].id;
                    if(std::wstring(value.begin(),value.end())==id)return i;
                }
                return SIZE_MAX;
            };
            auto number=[](const std::wstring& text,size_t& value){
                if(text.empty()||text.find_first_not_of(L"0123456789")!=std::wstring::npos)return false;
                try{auto n=std::stoull(text);if(n>100000)return false;value=size_t(n);return true;}catch(...){return false;}
            };
            size_t current=indexFor(parts[3]),firstCount=0;
            if(current==SIZE_MAX||!number(parts[4],firstCount)){reply(L"Исходный маршрут не найден.");return;}
            const auto& first=routeCatalog.entries[current];
            RouteChainDraft chain;chain.points=inputEnterMarkers(first.points,first.input);
            if(chain.points.size()!=firstCount){reply(L"Маршрут изменился. Открой отладку заново.");return;}
            std::vector<size_t> sources{current};
            for(size_t at=5;at<parts.size();at+=4){
                size_t exit=0,entry=0,count=0,target=indexFor(parts[at+1]);
                if(target==SIZE_MAX||target==current||!number(parts[at],exit)||!number(parts[at+2],entry)||!number(parts[at+3],count)){
                    reply(L"Недопустимые точки склейки.");return;
                }
                const auto& saved=routeCatalog.entries[target];
                auto points=inputEnterMarkers(saved.points,saved.input);
                if(points.size()!=count){reply(L"Маршрут изменился. Открой отладку заново.");return;}
                if(!chain.append(exit,points,entry)){
                    reply(L"Стык недопустим или удаляет предыдущую склейку. Выбери следующие точки по направлению движения.");return;
                }
                sources.push_back(target);current=target;
            }
            bool allEnabled=true,anyAvailable=false;
            WaitingMarkers waits;
            for(const auto index:sources){
                const auto pace=routeCatalog.entries[index].input.pace;
                allEnabled=allEnabled&&pace==RecordedPace::Enabled;
                anyAvailable=anyAvailable||pace!=RecordedPace::Unavailable;
                WaitingMarkers from;auto path=routeCatalog.file(index);path+=L".waiting";
                from.load(path,[](uint32_t model){return passability(model)==WAIT_OBJECT;});
                for(const auto& marker:from.entries){
                    const bool duplicate=std::any_of(waits.entries.begin(),waits.entries.end(),[&](const auto& old){return old.model==marker.model&&distance(old.pose,marker.pose)<.25f;});
                    if(!duplicate)waits.entries.push_back(marker);
                }
            }
            if(waits.entries.size()>4096){reply(L"Слишком много объектов ожидания.");return;}
            RouteInputs input;
            input.pace=allEnabled?RecordedPace::Enabled:anyAvailable?RecordedPace::Disabled:RecordedPace::Unavailable;
            const auto endpoints=routeCatalog.entries[current].endpoints;
            if(!routeCatalog.add(chain.points,routeCatalog.nextJoinedRouteName(),0,&input)){
                reply(L"Не удалось сохранить склеенный маршрут.");return;
            }
            const size_t index=routeCatalog.entries.size()-1;
            auto waitPath=routeCatalog.file(index);waitPath+=L".waiting";
            if(!routeCatalog.setEndpointSettings(index,endpoints)||!waits.save(waitPath)){
                routeCatalog.erase(index);reply(L"Не удалось сохранить настройки. Исходные маршруты сохранены.");return;
            }
            const auto id=routeCatalog.entries[index].id;
            routeManuallySelected=true;selectSavedRoute(index);
            message=L"Склеенный маршрут сохранён. Склеек: "+std::to_wstring(chain.seams.size())+L".";
            updateWebState();reply(L"",std::wstring(id.begin(),id.end()));return;
