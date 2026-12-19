// Test the exported numerical routine without browser access or a DOM.
import {readFileSync} from "node:fs";
import {strict as assert} from "node:assert";
import vm from "node:vm";
const src=readFileSync("gridmargin/twin.html","utf8").split("<script>")[1].split("</script>")[0];
new vm.Script(src.replace("__DATA__","[]"));
const fn=src.slice(src.indexOf("const abs="),src.indexOf("function chart"));
const simulate=vm.runInNewContext(fn+";simulate");
const m=JSON.parse(readFileSync("examples/harbor.json","utf8"));
const [v,a]=simulate(m,[[4200,1200],[7200,1900],[3300,900],[77700,2700],[32500,2600],[4800,900]]);
assert.ok(Math.abs(v[3]-945.220699)<.00001 && Math.abs(a[0]-86.633342)<.00001);
console.log("Twin AC point",v[3],a[0]);
