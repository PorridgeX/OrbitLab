"use strict";
const Landing=(()=>{
  const visible=()=>!document.getElementById("landing").hidden;
  let home, page=0, inHistory=false;
  function displayCards(history, number=0){
    inHistory=history;
    const recent=home.recent||[],pages=Math.ceil(recent.length/3);
    page=Math.min(Math.max(0,pages-1),Math.max(0,number));
    $("recentTab").setAttribute("aria-pressed",String(history));
    $("discoverTab").setAttribute("aria-pressed",String(!history));
    $("recentCount").textContent=recent.length;
    $("recentNav").hidden=!history||pages<2;
    $("recentPage").textContent=(page+1)+" / "+pages;
    $("olderBack").disabled=page===0;
    $("olderNext").disabled=page>=pages-1;
    $("shuffle").hidden=history||home.count<=3;
    $("quickSongs").replaceChildren();
    if(history&&!recent.length){
      const empty=document.createElement("p");
      empty.className="recentEmpty";
      empty.textContent="还没有打开过谱面。进入曲库选一首，下次就能从这里打开。";
      $("quickSongs").append(empty);
    }
    const items=history?recent.slice(page*3,page*3+3):home.cards;
    for(const item of items){
      const card=document.createElement("button");
      card.className="quickSong";
      const cover=document.createElement("span");
      cover.className="quickArt";
      cover.textContent="♫";
      if(item.cover){
        const img=new Image();img.alt="";img.src="home-cover/"+item.id;
        img.onerror=()=>img.remove();cover.append(img);
      }
      const meta=document.createElement("span");
      meta.className="quickMeta";
      const title=document.createElement("strong"),artist=document.createElement("span");
      title.textContent=item.title;artist.textContent=item.artist||"—";
      const level=document.createElement("small");
      level.textContent=(levels[item.level]||item.level)+"  "+levelText(item.rating);
      level.dataset.tier=item.level;
      if(history&&item===recent[0]){
        const recentLabel=document.createElement("span");
        recentLabel.textContent="上次打开";recentLabel.className="recentTag";
        level.append(recentLabel);
      }
      meta.append(title,artist,level);
      card.append(cover,meta);
      card.title=[item.title,item.artist,level.firstChild.textContent].filter(Boolean).join(" · ");
      card.onclick=async()=>{
        try{
          if(item.external!==undefined)await switchFile("recent",{key:item.external});
          else await switchFile("song",{id:item.id,level:item.level});
        }catch(err){tip("谱面打开失败，请检查文件或刷新曲库。");}
      };
      $("quickSongs").append(card);
    }
  }
  function updateCards(data){
    home=data;
    $("localCount").textContent=data.count?data.count.toLocaleString()+" 首":"内置练习谱";
    displayCards(inHistory,page);
  }
  function show(data,history=!!data.recent?.length){
    const entering=!visible();
    document.title="Orbit Lab";
    page=0;inHistory=history;
    updateCards(data);
    if(!$("solarArt").firstChild)drawOrbit();
    $("landing").hidden=false;
    panel.classList.add("atStart");
    panel.removeAttribute("data-starting");
    $("beatCount").hidden=true;
    if(entering)$("landing").scrollTop=0;
  }
  function hide(){
    panel.classList.remove("atStart");
    panel.removeAttribute("data-starting");
    $("landing").hidden=true;
    $("beatCount").hidden=false;
    refresh=true;
  }
  function bind(){
    for(const [id,originId] of [["startSettings","settings"],["startExpand","expand"],["startImport","open"]]){
      $(id).prepend($(originId).querySelector("svg").cloneNode(true));
      $(id).title=$(originId).title;
      action(id,()=>$(originId).click());
    }
    action("startLibrary",songPicker.open);
    action("recentTab",()=>displayCards(true));
    action("discoverTab",()=>displayCards(false));
    action("olderBack",()=>displayCards(true,page-1));
    action("olderNext",()=>displayCards(true,page+1));
    action("shuffle",async()=>{
      $("shuffle").disabled=true;
      try{show(await send({op:"landing"}),false);}
      finally{$("shuffle").disabled=false;}
    });
    action("toStart",async()=>{
      await pause();menu(false);
      show(await send({op:"landing"}));
    });
  }

  // Decorative record and eight timing markers. Only fixed numeric geometry
  // enters this SVG. Chart and artist strings are always rendered as text.
  function drawOrbit(){
    const repeat=(n,f)=>Array.from({length:n},(_,i)=>f(i)).join("");
    const ticks=repeat(160,i=>`<path transform="rotate(${i*2.25})" d="M0 -264v${i%5?4:10}" opacity="${i%5?.23:.72}"/>`);
    const grooves=repeat(54,i=>`<circle r="${99+2.62*i}" opacity="${i%9===0?.27:.095}"/>`);
    const markers=repeat(8,i=>`<g transform="rotate(${i*45+22.5})">
      <path d="M-81 -262Q0 -287 81 -262" stroke="url(#edge)" stroke-width="3" opacity=".8"/>
      <circle cy="-247" r="6" fill="#fbfbff" filter="url(#shine)"/></g>`);
    const bars=repeat(112,i=>{
      const h=3+Math.pow(Math.sin(i*.31)+Math.cos(i*.137),2)*5+Math.abs(Math.sin(i*15))*6;
      return `<path d="M0 -190v-${h}" transform="rotate(${i*360/112})"/>`;
    });
    const stars=repeat(134,i=>`<circle cx="${Math.sin(i*473)*472}" cy="${Math.cos(i*273)*376}" r="${.35+i%4*.29}" fill="white" opacity="${.12+i%9*.065}"/>`);
    $("solarArt").innerHTML=`<svg viewBox="-475 -380 950 760" xmlns="http://www.w3.org/2000/svg">
     <defs>
      <linearGradient id="edge" x1="0" y1=".15" x2=".9" y2=".9">
       <stop stop-color="#fffaff"/><stop offset=".32" stop-color="#b896ff"/><stop offset=".65" stop-color="#8762ff"/><stop offset="1" stop-color="#79efec"/>
      </linearGradient>
      <linearGradient id="flare" x1="0" y1="0" x2=".92" y2=".7">
       <stop stop-color="#4a3685" stop-opacity=".1"/><stop offset=".4" stop-color="#b598fc"/><stop offset=".7" stop-color="#fcfcff"/><stop offset="1" stop-color="#71f5ff"/>
      </linearGradient>
      <radialGradient id="disc" cx=".43" cy=".38" r=".66">
       <stop stop-color="#272154"/><stop offset=".56" stop-color="#151432"/><stop offset=".8" stop-color="#282051"/><stop offset="1" stop-color="#0c0d21"/>
      </radialGradient>
      <linearGradient id="light" x1="0" y1=".18" x2="1" y2=".82">
       <stop stop-color="#a3ccff" stop-opacity=".04"/><stop offset=".14" stop-color="#c6a8ff" stop-opacity=".36"/>
       <stop offset=".28" stop-color="#a782ff" stop-opacity="0"/><stop offset=".69" stop-color="#845ecd" stop-opacity="0"/>
       <stop offset=".87" stop-color="#5ba1ed" stop-opacity=".25"/><stop offset="1" stop-color="#a0eeff" stop-opacity=".04"/>
      </linearGradient>
      <filter id="shine" x="-200%" y="-200%" width="500%" height="500%"><feGaussianBlur stdDeviation="6" result="g"/><feMerge><feMergeNode in="g"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
      <path id="spark" d="M0 -17Q1 -1 14 0Q1 1 0 17Q-1 1 -14 0Q-1 -1 0 -17"/>
     </defs>
     ${stars}
     <g fill="none" stroke="#aca2ff">
      <circle r="341" opacity=".11"/><circle r="311" opacity=".27" stroke-dasharray="1 8" stroke-width="2"/>
      <ellipse rx="449" ry="122" transform="rotate(-24)" stroke="url(#edge)" opacity=".6"/>
      <ellipse rx="464" ry="141" transform="rotate(-24)" opacity=".24"/>
      <circle r="279" fill="url(#disc)" stroke="url(#edge)" stroke-width="2"/>
      <circle r="276" fill="url(#light)" stroke="none"/>
      ${grooves}
      <circle r="247" stroke="url(#edge)" stroke-width="1.6"/>
      <g class="recordTicks">${ticks}${markers}</g>
      <g class="recordWave" stroke-width="2.6" opacity=".65">${bars}</g>
      <circle r="161" opacity=".36" stroke-dasharray="2 5"/>
      <circle r="112" opacity=".38"/><circle r="91" fill="url(#edge)" stroke="#c8c2ff"/>
      <circle r="79" fill="url(#disc)" stroke="#f2ebff" stroke-width="2"/>
      <ellipse rx="449" ry="122" transform="rotate(-24)" stroke="url(#flare)" stroke-width="3" stroke-dasharray="974 1000" filter="url(#shine)"/>
      
      <circle cx="-393" cy="206" r="7" fill="#d2bdff" stroke="none" filter="url(#shine)"/>
     </g>
     <g fill="url(#edge)" filter="url(#shine)">
      <use href="#spark" transform="rotate(13) scale(3.4)"/>
      <use href="#spark" transform="translate(-250 -190) scale(.9)"/>
      <use href="#spark" transform="translate(290 -154) scale(1.36)"/>
      <use href="#spark" transform="translate(-126 289) scale(.65)"/>
     </g>
    </svg>`;
  }
  return {show,hide,bind,visible,updateCards};
})();