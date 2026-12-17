"use strict";
(() => {
  const icon = (id, title, paths) => {
    const button=document.createElement("button");
    button.id=id;
    button.title=title;
    button.setAttribute("aria-label",title);
    button.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true">'+paths+'</svg>';
    return button;
  };
  const exit=icon("exitWide","退出全屏",'<path d="M6 6l12 12M6 18L18 6"/>');
  const lock=icon("lock","锁定全屏",'<rect x="5" y="10.5" width="14" height="9.5" rx="2.2"/>'+
    '<path class="closed" d="M8.5 10.5V7a3.5 3.5 0 0 1 7 0v3.5"/>'+
    '<path class="open" d="M8.5 10.5V7a3.5 3.5 0 0 1 7 0v1.4"/>');
  panel.append(exit, lock);

  function setLocked(value) {
    panel.classList.toggle("locked",value);
    lock.setAttribute("aria-pressed",String(value));
    lock.title=value?"解锁并恢复界面":"锁定全屏";
    lock.setAttribute("aria-label",lock.title);
  }
  setLocked(false);
  function enterWide(){
    panel.classList.add("wide");
    // Retain the expanded layout even if the browser declines native fullscreen.
    try{panel.requestFullscreen?.().catch(()=>{});}catch{}
    refresh=true;
  }
  function leaveWide(){
    setLocked(false);
    panel.classList.remove("wide");
    if(document.fullscreenElement)document.exitFullscreen().catch(()=>{});
    refresh=true;
  }
  lock.onclick=()=>{
    if(panel.classList.contains("locked"))return leaveWide();
    releaseInputs();
    setLocked(true);
    if(!panel.classList.contains("wide"))enterWide();
  };
  exit.onclick=leaveWide;
  $("expand").onclick=enterWide;
  document.addEventListener("fullscreenchange",()=>{
    if(!document.fullscreenElement)leaveWide();
  });
  panel.addEventListener("pointerdown",e=>{
    if(panel.classList.contains("locked")&&!e.target.closest("#lock")){
      e.preventDefault();e.stopImmediatePropagation();
    }
  },true);
  document.addEventListener("keydown",e=>{
    if(panel.classList.contains("locked")||["F1","F2","F3","F4"].includes(e.code)){
      e.stopImmediatePropagation();e.preventDefault();
    }
  },true);
  ring.addEventListener("contextmenu",e=>e.preventDefault());
  $("keys").checked=false;
  $("keys").parentElement.hidden=true;

  // Long Safari background suspensions can close a WebSocket. A fresh page
  // reconnects to the host and restores the saved library and preferences.
  const lost=document.createElement("dialog");
  lost.id="connectionLost";
  lost.innerHTML='<h2>电脑连接已断开</h2><p></p><button>重新连接</button>';
  lost.querySelector("button").onclick=()=>location.reload();
  lost.oncancel=e=>e.preventDefault();
  panel.append(lost);
  function disconnected(e){
    lost.querySelector("p").textContent=e?.code===1008?
      "已有一个页面在使用播放器，请先关闭原页面。":
      "请确认电脑上的 iPad 服务仍在运行，两台设备连接同一个局域网。";
    if(!lost.open)lost.showModal();
  }
  ws.addEventListener("close",disconnected);
  if(ws.readyState===WebSocket.CLOSED)disconnected();
  window.addEventListener("pageshow",()=>{if(ws.readyState===WebSocket.CLOSED)disconnected();});
})();
