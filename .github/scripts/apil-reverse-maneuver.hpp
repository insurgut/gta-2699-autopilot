#pragma once
#include "route.hpp"

inline bool validReverseMeters(float meters){
    return std::isfinite(meters)&&(meters==0||(meters>=1&&meters<=100));
}
inline bool hasReverseManeuvers(const std::vector<Point>& points){
    return std::any_of(points.begin(),points.end(),[](const Point& p){return p.reverseMeters>0;});
}
inline bool setReverseManeuver(const std::vector<Point>& source,size_t edge,float t,float meters,
                               std::vector<Point>& result,size_t& index){
    if(source.size()<2||edge>=source.size()-1||!std::isfinite(t)||t<0||t>1||!validReverseMeters(meters))return false;
    auto points=source;
    if(t<=.001f)index=edge;
    else if(t>=.999f)index=edge+1;
    else{
        if(meters==0||points.size()>=100000)return false;
        auto p=source[edge+1];const auto& a=source[edge];
        p.x=a.x+(p.x-a.x)*t;p.y=a.y+(p.y-a.y)*t;p.z=a.z+(p.z-a.z)*t;
        p.speed=a.speed+(p.speed-a.speed)*t;
        p.waitMs=p.enterCount=0;p.reverseMeters=0;p.maneuverLeg=0;
        p.startHalfWidth=p.startHalfLength=0;
        index=edge+1;points.insert(points.begin()+index,p);
    }
    points[index].reverseMeters=meters;
    const auto actions=std::count_if(points.begin(),points.end(),[](const Point& p){return p.reverseMeters>0;});
    if(points.size()+size_t(actions)*2>100000)return false;
    result=std::move(points);return true;
}

// Reverse and return are ordinary ordered route legs with compulsory stops at
// both gear changes. The saved route itself is never expanded or overwritten.
inline bool expandReverseManeuvers(const std::vector<Point>& source,std::vector<Point>& result){
    std::vector<Point> out;
    out.reserve(source.size());
    for(size_t i=0;i<source.size();++i){
        Point start=source[i];out.push_back(start);
        if(start.reverseMeters<=0)continue;
        if(!validReverseMeters(start.reverseMeters)||out.size()+2>100000)return false;
        float fx=start.facingX,fy=start.facingY;
        if(i>0){fx=(start.x-source[i-1].x)*start.direction;fy=(start.y-source[i-1].y)*start.direction;}
        else if(i+1<source.size()){fx=(source[i+1].x-start.x)*source[i+1].direction;fy=(source[i+1].y-start.y)*source[i+1].direction;}
        float length=std::hypot(fx,fy);
        if(length<.01f){fx=start.facingX;fy=start.facingY;length=std::hypot(fx,fy);}
        if(length<.01f)return false;
        fx/=length;fy/=length;
        out.back().waitMs=std::max(600u,start.waitMs);
        out.back().noRecordedBraking=false;out.back().ignoreObstacles=false;out.back().maneuverLeg=3;
        Point back=start;
        back.x-=fx*start.reverseMeters;back.y-=fy*start.reverseMeters;
        back.reverseMeters=0;back.enterCount=0;back.waitMs=600;
        back.direction=-1;back.speed=back.speedLimit=1.5f;
        back.ignoreObstacles=back.noRecordedBraking=back.followRecordedSpeed=false;
        back.facingX=fx;back.facingY=fy;back.startHalfWidth=back.startHalfLength=0;back.maneuverLeg=1;
        out.push_back(back);
        Point forward=back;forward.x=start.x;forward.y=start.y;forward.z=start.z;
        forward.direction=1;forward.maneuverLeg=2;out.push_back(forward);
    }
    if(out.size()>100000)return false;
    result=std::move(out);return true;
}
// At the stop, freeze the actual body heading and position. Both legs follow
// that same straight line, rather than replaying bends behind the route point.
inline bool rebaseReverseManeuver(std::vector<Point>& points,size_t at,Point car,float fx,float fy){
    if(at+2>=points.size()||points[at].reverseMeters<=0||points[at+1].maneuverLeg!=1||points[at+2].maneuverLeg!=2)return false;
    const float length=std::hypot(fx,fy);if(length<.5f)return false;
    fx/=length;fy/=length;const float meters=points[at].reverseMeters;
    for(size_t i=at;i<=at+2;++i){points[i].x=car.x;points[i].y=car.y;points[i].z=car.z;points[i].facingX=fx;points[i].facingY=fy;}
    points[at+1].x-=fx*meters;points[at+1].y-=fy*meters;
    return true;
}
inline bool straightManeuverEdge(const std::vector<Point>& points,size_t segment){
    return segment+1<points.size()&&(points[segment+1].maneuverLeg==1||points[segment+1].maneuverLeg==2);
}
// The game supplies the live ground height. A synthetic straight leg has no
// sampled road elevations, so track its XY line at the car's current height.
inline void levelStraightManeuverEdge(std::vector<Point>& points,size_t segment,float height){
    if(!straightManeuverEdge(points,segment)||!std::isfinite(height))return;
    points[segment].z=points[segment+1].z=height;
}
