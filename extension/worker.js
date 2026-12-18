const HOST = "ir.nava.python_download";
let port = null;
let picker = null;
function selectFolder() {
  if (picker || port) return false;
  const channel = chrome.runtime.connectNative(HOST);
  picker = channel;
  chrome.storage.session.set({choosing:true,locationError:null});
  function finish(result) {
    if (picker!==channel) return;
    picker = null;
    if (result?.state==="location") {
      chrome.storage.session.set({choosing:false,location:result,locationError:null});
    } else chrome.storage.session.set({choosing:false,locationError:result?.code||"setup"});
  }
  channel.onMessage.addListener(finish);
  channel.onDisconnect.addListener(()=>{
    const err = chrome.runtime.lastError;
    finish(null);
  });
  channel.postMessage({action:"choose"});
  return true;
}
let job = null;
const terminal = ["done","error","cancelled"];
function update(message) {
  job = {...job,...message};
  const finished = terminal.includes(job.state);
  chrome.storage.session.set({job});
  const badge = {done:"✓",error:"!",cancelled:"",prepare:"…",convert:"••",stopping:"…"};
  chrome.action.setBadgeBackgroundColor({color:job.state==="error"?"#b33448":"#3351e8"});
  chrome.action.setBadgeText({text:badge[job.state] ?? (job.percent>=0 ? job.percent+"%" : "↓")});
  if (finished) port = null;
}
function start({id,format,quality,title}) {
  if (port || picker || !/^[\w-]{11}$/.test(id) ||
      !(format==="mp3" ? [128,192,320].includes(quality) :
        format==="mp4" && [360,720,1080,2160].includes(quality))) return false;
  job = {id,format,quality,title:String(title||"").slice(0,200)};
  update({state:"prepare"});
  try {
    const channel = chrome.runtime.connectNative(HOST);
    port = channel;
    let seen = false;
    channel.onMessage.addListener(message=>{
      if (port!==channel) return;
      seen=true;
      if(job.state!=="stopping" || terminal.includes(message.state)) update(message);
    });
    channel.onDisconnect.addListener(()=>{
      const err = chrome.runtime.lastError;
      if (port===channel) update({state:"error",code:seen?"interrupted":"setup"});
    });
    channel.postMessage({action:"download",id,format,quality});
  } catch {update({state:"error",code:"setup"});}
  return true;
}
chrome.runtime.onMessage.addListener((message,sender,reply)=>{
  if (sender.id!==chrome.runtime.id) return;
  switch(message.action) {
    case "start": reply(start(message));break;
    case "cancel":
      if(port) {
        update({state:"stopping"});
        try {port.postMessage({action:"cancel"});} catch {update({state:"cancelled"});}
      }
      reply(true);break;
    case "clear":
      if (!port) {
        job=null;
        chrome.storage.session.remove("job");
        chrome.action.setBadgeText({text:""});
      }
      reply(!port);break;
    case "choose":reply(selectFolder());break;
    case "reset":
    case "location":
      if (message.action==="reset" && (port || picker)){reply(null);break;}
      chrome.runtime.sendNativeMessage(HOST,{action:message.action},result=>{
        if (chrome.runtime.lastError || !result) {reply({state:"error",code:"setup"});return;}
        if(message.action==="reset")chrome.storage.session.set({locationError:null,location:result});
        reply(result);
      });
      return true;
    case "folder":
      chrome.runtime.sendNativeMessage(HOST,{action:"folder"},result=>{
        reply(chrome.runtime.lastError ? "setup" : result?.state==="opened" ? null : result?.code||"setup");
      });
      return true;
  }
});
