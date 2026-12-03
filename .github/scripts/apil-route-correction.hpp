#pragma once
#include "route.hpp"
#include <string>
struct RouteCorrectionSession {std::wstring token,id;uint64_t revision=0;};
inline RouteCorrectionSession routeCorrectionSession;
inline float correctionWeight(float arc,float center,float radius){
    const float w=std::max(0.0f,1-std::abs(arc-center)/radius);
    return w*w*(3-2*w);
}
inline bool correctRouteGeometry(const std::vector<Point>& source,const RouteInputs& input,
    size_t segment,float t,float dx,float dy,bool whole,float radius,
    std::vector<Point>& out,RouteInputs& outInput){
    if(source.size()<2||source.size()>100000||segment>=source.size()-1||!std::isfinite(t)||t<0||t>1||
       !std::isfinite(dx)||!std::isfinite(dy)||std::abs(dx)>10000||std::abs(dy)>10000||
       !std::isfinite(radius)||radius<5||radius>500||!validInputs(input))return false;
    std::vector<float> arcs(source.size(),0);
    for(size_t i=1;i<source.size();++i)arcs[i]=arcs[i-1]+distance(source[i-1],source[i]);
    const float center=arcs[segment]+(arcs[segment+1]-arcs[segment])*t;
    std::vector<Point> points;std::vector<float> sampleArcs;
    for(size_t i=0;i<source.size();++i){
        points.push_back(source[i]);sampleArcs.push_back(arcs[i]);
        if(whole||i+1>=source.size()||arcs[i+1]-arcs[i]<.0001f)continue;
        for(float offset:{-radius,-radius*.5f,0.0f,radius*.5f,radius}){
            const float arc=center+offset;
            if(arc<=arcs[i]+.0001f||arc>=arcs[i+1]-.0001f)continue;
            const float f=(arc-arcs[i])/(arcs[i+1]-arcs[i]);
            auto point=source[i+1];const auto& a=source[i];
            point.x=a.x+(point.x-a.x)*f;point.y=a.y+(point.y-a.y)*f;point.z=a.z+(point.z-a.z)*f;
            point.speed=a.speed+(point.speed-a.speed)*f;point.waitMs=0;point.enterCount=0;
            point.startHalfWidth=0;point.startHalfLength=0;
            points.push_back(point);sampleArcs.push_back(arc);
        }
    }
    if(points.size()>100000)return false;
    for(size_t i=0;i<points.size();++i){
        const float weight=whole?1:correctionWeight(sampleArcs[i],center,radius);
        points[i].x+=dx*weight;points[i].y+=dy*weight;
        if(!valid(points[i]))return false;
    }
    auto timing=input;
    std::vector<float> anchorArcs(input.anchors.size(),0);
    for(size_t i=1;i<anchorArcs.size();++i)anchorArcs[i]=anchorArcs[i-1]+distance(input.anchors[i-1].pose,input.anchors[i].pose);
    for(size_t i=0;i<timing.anchors.size();++i){
        const float arc=anchorArcs.back()>.001f?anchorArcs[i]*arcs.back()/anchorArcs.back():0;
        const float weight=whole?1:correctionWeight(arc,center,radius);
        timing.anchors[i].pose.x+=dx*weight;timing.anchors[i].pose.y+=dy*weight;
    }
    if(timing.pace!=RecordedPace::Unavailable)timing.pace=RecordedPace::Disabled;
    if(!validInputs(timing))return false;
    out=std::move(points);outInput=std::move(timing);return true;
}
