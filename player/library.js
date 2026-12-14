"use strict";

function createSongPicker(){
  const dialog=$("picker"),list=$("songList"),query=$("songQuery");
  const tier=$("tier"),rating=$("rating"),version=$("version"),order=$("order");
  const compare=new Intl.Collator("zh-CN",{numeric:true,sensitivity:"base"}).compare;
  const normalize=s=>s.normalize("NFKC").toLowerCase().replace(/[ァ-ヶ]/g,
    ch=>String.fromCharCode(ch.charCodeAt(0)-96));
  // Use one display name for equivalent &version spellings, retaining raw text for search.
  const releases=[
    "MAGiCAL","CiRCLE PLUS","CiRCLE","PRiSM PLUS","PRiSM","BUDDiES PLUS","BUDDiES",
    "FESTiVAL PLUS","FESTiVAL","UNiVERSE PLUS","UNiVERSE","Splash PLUS","Splash",
    "DX PLUS","DX","FiNALE","MiLK PLUS","MiLK","MURASAKi PLUS","MURASAKi",
    "PiNK PLUS","PiNK","ORANGE PLUS","ORANGE","GreeN PLUS","GreeN","maimai PLUS","maimai"
  ];
  const releaseKeys=releases.map(normalize);
  function releaseInfo(value){
    if(!value)return {release:"未标注版本",releaseRank:releases.length+1};
    const name=normalize(value).trim().replace(/\s+/g," ")
      .replace(/^(?:maimai ?dx|maimadx|でらっくす)(?= |$)/,"dx")
      .replace(/^dx (?!plus$)/,"").replace(/^maimai (?!plus$)/,"");
    const i=releaseKeys.indexOf(name);
    return {release:releases[i]??value,releaseRank:i<0?releases.length:i};
  }
  const difficulty=k=>levels[k]||"难度 "+k;
  // Inspect the first decimal digit directly so e.g. 13.6 cannot round below .6.
  function bucket(value){
    const m=/^(\d+)\.(\d+)$/u.exec(value);
    return m?m[1]+(m[2][0]>="6"?"+":""):value;
  }
  const rank=v=>/^\d+(?:\.\d+|\+)?$/.test(v)?parseFloat(v)+(v.endsWith("+") ? .6 : 0):-1;
  const rankCompare=(a,b)=>rank(b)-rank(a)||compare(a,b);
  const topTier=k=>k==="5"||k==="6";
  const lowRating=v=>rank(v)>=0&&rank(v)<=12;
  const lowerTiers=$("lowerTiers"),lowerRatings=$("lowerRatings");
  const expanded=el=>el.getAttribute("aria-expanded")==="true";
  let entries=[],matches=[],queue=[],scanning=false;

  function sync(){
    if(!queue.some(x=>x.id===chart.song&&x.level===chart.level))queue=[];
    for(const name of ["prev","next"]){
      const title=name==="prev"?"上一首":"下一首";
      $(name).title=queue.length?title+" · 当前选歌列表共 "+queue.length+" 首":title;
    }
  }
  function adjacent(step){
    const pos=queue.findIndex(item=>item.id===chart.song);
    if(pos>=0)return queue[(pos+step+queue.length)%queue.length];
    const base=chart.song<0&&step<0?0:chart.song;
    return {id:(base+step+chart.library.length)%chart.library.length};
  }
  function options(el,all,values,label){
    const old=el.value;
    el.replaceChildren(new Option(all,""),...values.map(v=>new Option(label(v),v)));
    el.value=values.includes(old)?old:"";
  }
  function updateMenus(){
    const allTiers=expanded(lowerTiers),allRatings=expanded(lowerRatings);
    const keys=[...new Set(entries.flatMap(e=>e.charts.map(c=>c.key)))]
      .filter(k=>allTiers||+k>4)
      .sort((a,b)=>Number(+a>6)-Number(+b>6)||b-a);
    options(tier,allTiers?"全部难度":"MASTER 及以上",keys,difficulty);
    const grades=[...new Set(entries.flatMap(e=>e.charts.map(c=>c.group)))]
      .filter(v=>rank(v)<0?(allRatings||+tier.value>6):allRatings||!lowRating(v))
      .sort(rankCompare);
    options(rating,allRatings||+tier.value>6?"全部等级":"12+ 及以上",grades,v=>v==="?"?"未标级":v);
    $("toggleGroups").textContent=allTiers&&allRatings?"全部折叠":"全部展开";
    filter();
  }
  function setGroups(tiers,ratings){
    lowerTiers.setAttribute("aria-expanded",String(tiers));
    lowerRatings.setAttribute("aria-expanded",String(ratings));
    updateMenus();
  }
  function text(parent,tag,cls,value){
    const el=document.createElement(tag);
    el.className=cls;el.textContent=value;parent.append(el);return el;
  }
  const nearby=new IntersectionObserver(changes=>{
    for(const {target,isIntersecting} of changes)if(isIntersecting&&target.isConnected){
      renderRow(target.entry);
    }
  },{root:list,rootMargin:"500px 0px"});

  // Index searchable text once. Only the rows near the scroll window need
  // artwork, credit labels and a button for every visible chart.
  function build(entry){
    const {title,folder,artist,version,format,designers,ratings}=entry;
    const row=document.createElement("div");
    row.className="songRow";
    row.entry=entry;
    const {release,releaseRank}=releaseInfo(version);
    const fields=normalize([title,folder,artist,format,release,version].join(" "));
    const charts=Object.entries(ratings).reverse().map(([key,value])=>{
      const group=bucket(value);
      const search=normalize([designers[key],difficulty(key),levelText(value),group].join(" "));
      return {key,value,group,search};
    });
    return Object.assign(entry,{row,charts,release,releaseRank,fields});
  }
  function renderRow(e){
    const {row,id,title,artist,folder,format,cover,release,designers,shown}=e;
    if(!shown||e.rendered===e.signature)return;
    nearby.unobserve(row);
    row.replaceChildren();
    e.rendered=e.signature;
    const song=text(row,"button","songMain","");
    const art=text(song,"span","songJacket","♫");
    if(cover){
      const img=new Image();img.alt="";img.loading="lazy";img.decoding="async";
      img.src="jacket/"+id;img.onerror=()=>img.remove();art.append(img);
    }
    const info=text(song,"span","songInfo","");
    const titleLine=text(info,"span","songHeading","");
    const heading=text(titleLine,"span","songName",title);
    heading.title=title+" · "+folder;
    const tag=text(titleLine,"span","songVersion",release);
    tag.title="版本 · "+release;
    if(!format)text(titleLine,"span","unreadable","无音轨");
    const credits=text(info,"span","credits","");
    function byline(label){
      const line=text(credits,"span","byline","");
      if(label)text(line,"span","creditLabel",label);
      return text(line,"span","credit","");
    }
    const composer=byline();
    composer.textContent=artist||"未标注";
    composer.title=composer.textContent;
    const credit=byline("谱师");
    const badges=text(row,"div","badges","");
    for(const {key,value} of shown){
      const button=text(badges,"button","badge","");
      button.dataset.tier=key;
      button.setAttribute("aria-current",String(id===chart.song&&key===chart.level));
      text(button,"span","",difficulty(key));
      const display=levelText(value);
      text(button,"strong","",display);
      button.title=[title,difficulty(key),display,"谱师 "+(designers[key]||"未标注")].join(" · ");
      button.setAttribute("aria-label",button.title);
      button.onclick=()=>choose(id,key);
    }
    if(!shown.length){
      song.disabled=true;
      text(badges,"span","unreadable","无可用谱面");
    }
    song.onclick=()=>choose(id,e.selected);
    const authors=new Map();
    for(const c of shown){
      const name=e.designers[c.key]||"未标注";
      if(!authors.has(name))authors.set(name,[]);
      authors.get(name).push(c.key);
    }
    credit.replaceChildren();
    for(const [name,keys] of authors){
      const group=text(credit,"span","designerGroup","");
      if(authors.size>1){
        for(const key of keys){
          const marker=text(group,"span","tierTag",difficulty(key));
          marker.dataset.tier=key;
        }
      }
      text(group,"span","designerName",name);
    }
    credit.title="谱师 · "+Array.from(authors,([name,keys])=>
      keys.map(difficulty).join(" / ")+" "+name).join(" · ");
  }
  let selection="";
  function filter(){
    if(scanning)return;
    selection=chart.song+":"+chart.level;
    nearby.disconnect();
    const words=normalize(query.value).trim().split(/\s+/).filter(Boolean);
    const allTiers=expanded(lowerTiers),allRatings=expanded(lowerRatings);
    matches=[];
    for(const e of entries){
      if(version.value&&e.release!==version.value)continue;
      const active=e.id===chart.song;
      const shown=e.charts.filter(c=>{
        const tierOK=tier.value?tier.value===c.key:allTiers||topTier(c.key);
        const gradeOK=rating.value?rating.value===c.group:allRatings||!lowRating(c.group);
        return tierOK&&gradeOK&&words.every(w=>e.fields.includes(w)||c.search.includes(w));
      });
      if(!shown.length&&(e.charts.length||tier.value||rating.value||words.length))continue;
      e.row.classList.toggle("isCurrent",active);
      const pick=shown.find(c=>active&&c.key===chart.level)||shown[0];
      e.selected=pick?.key;
      e.rank=Math.max(-1,...shown.map(c=>rank(c.value)));
      e.shown=shown;
      e.signature=shown.map(c=>c.key).join(",")+":"+(active?chart.level:"");
      matches.push(e);
    }
    matches.sort((a,b)=>{
      let diff=0;
      if(order.value==="new")diff=b.added-a.added;
      if(order.value==="version")diff=a.releaseRank-b.releaseRank;
      if(order.value==="asc"||order.value==="desc"){
        if((a.rank<0)!==(b.rank<0))return a.rank<0?1:-1;
        diff=order.value==="asc"?a.rank-b.rank:b.rank-a.rank;
      }
      return diff||compare(a.title,b.title)||compare(a.folder,b.folder);
    });
    $("matches").textContent=matches.length+" / "+entries.length+" 首";
    for(const [i,e] of matches.entries()){
      if(i<18||e.id===chart.song)renderRow(e);
      else if(e.rendered!==e.signature){
        e.row.replaceChildren();
        e.rendered=null;
        nearby.observe(e.row);
      }
    }
    list.replaceChildren(...matches.map(e=>e.row));list.scrollTop=0;
    if(!matches.length)text(list,"p","noSongs",allTiers&&allRatings?
      "没有匹配的曲目，试试其他关键词或等级":"没有匹配的曲目，试试「全部展开」或更换筛选条件");
  }
  async function choose(id,level){
    if(scanning||state==="loading"||!level)return;
    const previous=queue;
    queue=matches.filter(e=>e.selected).map(e=>({id:e.id,level:e.id===id?level:e.selected}));
    dialog.close();
    try{await switchFile("song",{id,level});}
    catch(err){queue=previous;sync();tip("谱面打开失败，请检查文件或刷新曲库。"+err.message,6000);}
  }
  const status=$("libraryStatus"), refreshButton=$("refreshLibrary");
  async function load(refresh=false){
    if(scanning)return;
    scanning=true;
    refreshButton.disabled=$("closeLibrary").disabled=true;
    dialog.setAttribute("aria-busy","true");
    status.textContent=refresh?"正在扫描本地谱面…":"正在读取曲库索引…";
    try{
      const data=await send({op:"catalog",refresh});
      const old=chart.library;
      chart.song=data.song;
      $("difficulty").disabled=chart.song<0;
      chart.library=data.entries.map(e=>e.folder);
      if(old.length!==chart.library.length||old.some((s,i)=>s!==chart.library[i]))queue=[];
      $("count").textContent=chart.library.length;
      if(data.home)Landing.updateCards(data.home);
      sync();
      entries=data.entries.map(build);
      const ranks=new Map(entries.map(e=>[e.release,e.releaseRank]));
      const versions=[...ranks.keys()].sort((a,b)=>ranks.get(a)-ranks.get(b)||compare(a,b));
      options(version,"全部版本",versions,v=>v);
      status.textContent=refresh?"曲库已刷新 · "+entries.length+" 首":"";
    }catch(error){
      status.textContent="无法更新曲库 · "+error.message;
      return;
    }finally{
      scanning=false;
      refreshButton.disabled=$("closeLibrary").disabled=false;
      dialog.removeAttribute("aria-busy");
    }
    updateMenus();
    list.querySelector(".isCurrent")?.scrollIntoView({block:"center"});
  }
  refreshButton.onclick=()=>load(true);
  async function open(){
    if(scanning||dialog.open||state==="loading")return;
    if(playing&&mode==="manual")await pause();
    dialog.showModal();query.focus();query.select();
    status.textContent="";
    if(!entries.length||entries.length!==chart.library.length)await load();
    else if(selection!==chart.song+":"+chart.level){
      filter();
      list.querySelector(".isCurrent")?.scrollIntoView({block:"center"});
    }
  }
  dialog.oncancel=e=>{if(scanning)e.preventDefault();};
  lowerTiers.onclick=()=>setGroups(!expanded(lowerTiers),expanded(lowerRatings));
  lowerRatings.onclick=()=>setGroups(expanded(lowerTiers),!expanded(lowerRatings));
  $("toggleGroups").onclick=()=>{
    const show=!(expanded(lowerTiers)&&expanded(lowerRatings));
    setGroups(show,show);
  };
  query.oninput=rating.onchange=version.onchange=order.onchange=filter;
  tier.onchange=updateMenus;
  query.onkeydown=e=>{
    if(e.isComposing||scanning||!["Enter","ArrowDown"].includes(e.key))return;
    e.preventDefault();
    const first=matches.find(m=>m.selected);
    if(!first)return;
    renderRow(first);
    first.row.querySelector(".songMain").focus();
  };
  list.onkeydown=e=>{
    // Holding Enter after leaving the search field must not activate the row.
    if(e.key==="Enter"&&e.repeat)e.preventDefault();
    if(!["ArrowDown","ArrowUp"].includes(e.key))return;
    e.preventDefault();
    const i=matches.findIndex(m=>m.row.contains(e.target));
    const next=i+(e.key==="ArrowDown"?1:-1);
    if(next<0)query.focus();
    else if(matches[next]){
      renderRow(matches[next]);
      matches[next].row.querySelector("button").focus();
    }
  };
  $("clearFilters").onclick=()=>{
    query.value=tier.value=rating.value=version.value="";order.value="desc";queue=[];sync();setGroups(false,false);query.focus();
  };
  $("closeLibrary").onclick=()=>{if(!scanning)dialog.close();};
  dialog.onclick=e=>{
    if(e.target!==dialog||scanning)return;
    const b=dialog.getBoundingClientRect();
    if(e.clientX<b.left||e.clientX>b.right||e.clientY<b.top||e.clientY>b.bottom)dialog.close();
  };
  return {open,adjacent,sync};
}
