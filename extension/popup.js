const $=id=>document.getElementById(id);
const api=chrome.runtime;
const send=(action,data={})=>api.sendMessage({action,...data});
const errors={
  setup:"برنامهٔ کمکی پیدا نشد. اسکریپت نصب نوا را برای سیستم خود دوباره اجرا کنید.",
  long:"مسیر این پوشه طولانی است. پوشه‌ای با مسیر کوتاه‌تر انتخاب کنید.",
  network:"اتصال به یوتیوب برقرار نشد. اینترنت و دسترسی مستقیم سیستم به یوتیوب را بررسی کنید.",
  login:"یوتیوب ورود یا تأیید حساب می‌خواهد. نوا فقط ویدیوهای عمومی بدون نیاز به ورود را دریافت می‌کند.",
  video:"این ویدیو در دسترس نیست یا خصوصی است.",
  denied:"یوتیوب درخواست را نپذیرفت. کمی بعد دوباره امتحان کنید.",
  format:"این کیفیت در دسترس نیست. کیفیت دیگری را امتحان کنید.",
  convert:"تبدیل فایل انجام نشد. نصب FFmpeg و فضای دیسک را بررسی کنید.",
  disk:"فضای خالی و دسترسی به پوشهٔ دانلود را بررسی کنید یا پوشه را تغییر دهید.",
  interrupted:"ارتباط با برنامهٔ کمکی قطع شد. دوباره امتحان کنید.",
  invalid:"لینک یا کیفیت انتخابی معتبر نیست.",
  empty:"فایلی دریافت نشد. پخش زنده پشتیبانی نمی‌شود.",
  failed:"دریافت فایل انجام نشد. دسترسی به یوتیوب و نسخهٔ yt-dlp را بررسی کنید."
};
const states={prepare:"در حال بررسی ویدیو…",download:"در حال دانلود",convert:"در حال آماده‌سازی فایل…",done:"فایل ذخیره شد",cancelled:"دانلود لغو شد",error:"دانلود انجام نشد",stopping:"در حال لغو…"};
const prefs={format:"mp4",mp3:192,mp4:1080};
let current=null, inputMode=true, selectedId="";
let choosing=false, busy=false;
function controls(){
  $("choose").disabled=$("reset").disabled=choosing || busy;
  $("choose").textContent=choosing?"در انتظار انتخاب…":"تغییر پوشه";
  $("start").disabled=!selectedId || choosing || busy;
}
function problem(code){
  $("alert").textContent=errors[code]||errors.failed;
  $("alert").hidden=!code;
}
function locationView(info) {
  if(!info || info.state!=="location"){
    $("path").textContent="—";
    problem(info?.code || "setup");
    return;
  }
  $("path").textContent=$("path").title=info.path;
  $("reset").hidden=!info.custom;
  $("alert").hidden=true;
}
function formatOptions() {
  const audio=prefs.format==="mp3";
  $("qualityLabel").textContent=audio?"نرخ بیت صدا":"حداکثر کیفیت ویدیو";
  const choices=audio?[128,192,320]:[360,720,1080,2160];
  $("quality").replaceChildren(...choices.map(q=>new Option(q+(audio?" kbps":"p"),q)));
  $("quality").value=prefs[prefs.format];
  $("start").querySelector("span").textContent="دانلود "+prefs.format.toUpperCase();
}
function updateId() {
  selectedId=inputMode?videoId($("linkInput").value):current?.id;
  const bad=inputMode && !selectedId && $("linkInput").value.trim();
  $("hint").textContent=bad?"لینک کامل یک ویدیوی یوتیوب را وارد کنید.":selectedId?"لینک ویدیو شناسایی شد.":"لینک را وارد کنید یا افزونه را روی صفحهٔ ویدیو باز کنید.";
  $("hint").classList.toggle("invalid",!!bad);
  controls();
}
function source(item) {
  $("source").hidden=!item;
  if (!item) return;
  $("title").textContent=item.title||"ویدیوی یوتیوب";
  const img=$("photo");
  if(img.dataset.id===item.id)return;
  img.dataset.id=item.id;
  img.hidden=true;
  img.onload=()=>{img.hidden=img.naturalWidth<120;};
  img.onerror=()=>{img.hidden=true;};
  img.src="https://i.ytimg.com/vi/"+item.id+"/mqdefault.jpg";
}
function render(job) {
  busy=!!job && !["done","error","cancelled"].includes(job.state);
  controls();
  $("picker").hidden=!!job;
  $("status").hidden=!job;
  $("edit").hidden=!!job;
  $("selection").hidden=!job;
  $("entry").hidden=!inputMode;
  source(job || (!inputMode && current) || null);
  $("alert").hidden=true;
  if(!job){updateId();return;}
  const {state,format,quality,percent,track}=job;
  const finished=["done","error","cancelled"].includes(state);
  $("selection").textContent=format.toUpperCase()+"  ·  "+quality+(format==="mp3"?" kbps":"p");
  $("status").dataset.state=state;
  $("message").textContent=state==="download" ? (track==="audio"?"در حال دانلود صدا":"در حال دانلود تصویر") : states[state];
  $("another").hidden=!finished;
  $("cancel").hidden=finished;
  $("cancel").disabled=state==="stopping";
  $("bar").hidden=finished;
  const show=state==="download" && percent>=0;
  $("percent").textContent=show?percent+"%":"";
  if(show) $("bar").value=percent;
  else $("bar").removeAttribute("value");
  $("detail").textContent=state==="error"?(errors[job.code]||errors.failed):
      state==="done"?job.file:finished?"":"می‌توانید این پنجره را ببندید. مرورگر را باز نگه دارید.";
}
async function init() {
  const [[tab],settings]=await Promise.all([chrome.tabs.query({active:true,currentWindow:true}),chrome.storage.local.get("prefs")]);
  Object.assign(prefs,settings.prefs||{});
  const id=videoId(tab?.url||"");
  current=id?{id,title:(tab.title||"").replace(/\s*-\s*YouTube(?: Music)?$/i,"")}:null;
  inputMode=!current;
  $("picker").elements.format.value=prefs.format;
  formatOptions();
  $("edit").onclick=()=>{
    inputMode=true;
    $("linkInput").value="https://youtu.be/"+current.id;
    render(null);
    $("linkInput").select();
  };
  $("linkInput").oninput=updateId;
  $("picker").onchange=e=>{
    if(e.target.name==="format") {
      prefs.format=e.target.value;
      formatOptions();
    }
    if(e.target.id==="quality") prefs[prefs.format]=Number(e.target.value);
    chrome.storage.local.set({prefs});
  };
  $("picker").onsubmit=async e=>{
    e.preventDefault();
    updateId();
    if(!selectedId)return;
    $("start").disabled=true;
    const title=selectedId===current?.id ? current.title : "YouTube · "+selectedId;
    const started=await send("start",{id:selectedId,title,format:prefs.format,quality:Number($("quality").value)});
    if(!started) render((await chrome.storage.session.get("job")).job);
  };
  $("another").onclick=()=>send("clear");
  $("cancel").onclick=()=>send("cancel");
  $("files").onclick=async()=>problem(await send("folder"));
  $("choose").onclick=async()=>{
    if(choosing || busy)return;
    choosing=true; controls();
    problem(null);
    if(!await send("choose")){choosing=false;controls();}
  };
  $("reset").onclick=async()=>locationView(await send("reset"));
  chrome.storage.session.onChanged.addListener(changes=>{
    if(changes.job)render(changes.job.newValue);
    if(changes.choosing){choosing=!!changes.choosing.newValue;controls();}
    if(changes.location)locationView(changes.location.newValue);
    if(changes.locationError)problem(changes.locationError.newValue);
  });
  const saved=await chrome.storage.session.get(["job","choosing","locationError"]);
  choosing=!!saved.choosing;
  render(saved.job);
  locationView(await send("location"));
  if(saved.locationError)problem(saved.locationError);
}
init();
