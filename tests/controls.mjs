// Logic-level test of the exported controls, with only the DOM properties they consume.
import {readFileSync} from 'node:fs';
import {strict as assert} from 'node:assert';
import vm from 'node:vm';
const h=readFileSync(process.argv[2],'utf8');
const nodes=new Map();
function element(id){
 if(nodes.has(id)) return nodes.get(id);
 const opts=id==='mode'?['independent','coordinated']:[];
 const e={options:opts,value:opts[0],add(o){this.options.push(o.value)},
 set selectedIndex(i){this.value=this.options[i]},
 set innerHTML(s){this.markup=s;if(id==='knobs')for(const [,k,v] of s.matchAll(/id="(x\d+)" type="range" value="(\d+)"/g))element(k).value=v}};
 nodes.set(id,e);
 return e
}
const document={getElementById:element};
const Option=class{constructor(_,value){this.value=value}};
vm.runInNewContext(h.split('<script>')[1].split('</script>')[0],{document,Option});
assert.equal(element('low').textContent,'945.22 V');
assert.equal(element('status').className,'bad');
element('apply').onclick();
assert.equal(element('cap').textContent,'28 kW');
assert.equal(element('status').className,'');
element('mode').selectedIndex=1;
document.oninput({target:{id:'mode'}});
assert.equal(element('cap').textContent,'60 kW');
element('plans').onclick({target:{closest:()=>({dataset:{plan:'both'}})}});
assert.equal(element('cap').textContent,'88 kW');
element('period').selectedIndex=1;
document.oninput({target:{id:'period'}});
assert.match(element('energy').textContent,/kWh/);
element('reset').onclick();
assert.equal(element('peak').textContent,'105.7%');
console.log('Twin controls passed');
