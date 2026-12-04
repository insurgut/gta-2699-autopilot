#include "reverse_control.hpp"
#include "reverse_ruler.hpp"
#include <cassert>
#include <iostream>

static bool closeEnough(float a,float b){return std::abs(a-b)<.001f;}
int main(){
    std::vector<Point> source{{0,0,10,20},{10,0,10,20},{20,0,10,20}};
    source[1].reverseMeters=8;source[1].facingX=1;
    std::vector<Point> points;assert(expandReverseManeuvers(source,points));
    auto output=straightManeuverOutput(points,1,{8,0,10,0},1,0,1,100);
    assert(output.segment==1&&closeEnough(output.steering,0)&&closeEnough(output.targetSpeed,3));
    // Future main-route points, a return overlapping the reverse leg, recorded
    // pace and custom speed caps have no influence on the dedicated maneuver.
    auto unrelated=points;
    unrelated[0].x=-999;unrelated[0].speedLimit=.1f;
    for(size_t i=3;i<unrelated.size();++i){unrelated[i].x=1000;unrelated[i].y=1000;unrelated[i].speedLimit=.1f;unrelated[i].followRecordedSpeed=true;unrelated[i].speed=.1f;}
    auto same=straightManeuverOutput(unrelated,1,{8,0,10,0},1,0,1,100);
    assert(same.segment==output.segment&&closeEnough(same.steering,output.steering)&&closeEnough(same.targetSpeed,output.targetSpeed));

    // The old 90% launch demand releases S every 160 ms. Model a gearbox that
    // needs 300 ms of continuous input: it never engages with that old demand.
    unsigned oldHeld=0,oldLongest=0;
    for(unsigned i=0;i<300;++i){
        const float phase=float((i*10)%160)/160;
        if(phase<routeThrottleDuty(0,1.5f,1.5f,false))oldHeld+=10;else oldHeld=0;
        oldLongest=std::max(oldLongest,oldHeld);
    }
    assert(oldLongest<300);
    ManeuverPedalLatch pedals;
    for(unsigned i=0;i<100;++i){const auto p=pedals.update(-1,0,0,3,8);assert(p.gas&&!p.brake);}
    auto coast=pedals.update(-1,3.3f,-3.3f,3,8);assert(!coast.gas&&!coast.brake);
    auto braking=pedals.update(-1,3,-3,.8f,1);assert(!braking.gas&&braking.brake);
    auto traffic=pedals.update(-1,3,-3,1,20,true);assert(!traffic.gas&&traffic.brake);
    pedals.reset();

    // Drive both legs with inertia, drag and a delayed neutral-to-drive gear
    // engagement. This tests actual pedal decisions, not instantaneous target speed.
    Point car{10,0,10,0};size_t segment=1;int gear=-1;unsigned stops=0,held=0;
    float speed=0,maxSpeed=0,elapsed=0,reverseEnd=0;
    for(unsigned tick=0;tick<6000&&stops<2;++tick){
        const auto drive=straightManeuverOutput(points,segment,car,1,0,speed,100);
        const auto geometry=straightManeuverGeometry(points,segment,car);
        if(drive.arrived){
            speed=0;held=0;pedals.reset();
            if(stops==0){reverseEnd=car.x;segment=2;gear=1;}++stops;continue;
        }
        const auto p=pedals.update(gear,speed,speed*gear,drive.targetSpeed,geometry.remaining);
        assert(!(p.gas&&p.brake));
        if(p.brake)assert(geometry.remaining<=speed*speed/3.2f+.8f);
        held=p.gas?held+10:0;
        const bool engaged=speed>.05f||held>=300;
        const float acceleration=(p.gas&&engaged?3.f:0.f)-(p.brake?7.f:0.f)-.22f*speed;
        speed=std::max(0.f,speed+acceleration*.01f);
        car.x+=gear*speed*.01f;car.speed=speed;
        maxSpeed=std::max(maxSpeed,speed);elapsed+=.01f;
    }
    assert(stops==2&&maxSpeed>2&&elapsed<25);
    assert(std::abs(reverseEnd-2)<.36f&&std::abs(car.x-10)<.36f);

    const Point origin{10,10,10,0};
    for(float meters:{1.f,5.f,7.5f,20.f,100.f}){
        const auto ticks=reverseRulerTicks(origin,1,0,2,meters);assert(!ticks.empty());
        assert(closeEnough(ticks[0].center.x,8)&&closeEnough(ticks[0].center.y,10));
        assert(closeEnough(ticks[0].center.z,9.35f));
        unsigned selected=0;
        for(const auto& tick:ticks){
            assert(closeEnough(8-tick.center.x,tick.meters));
            assert(closeEnough(tick.left.y+tick.right.y,20));
            if(tick.selected){assert(closeEnough(tick.meters,meters));++selected;}
        }
        assert(selected==1);
        for(size_t i=1;i<=20;++i)assert(closeEnough(distance(ticks[i-1].center,ticks[i].center),1));
    }
    auto north=reverseRulerTicks(origin,0,1,2,5);assert(closeEnough(north[5].center.y,3));
    assert(reverseRulerTicks(origin,0,0,2,5).empty());
    assert(reverseRulerTicks(origin,1,0,2,101).empty());
    std::cout<<"Reverse control/ruler passed: continuous launch, neutral delay, independent route target, coast/brake separation, complete return and rear metre geometry\n";
}
