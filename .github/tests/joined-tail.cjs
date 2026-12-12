const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path');
const source=fs.readFileSync(path.join(process.env.APIL_SOURCE,'ui/route-editor.js'),'utf8');
const math=source.split('// JOINED_TAIL_BEGIN')[1].split('// JOINED_TAIL_END')[0],c={};vm.createContext(c);vm.runInContext(math+';this.trim=trimJoinedTail;',c);
const p=(x,y=0,z=1,dir=1)=>[x,y,z,dir,0,0,0],lap=[p(0),p(100),p(100,100),p(0,100),p(0)];
assert.equal(c.trim(lap.concat(lap.slice(1))).length,5);
assert.equal(c.trim(lap.concat([p(40),p(80)])).length,5);
const shifted=lap.slice(0,-1).concat([p(0,2),p(20,2),p(40),p(80)]);assert.equal(c.trim(shifted).length,5);
assert.equal(c.trim(lap.concat([p(40),p(80,20)])).length,7);
assert.equal(c.trim(lap.concat([p(40),p(41,10),p(42),p(80)])).length,9);
assert.equal(c.trim(lap).length,5);
assert.equal(c.trim([p(0),p(0),p(200),p(300)]).length,4);
assert.equal(c.trim(lap.concat([p(0,-100),p(100,-100)])).length,7);
assert.equal(c.trim(lap.concat([p(100,0,1,-1)])).length,6);
assert.equal(c.trim(lap.concat(lap.slice(1)),5).length,9);
if(process.env.APIL_TAIL_FIXTURE){const f=JSON.parse(fs.readFileSync(process.env.APIL_TAIL_FIXTURE,'utf8')),a=c.trim(f.source);assert.equal(a.length,f.expected);assert.ok(Math.hypot(a[0][0]-a.at(-1)[0],a[0][1]-a.at(-1)[1],a[0][2]-a.at(-1)[2])<.01);}
console.log('PASS: joined tail preview trims full/partial repeats and preserves distinct, reverse and seam-bounded continuations');
