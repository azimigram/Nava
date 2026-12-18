/* Run with node tests/extension.test.js. No browser, network or npm packages. */
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const read = name => fs.readFileSync(path.join(__dirname, "../extension", name), "utf8");
const manifest = JSON.parse(read("manifest.json"));
for (const file of [...Object.values(manifest.icons), manifest.background.service_worker, manifest.action.default_popup]) {
  assert.ok(read(file).length);
}

const id = "aqz-KE-bpKQ";
const videoId = vm.runInNewContext(read("youtube.js") + "\nvideoId", {URL});
for (const prefix of ["www.youtube.com/watch?v=", "youtu.be/", "youtube.com/shorts/",
                      "m.youtube.com/watch?v=", "music.youtube.com/watch?v=",
                      "youtube.com/live/", "youtube.com/embed/"]) {
  assert.equal(videoId("https://" + prefix + id), id);
}
for (const url of ["javascript:alert(1)", "https://youtube.com.example/watch?v=" + id,
                  "https://youtube.com/watch?v=bad", "https://youtube.com@invalid.com/watch?v=" + id,
                  "https://youtube.com/playlist?list=" + id]) {
  assert.equal(videoId(url), null);
}

const session = {};
let listener, sent, respond, disconnect;
const chrome = {
  runtime: {
    id: "test",
    onMessage: {addListener(fn) {listener=fn;}},
    connectNative(host) {
      assert.equal(host, "ir.nava.python_download");
      return {
        onMessage: {addListener(fn){respond=fn;}},
        onDisconnect: {addListener(fn){disconnect=fn;}},
        postMessage(msg){sent=msg;}
      };
    }
  },
  storage: {session: {
    set(obj){Object.assign(session,obj);},
    remove(key){delete session[key];}
  }},
  action: {setBadgeText(){},setBadgeBackgroundColor(){}}
};
vm.runInNewContext(read("worker.js"), {chrome});
function call(msg) {
  let result;
  listener(msg,{id:"test"},r=>{result=r;});
  return result;
}
const req = {action:"start",id,title:"Example",format:"mp4",quality:720};
assert(call({action:"choose"}));
assert(!call(req));
respond({state:"location", custom:true, path:"/test"});
disconnect();
assert.equal(session.location.path,"/test");
assert(!session.choosing);
assert(!call({...req,quality:400}));
assert(call(req));
assert.equal(sent.action,"download");
assert(!call(req));
assert(!call({action:"choose"}));
respond({state:"download",percent:40});
assert.equal(session.job.percent,40);
call({action:"cancel"});
assert.equal(sent.action,"cancel");
respond({state:"cancelled"});
disconnect();
assert.equal(session.job.state,"cancelled");
assert(call(req));
respond({state:"done",file:"example.mp4"});
disconnect();
assert.equal(session.job.state,"done");
assert(call({action:"clear"}));
assert(!session.job);
assert(call(req));
disconnect();
assert.equal(session.job.code,"setup");
console.log("Passed extension assets, URL, folder, progress, cancellation and disconnect tests.");
