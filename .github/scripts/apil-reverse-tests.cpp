#include "reverse_maneuver.hpp"
#include "route_catalog.hpp"
#include "route_correction.hpp"
#include "route_selection.hpp"
#include "driving.hpp"
#include "forward_navigation.hpp"
#include "waiting_stops.hpp"
#include "route_chain.hpp"
#include <cassert>
#include <iostream>

static bool closeEnough(float a,float b){return std::abs(a-b)<.001f;}
int main(){
    std::vector<Point> source{{0,0,10,20},{20,0,10,20},{40,0,10,20},{80,0,10,20}};
    for(auto& p:source){p.facingX=1;p.facingY=0;}
    source[1].speedLimit=8;source[1].ignoreObstacles=true;source[1].noRecordedBraking=true;
    std::vector<Point> marked;size_t at=0;
    assert(setReverseManeuver(source,0,1,5,marked,at)&&at==1&&marked.size()==4);
    assert(marked[1].reverseMeters==5&&marked[1].speedLimit==8&&marked[1].noRecordedBraking);
    std::vector<Point> expanded;
    assert(expandReverseManeuvers(marked,expanded));
    assert(expanded.size()==6&&source.size()==4&&marked.size()==4);
    assert(expanded[1].maneuverLeg==3&&!expanded[1].noRecordedBraking&&!expanded[1].ignoreObstacles);
    assert(expanded[2].maneuverLeg==1&&expanded[2].direction==-1&&closeEnough(expanded[2].x,15));
    assert(expanded[3].maneuverLeg==2&&expanded[3].direction==1&&closeEnough(expanded[3].x,20));
    assert(expanded[2].speedLimit==1.5f&&expanded[3].speedLimit==1.5f);
    assert(nextStop(expanded,1)==1&&nextStop(expanded,2)==2&&nextStop(expanded,3)==3);
    assert(nextStop(expanded,4)==SIZE_MAX);
    assert(straightManeuverEdge(expanded,1)&&straightManeuverEdge(expanded,2));
    assert(!straightManeuverEdge(expanded,3));
    auto reverse=gearDriveOutput(expanded,1,{18,0,10,0},1,0,1,20,-1,2);
    assert(reverse.segment==1&&closeEnough(reverse.steering,0)&&reverse.targetSpeed<=1.5f&&!reverse.arrived);
    auto before=gearDriveOutput(expanded,1,{15.6f,0,10,0},1,0,.4f,20,-1,2);
    assert(!before.arrived&&before.targetSpeed>0);
    auto reached=gearDriveOutput(expanded,1,{15.2f,0,10,0},1,0,.1f,20,-1,2);
    assert(reached.arrived);
    auto forward=gearDriveOutput(expanded,2,{17,0,10,0},1,0,1,20,1,3);
    assert(forward.segment==2&&closeEnough(forward.steering,0)&&forward.targetSpeed<=1.5f);
    assert(rebaseReverseManeuver(expanded,1,{20.2f,.1f,10,0},0,1));
    assert(closeEnough(expanded[2].x,20.2f)&&closeEnough(expanded[2].y,-4.9f));
    assert(closeEnough(expanded[3].x,20.2f)&&closeEnough(expanded[3].y,.1f));
    assert(!rebaseReverseManeuver(expanded,0,{0,0,10,0},1,0));
    RadarBox waiting{20,0,10,1,0,1,1,1,WAIT_OBJECT};
    assert(suppressWaitingStops(expanded,0,&waiting,1)==0);
    assert(expanded[1].waitMs>=600&&expanded[2].waitMs>=600&&expanded[3].waitMs>=600);
    NavigationScene clear(nullptr,0,10,.4f,1);
    NavPose car{20.2f,.1f,10,3.14159265359f};
    assert(clear.routeClear(car,expanded,1,2,10));
    RadarBox blocker{20.2f,-2.5f,10,0,1,.6f,.6f,1,0};
    NavigationScene blocked(&blocker,1,10,.4f,1);
    assert(!blocked.routeClear(car,expanded,1,2,10));
    levelStraightManeuverEdge(expanded,1,12);
    auto grade=gearDriveOutput(expanded,1,{20.2f,-1,12,0},0,1,1,20,-1,2);
    assert(grade.error<.01f&&!grade.arrived);
    assert(marked[1].z==10);

    // Exercise the existing route follower through the complete stop / reverse /
    // stop / return / stop sequence, including the overlapping route geometry.
    assert(expandReverseManeuvers(marked,expanded));
    Point simulated{0,0,10,0};size_t segment=0,stopAt=nextStop(expanded,1);
    unsigned stops=0,reverseSteps=0;float reverseOrigin=0,reverseEnd=0;
    for(unsigned tick=0;tick<20000&&!(stops==3&&simulated.x>40);++tick){
        const int gear=expanded[std::min(segment+1,expanded.size()-1)].direction;
        auto output=gearDriveOutput(expanded,segment,simulated,1,0,simulated.speed,10,gear,stopAt,true,4,1.5f);
        segment=output.segment;
        if(output.arrived){
            assert(stopAt<expanded.size());
            simulated.speed=0;
            if(stops==0){reverseOrigin=simulated.x;assert(rebaseReverseManeuver(expanded,stopAt,simulated,1,0));}
            if(stops==1)reverseEnd=simulated.x;
            if(stops==2)assert(std::abs(simulated.x-reverseOrigin)<.36f);
            ++stops;segment=stopAt;stopAt=nextStop(expanded,stopAt+1);continue;
        }
        simulated.speed=output.targetSpeed;
        simulated.x+=float(gear)*simulated.speed*.03f;
        if(gear<0)++reverseSteps;
    }
    assert(stops==3&&reverseSteps>0&&simulated.x>40);
    assert(std::abs(reverseOrigin-reverseEnd-5)<.36f);

    source[1].enterCount=2;source[1].waitMs=1200;source[1].reverseMeters=7;
    std::vector<Point> inserted;
    assert(setReverseManeuver(source,0,.5f,3,inserted,at)&&at==1&&inserted.size()==5);
    assert(closeEnough(inserted[1].x,10)&&inserted[1].reverseMeters==3&&inserted[1].enterCount==0&&inserted[1].waitMs==0);
    assert(inserted[2].reverseMeters==7&&inserted[2].enterCount==2&&inserted[2].waitMs==1200);
    assert(!setReverseManeuver(source,0,.5f,0,inserted,at));
    assert(!setReverseManeuver(source,0,0,.5f,inserted,at));
    assert(!setReverseManeuver(source,0,0,101,inserted,at));
    auto anchored=routeAnchor(source,{0,.5f,0,0,0,true});assert(anchored.reverseMeters==0);
    RouteInputs timing,correctedInput;std::vector<Point> corrected;
    assert(correctRouteGeometry(source,timing,0,.5f,0,1,false,25,corrected,correctedInput));
    assert(std::count_if(corrected.begin(),corrected.end(),[](const Point& p){return p.reverseMeters>0;})==1);
    assert(correctionGeometryStamp(source)!=correctionGeometryStamp(marked));
    auto reversed=returnRoute(source);
    assert(std::count_if(reversed.begin(),reversed.end(),[](const Point& p){return p.reverseMeters>0;})==1);
    std::vector<Point> prefix{source[0],source[1]},suffix{source[1],source[2]},joined;
    suffix[0].reverseMeters=8;
    assert(!mergeRoutePoints(prefix,suffix,joined));
    suffix[0].reverseMeters=7;
    assert(mergeRoutePoints(prefix,suffix,joined)&&joined[1].reverseMeters==7);

    auto directory=std::filesystem::temp_directory_path()/
        ("apil-reverse-tests-"+std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()));
    RouteCatalog catalog;catalog.open(directory);assert(catalog.add(source,"Reverse maneuver"));
    RouteCatalog reopened;reopened.open(directory);assert(reopened.entries.size()==1);
    assert(reopened.entries[0].points[1].reverseMeters==7);
    assert(reopened.entries[0].points[1].enterCount==2&&reopened.entries[0].points[1].noRecordedBraking);
    auto old=source;for(auto& p:old)p.reverseMeters=0;
    assert(writeRoute(directory/"legacy.txt",old));
    std::vector<Point> loaded;assert(loadRoute(directory/"legacy.txt",loaded));assert(!hasReverseManeuvers(loaded));
    assert(setReverseManeuver(source,0,1,0,marked,at));assert(!hasReverseManeuvers(marked));
    for(float meters:{1.f,1.5f,5.f,20.f,100.f}){
        assert(setReverseManeuver(old,0,1,meters,marked,at));assert(expandReverseManeuvers(marked,expanded));
        assert(closeEnough(distance(expanded[1],expanded[2]),meters));assert(closeEnough(distance(expanded[2],expanded[3]),meters));
    }
    std::filesystem::remove_all(directory);
    std::cout<<"Reverse maneuver: persistence, insertion, straight back/return, gear stops, precision, obstacles and metadata checks passed\n";
}
