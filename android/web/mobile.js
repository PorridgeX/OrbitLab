"use strict";
function mobilePlayer(){
  const engine=new Worker("engine.js");
  let busy=false, sequence=Promise.resolve(),entries=[],selected=null,folderCallback;
  const link={readyState:1,send(raw){
    sequence=sequence.then(()=>request(JSON.parse(raw)))
      .catch(e=>({error:e.message})).then(reply=>link.onmessage({data:JSON.stringify(reply)}));
  }};
  const boot=document.getElementById("bootText");
  function run(msg){
    return new Promise((resolve,reject)=>{
      engine.onmessage=event=>{
        const result=JSON.parse(event.data);
        if(result.error)reject(Error(result.error));else resolve(result);
      };
      engine.onerror=event=>reject(Error(event.message||"判定引擎加载失败"));
      engine.postMessage(msg);
    });
  }
  function saved(name,initial){
    try{return JSON.parse(localStorage.getItem(name))??initial;}catch{return initial;}
  }
  function remember(e,level){
    const list=saved("recent",[]).filter(x=>x.key!==e.chart||x.level!==level);
    list.unshift({key:e.chart,level});
    try{localStorage.setItem("recent",JSON.stringify(list.slice(0,24)));}catch{}
  }
  function home(){
    const card=(e,level)=>({id:e.id,level,rating:e.ratings[level],title:e.title,artist:e.artist,cover:e.cover});
    const recent=[];
    for(const {key,level} of saved("recent",[])){
      const e=entries.find(item=>item.chart===key);
      if(e?.ratings[level])recent.push(card(e,level));
    }
    const pool=entries.slice(),cards=[];
    while(pool.length&&cards.length<3){
      const [e]=pool.splice(Math.floor(Math.random()*pool.length),1);
      cards.push(card(e,e.ratings[5]?"5":Object.keys(e.ratings).at(-1)));
    }
    return {cards,recent,count:entries[0]?.practice?0:entries.length};
  }
  async function readIndex(){
    const response=await fetch("catalog");
    if(!response.ok)throw Error("曲库索引读取失败");
    entries=await response.json();
    if(!entries.length)entries.push({id:0,practice:true,chart:"practice",title:"Pulse Circuit",
      artist:"Orbit Lab",ratings:{"1":"3"},folder:"Pulse",format:"",cover:false,added:0,version:"",designers:{}});
  }
  function present(result,e){
    const c=result.chart;
    selected=e?.chart??null;
    c.library=entries.map(item=>item.folder);
    c.song=e?.id??-1;
    c.cover=!!e?.cover;
    c.audio=!!e?.format;
    c.audioFormat=e?.format||"";
    if(e)c.title=e.title;
    return result;
  }
  async function textFile(path){
    const r=await fetch(path);
    if(!r.ok)throw Error("无法读取谱面，请重新选择曲库文件夹");
    return r.text();
  }
  const scan=document.getElementById("scan");
  scan.oncancel=e=>e.preventDefault();
  window.folderProgress=n=>{
    if(!scan.open)scan.showModal();
    document.getElementById("scanText").textContent=n?"已找到 "+n+" 首歌曲":"正在查找谱面…";
  };
  window.folderDone=(err,updated)=>{
    scan.close();
    if(folderCallback)folderCallback(err,updated);
    else if(updated)location.reload();
  };
  async function folder(refresh){
    if(busy)return false;
    busy=true;
    try{
      const updated=await new Promise((resolve,reject)=>{
        folderCallback=(err,ok)=>err?reject(Error(err)):resolve(ok);
        if(refresh)OrbitAndroid.refresh();else OrbitAndroid.selectFolder();
      });
      if(updated)await readIndex();
      return updated;
    }finally{busy=false;folderCallback=null;}
  }
  async function request(msg){
    switch(msg.op){
      case "settings":
        localStorage.setItem("prefs",JSON.stringify(msg.values));
        return {};
      case "landing":return home();
      case "open":
        if(await folder(false)){
          // Wait until switchFile restores the ready state before opening a dialog.
          setTimeout(()=>songPicker.reopen().catch(fail),0);
        }
        return {cancel:true};
      case "catalog":
        if(msg.refresh)await folder(true);
        return {entries:entries.map(e=>({...e})),song:entries.findIndex(e=>e.chart===selected),home:home()};
      case "song":{
        const e=entries[msg.id];
        if(!e)throw Error("请刷新曲库");
        if(!e.practice){
          msg.source=await textFile("chart/"+e.id);
          if(e.extra)msg.extra=await textFile("extra/"+e.id);
        }
        const reply=present(await run(msg),e);
        remember(e,reply.chart.level);
        return reply;
      }
      default:return run(msg);
    }
  }
  window.orbitBack=()=>{
    if(panel.classList.contains("locked"))return true;
    if(busy||scan.open)return true;
    if($("prefs").open)$("done").click();
    else if($("picker").open)$("closeLibrary").click();
    else if(panel.classList.contains("wide"))panel.classList.remove("wide");
    else if(!Landing.visible())$("toStart").click();
    else return false;
    return true;
  };
  document.addEventListener("DOMContentLoaded",async()=>{
    try{
      const [first,,samples]=await Promise.all([run({op:"init"}),readIndex(),fetch("samples.json").then(r=>r.json())]);
      present(first,entries[0]?.practice?entries[0]:null);
      first.samples=samples;first.settings=saved("prefs",{});first.landing=home();
      await init(first);
      $("boot").remove();
      $("folder").onclick=()=>{$("picker").close();$("open").click();};
      $("exitWide").onclick=()=>{if(!panel.classList.contains("locked"))panel.classList.remove("wide");};
      const lock=document.createElement("button");
      lock.id="lock";
      lock.type="button";
      lock.title="锁定全屏";
      lock.setAttribute("aria-label","锁定全屏");
      lock.setAttribute("aria-pressed","false");
      lock.innerHTML=
        '<svg viewBox="0 0 24 24" aria-hidden="true">'+
        '<rect x="5" y="10.5" width="14" height="9.5" rx="2.2"/>'+
        '<path class="closed" d="M8.5 10.5V7a3.5 3.5 0 0 1 7 0v3.5"/>'+
        '<path class="open" d="M8.5 10.5V7a3.5 3.5 0 0 1 7 0v1.4"/></svg>';
      lock.onclick=()=>{
        const on=!panel.classList.contains("locked");
        panel.classList.toggle("locked",on);
        panel.classList.toggle("wide",on);
        lock.setAttribute("aria-pressed",String(on));
        lock.title=on?"解锁并恢复界面":"锁定全屏";
        lock.setAttribute("aria-label",lock.title);
        try{OrbitAndroid.setLock(on);}catch{}
      };
      panel.appendChild(lock);
      const rotateSvg='<svg viewBox="0 0 24 24" aria-hidden="true">'+
        '<path d="M5 8a8 8 0 0 1 14 0"/><path d="M19 4v4h-4"/>'+
        '<path d="M19 16a8 8 0 0 1-14 0"/><path d="M5 20v-4h4"/></svg>';
      const rotate=()=>{try{OrbitAndroid.rotate();}catch{}};
      const rotateTop=document.createElement("button");
      rotateTop.id="rotate";
      rotateTop.type="button";
      rotateTop.title="旋转屏幕";
      rotateTop.setAttribute("aria-label","旋转屏幕");
      rotateTop.innerHTML=rotateSvg;
      rotateTop.onclick=rotate;
      document.querySelector("#top .rightTools").appendChild(rotateTop);
      const rotateWide=document.createElement("button");
      rotateWide.id="rotateWide";
      rotateWide.type="button";
      rotateWide.title="旋转屏幕";
      rotateWide.setAttribute("aria-label","旋转屏幕");
      rotateWide.innerHTML=rotateSvg;
      rotateWide.onclick=rotate;
      panel.appendChild(rotateWide);
      let immersive=null;
      new MutationObserver(()=>{
        const wide=panel.classList.contains("wide");
        if(wide===immersive)return;
        immersive=wide;
        try{OrbitAndroid.setImmersive(wide);}catch{}
      }).observe(panel,{attributes:true,attributeFilter:["class"]});
      panel.addEventListener("pointerdown",e=>{
        if(panel.classList.contains("locked")&&!e.target.closest("#lock,#rotateWide")){
          e.preventDefault();e.stopPropagation();
        }
      },true);
      document.addEventListener("keydown",e=>{
        if(panel.classList.contains("locked")&&e.key==="Escape"){
          e.preventDefault();e.stopImmediatePropagation();
        }
      },true);
    }catch(err){
      boot.textContent="启动失败，请更新 Android System WebView 后重试。"+err.message.slice(-180);
      console.error(err);
    }
  });
  return link;
}
