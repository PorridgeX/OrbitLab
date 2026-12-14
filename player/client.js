"use strict";
// OrbitChart owns the canvas. The bridge translates the live Python judge stream.
const $ = id => document.getElementById(id);
const ring = $("ring"), panel = $("previewCard");
const ws = new WebSocket(new URL("events", location.href.replace("http:", "ws:")));
const gradeNames = ["CRITICAL", "PERFECT", "GREAT", "GOOD", "MISS"];
const categories = ["TAP", "HOLD", "TOUCH", "SLIDE", "BREAK"];
const levels = ["", "EASY", "BASIC", "ADVANCED", "EXPERT", "MASTER", "Re:MASTER", "宴"];
// Keep filter groups compact, but show whole chart constants to one decimal.
const levelText=value=>/^\d+$/.test(value)?value+".0":value;
const bucket = n => n.br ? "BREAK" : n.kind.endsWith("hold") ? "HOLD" : n.kind==="star" ? "TAP" : n.kind.toUpperCase();
const grade = g => g===0 ? 0 : g<=2 ? 1 : g<=5 ? 2 : g-3;
let chart, plan, mode="auto", preferred="auto", state="loading", time=0, origin=0, sound, source;
let musicBus,percussion,lastPos=0,sampleNames=[];
let master, countIn, seeking=null, backgroundTimer=null, lastPaint=0;
let playing=false, muted=false, audioData=null, image=null, lastFrame=0;
const artwork=["art","ambient","wingArt"].map($);
const reducedMotion=matchMedia("(prefers-reduced-motion: reduce)");
let coverFade=null;
let combo=0, totals, hits, grades, refresh=true, tipTimer, current=0, epoch=0, pending=false;
let rate=0, remain=101;
let playRate=1,reverseData=null,arrow=null;
const practiceRate=()=>+$("speed").value;
const held = new Map();
const hitTest = document.createElement("canvas").getContext("2d");
let sensors=[];
const requests=[];
const clock = () => performance.now()/1000;
const stamp = x => new Date(1000*Math.max(0,x)).toISOString().slice(14,19);
function offset(id){
  return Math.max(-300,Math.min(300,Math.round(+$(id).value||0)))/1000;
}
function audioNow(){
  // Estimate the sample currently leaving the device, not the one being mixed ahead.
  const stamp=sound.getOutputTimestamp?.();
  const age=stamp?clock()-stamp.performanceTime/1000:Infinity;
  if(stamp?.contextTime>0&&age>=-.01&&age<.25)
    return Math.min(sound.currentTime,stamp.contextTime+age);
  return sound.currentTime-(sound.outputLatency||0)-(sound.baseLatency||0);
}
function pos(){
  if(!playing)return time;
  const now=(audioNow()-origin)*playRate;
  lastPos=playRate<0?Math.min(lastPos,now):Math.max(lastPos,now);
  return clampTime(lastPos);
}
const clampTime=t=>Math.max(chart.start,Math.min(chart.duration,t));
const judgeDelay=()=>mode==="manual"?offset("judgeOffset")*playRate:0;
function tip(text,ms=3000) {
  clearTimeout(tipTimer);
  $("notice").textContent=text;
  $("notice").hidden=false;
  tipTimer=setTimeout(()=>$("notice").hidden=true,ms);
}
function send(data) {
  return new Promise((resolve,reject)=>{
    if(ws.readyState!==1){reject(Error("本地连接已关闭"));return;}
    ws.send(JSON.stringify(data));
    requests.push([resolve,reject]);
  });
}
ws.onmessage=evt=>{
  const r=JSON.parse(evt.data);
  if(!requests.length){init(r).catch(fail);return;}
  const [ok,bad]=requests.shift();
  if(r.error) bad(Error(r.error)); else ok(r);
};
ws.onclose=()=>{
  playing=false;syncBackground();
  stopSound();
  for(const [,reject] of requests.splice(0)) reject(Error("本地连接已关闭"));
  tip("已断开连接，请重新启动 Orbit Lab",60000);
};
function fail(e) {
  console.error(e); playing=false; stopSound(); state=chart?"paused":"loading";
  update(); tip(String(e.message||e),7000);
}
function clearPlan(){
  const count=chart.notes.length;
  plan={times:[],combos:[],grades:new Uint8Array(count),
    judged:new Float64Array(count).fill(Infinity),scoreTimes:new Float64Array(count).fill(Infinity),
    directions:new Int8Array(count),progress:Array(count),tracks:[]};
  for(let i=0;i<count;i++){
    const n=chart.notes[i];
    if(n.kind==="slide")plan.progress[i]=chart.paths[n.shapes[0]].map(()=>[]);
  }
  combo=0;rate=0;remain=chart.ceiling;hits=categories.map(()=>0);grades=gradeNames.map(()=>0);
  $("delta").textContent=""; stats(0);
}
function makeRows(id,names) {
  $(id).replaceChildren(...names.map(name=>{
    const row=document.createElement("div"), dt=document.createElement("dt"), dd=document.createElement("dd");
    dt.textContent=name; row.append(dt,dd);return row;
  }));
}
function stats(value) {
  $("achievementValue").textContent=value.toFixed(4)+"%";
  $("noteCounts").querySelectorAll("dd").forEach((dd,i)=>dd.textContent=hits[i]+" / "+totals[i]);
  $("handGrades").querySelectorAll("dd").forEach((dd,i)=>dd.textContent=grades[i]);
}
function accept(r,silent=false){
  if(r.reset){mode=r.mode;clearPlan();}
  const delay=judgeDelay();
  plan.down=r.down;
  for(const [i,g,at] of r.heads){
    plan.grades[i]=g;plan.judged[i]=at+delay;
  }
  for(const [i,lanes] of r.tracks){
    lanes.forEach((x,k)=>{if(plan.progress[i]?.[k])plan.progress[i][k].push([r.t+delay,x]);});
  }
  for(const [i,g,at,end,diff] of r.events){
    plan.grades[i]=g;
    plan.judged[i]=at+delay;
    plan.scoreTimes[i]=end+delay;
    plan.directions[i]=Math.sign(diff||0);
    plan.times.push(end+delay);
    combo=g===7?0:combo+1;
    plan.combos.push(combo);
    hits[categories.indexOf(bucket(chart.notes[i]))]++;
    grades[grade(g)]++;
    $("delta").textContent=diff===null?"":(diff>=0?"+":"")+diff.toFixed(1)+" ms";
  }
  if(!silent && mode!=="auto" && playing)percussion?.judge(r,chart.notes);
  rate=r.percent;remain=r.remaining;
  if(r.events.length || r.reset)stats(r.percent);
  if(!playing)refresh=true;
}
function setCoverOpacity(opacity){
  $("art").style.opacity=$("wingArt").style.opacity=String(opacity);
  $("ambient").style.opacity=String(opacity*Math.min(.54,+$("brightness").value/55));
}
function coverProgress(){
  if(!coverFade)return 1;
  // Stay independent of the song clock. A slow first paint should not skip the fade.
  const now=clock();
  coverFade.elapsed+=Math.min(.05,now-coverFade.last);
  coverFade.last=now;
  const p=reducedMotion.matches?1:Math.min(1,coverFade.elapsed/.56);
  if(p>=1)coverFade=null;
  const opacity=p*p*(3-2*p);
  setCoverOpacity(opacity);
  return opacity;
}
function redraw(){
  if(!chart||!plan||Landing.visible())return;
  const t=pos();
  // With no override OrbitChart animates the entire canonical autoplay, including slide tails.
  View.render(ring,chart,t,+$("flow").value,+$("size").value,+$("touch").value,{
    center:$("center").value,rate,remain,
    skin:$("skin").value,effects:$("effects").value,judgeText:$("judgeText").checked,
    jacket:image,jacketReveal:coverProgress(),brightness:+$("brightness").value,
    rotateStars:$("rotate").checked,
    sensors:$("zones").checked,labels:$("labels").checked,
    hands:mode==="auto"?undefined:plan
  });
  const bpm=chart.bpm.findLast(b=>b[0]<=t*1000)?.[1]??chart.bpm[0]?.[1]??120;
  $("bpm").textContent=Number(bpm.toFixed(2));
  if(panel.classList.contains("spacious")){
    $("wing").hidden=$("keys").checked;
    $("wingProgress").value=state==="ready"?0:Math.max(0,t/chart.duration);
    $("wingTime").textContent=stamp(state==="ready"?0:t)+" / "+stamp(chart.duration);
    $("wingBpm").textContent=$("bpm").textContent+" BPM";
  }
  if(!document.fullscreenElement&&!panel.classList.contains("wide")&&(refresh||clock()-lastFrame>.04)){
    timeline(seeking??(state==="ready"?chart.start:t));lastFrame=clock();
  }
  refresh=false;
}
function timeline(t){
  const canvas=$("density"), w=canvas.clientWidth,h=canvas.clientHeight;
  if(!w||!h)return;
  const ratio=devicePixelRatio||1;
  if(canvas.width!==Math.round(w*ratio)||canvas.height!==Math.round(h*ratio)){
    canvas.width=Math.round(w*ratio);canvas.height=Math.round(h*ratio);
  }
  const ctx=canvas.getContext("2d"),p=(t-chart.start)/(chart.duration-chart.start);
  ctx.setTransform(ratio,0,0,ratio,0,0);ctx.clearRect(0,0,w,h);
  const step=w/chart.bins.length, peak=Math.max(...chart.bins,1);
  for(const [i,n] of chart.bins.entries()){
    const bar=3+Math.sqrt(n/peak)*(h-10);
    ctx.fillStyle=(i+.5)*step<=p*w?"#bca4ff":"#495266";
    ctx.fillRect(i*step,(h-bar)/2,Math.max(1,step*.66),bar);
  }
  ctx.fillStyle="#ece5ff";ctx.fillRect(Math.max(0,Math.min(w-2,p*w-1)),1,2,h-2);
  const tenths=state==="paused"||seeking!==null;
  const displayTime=tenths?Math.round(Math.max(0,t)*10):0;
  $("clock").textContent=tenths?stamp(displayTime/10)+"."+displayTime%10:stamp(t);
  $("total").textContent=stamp(chart.duration);
  canvas.setAttribute("aria-valuenow",Math.round(p*100));
  canvas.setAttribute("aria-valuetext",stamp(t)+" / "+stamp(chart.duration));
}
function update(){
  const label=playing?"暂停":state==="paused"?"继续播放":state==="end"?"重新播放":"播放";
  $("play").title=label+(mode==="auto"?" (Space / Enter)":" (Enter)");$("play").ariaLabel=label;
  $("playIcon").toggleAttribute("hidden",playing);$("pauseIcon").toggleAttribute("hidden",!playing);
  $("stageInfo").dataset.playing=String(playing);
  $("stageState").textContent=playing?"播放中":({paused:"已暂停",end:"已结束",ready:"待播放",loading:"加载中"})[state];
  $("mode").textContent=({manual:"手动",auto:"自动",replay:"回放"})[mode];
  for(const id of ["auto","manual"])$(id).setAttribute("aria-pressed",String(mode===id));
  $("replayMode").hidden=mode!=="replay";
  for(const id of ["auto","manual","play","prev","next","home","backHalf","aheadHalf","open","replays","library","difficulty","save","replay"])
    $(id).disabled=state==="loading";
  if(chart?.song<0)$("difficulty").disabled=true;
  $("stop").disabled=state==="ready"||state==="loading";
  $("toStart").disabled=state==="loading";
  $("landing").inert=state==="loading";
  $("landing").classList.toggle("loadingSong",state==="loading");
  $("speed").disabled=$("normalSpeed").disabled=state==="loading"||!!arrow?.active;
  $("density").setAttribute("aria-disabled",String(mode==="manual"));
  $("density").title=mode==="manual"?"手动模式可用 ±0.5s 微调":mode==="auto"?"点击或拖动跳转 · 左右键 ±5 秒，长按 3× 快退或快进":"点击或拖动跳转";
  adjustVolume();syncBackground();refresh=true;
}
function volume(node,value){
  if(node)node.gain.setTargetAtTime(value,sound.currentTime,.006);
}
function adjustVolume(){
  const musicLevel=+$("volume").value/100;
  volume(master,muted?0:1);
  volume(musicBus,musicLevel);
  volume(countIn?.bus,$("countIn").checked?+$("noteVolume").value/100:0);
  percussion?.configure(!muted&&$("sfx").checked,+$("noteVolume").value,channels);
  $("audition").classList.toggle("masterOff",muted||!$("sfx").checked||+$("noteVolume").value===0);
  $("loud").toggleAttribute("hidden",muted);$("silent").toggleAttribute("hidden",!muted);
  $("mute").ariaLabel=muted?"取消静音":"全部静音";
  $("mute").title=$("mute").ariaLabel+" (M)";
  $("volume").title="音乐音量 "+$("volume").value+"%";
}
function stopSound(){
  if(source){source.stop();source.disconnect();source=null;}
  percussion?.stop();
  countIn?.stop();
}
function musicBuffer(){
  if(playRate>0)return audioData;
  // AudioBufferSourceNode cannot play backwards. Reverse a copy only on demand.
  if(!reverseData){
    reverseData=sound.createBuffer(audioData.numberOfChannels,audioData.length,audioData.sampleRate);
    for(let c=0;c<audioData.numberOfChannels;c++){
      const out=reverseData.getChannelData(c);
      out.set(audioData.getChannelData(c));out.reverse();
    }
  }
  return reverseData;
}
function syncMusic(){
  if(source){source.stop();source.disconnect();source=null;}
  if(!playing||!audioData||!sound||sound.state!=="running")return;
  const speed=Math.abs(playRate);
  const buffer=musicBuffer();
  const start=origin+((playRate<0?buffer.duration:0)-offset("audioOffset")*speed)/playRate;
  const when=Math.max(sound.currentTime+.004,start);
  const skip=(when-start)*speed;
  if(skip>=buffer.duration)return;
  source=sound.createBufferSource();source.buffer=buffer;
  source.playbackRate.value=speed;
  source.connect(musicBus);source.start(when,skip);
}
function syncSound(){
  stopSound();
  if(!playing||!sound)return;
  // Chart second t is heard at origin + t / playRate. One-shot samples
  // retain their recorded pitch and are scheduled on the same clock.
  if(playRate<0&&audioData)musicBuffer();
  origin=sound.currentTime+.025-time/playRate;
  lastPos=time;
  syncMusic();
  if(playRate<0)return;
  startCues(time);
}
function startCues(from){
  countIn.start(chart.beats,from,origin,playRate);
  percussion.start(chart.hitScore,from,origin,mode==="auto",playRate);
}
function changePracticeRate(speed){
  if(!playing){
    setRate(speed);
    if(chart)prepareBeats();
    return;
  }
  // Retiming a running source avoids restarting the song for every slider
  // movement. Anchor the new slope at the next sample on the audio clock.
  const now=sound.currentTime,at=(now-origin)*playRate;
  setRate(speed);
  origin=now-at/speed;
  prepareBeats();
  if(source&&at>0&&offset("audioOffset")===0)source.playbackRate.value=speed;
  else syncMusic();
  percussion.stop();
  startCues(at);
}
async function enableAudio(){
  if(!sound){
    sound=new AudioContext({latencyHint:"interactive"});
    master=sound.createGain();
    countIn=new OrbitHits.CountIn(sound,master);
    countIn.ready=countIn.ready.catch(()=>tip("开场鼓边采样加载失败，请重新启动播放器"));
    musicBus=sound.createGain();musicBus.connect(master);
    // Transparent at ordinary levels, round off peaks during dense chords.
    const limiter=sound.createWaveShaper();
    limiter.curve=Float32Array.from({length:4097},(_,k)=>{
      const x=(k/2048-1)*4;
      return Math.abs(x)<.69?x:Math.sign(x)*(.69+.30*Math.tanh((Math.abs(x)-.69)/.30));
    });
    const trim=sound.createGain();trim.gain.value=.25;
    master.connect(trim).connect(limiter).connect(sound.destination);
    percussion=new OrbitHits.Mixer(sound,sampleNames);
    adjustVolume();
  }
  if(sound.state!=="running")await sound.resume();
  await Promise.all([percussion.ready,countIn.ready]);
  selectSoundPack();
}
function selectSoundPack(){
  const pack=$("soundPack").value;
  const available=percussion?.custom??new Set(sampleNames);
  const extras=Object.values(OrbitHits.alternate);
  const missing=extras.filter(name=>!available.has(name)).length;
  if(percussion?.sources){
    const switched=percussion.select(pack);
    if(switched&&playing&&playRate>0)
      percussion.start(chart.hitScore,(sound.currentTime-origin)*playRate,origin,mode==="auto",playRate);
    const sources=Object.values(percussion.sources);
    const count=sources.filter(name=>available.has(name)).length;
    $("soundSource").textContent="当前方案 · "+count+" 个 WAV"+(count<sources.length?"，"+(sources.length-count)+" 个合成音色":"");
  }else{
    $("soundSource").textContent=sampleNames.length?"已检测到 "+sampleNames.length+" 个本地 WAV":"内置合成音色";
  }
  if(pack==="majdata"&&missing)$("soundSource").textContent+=" · 缺少 "+missing+" 个采样，使用经典方案补齐";

}
function prepareChart(data){
  const prepared=View.prepare(data);
  prepared.judgeStart=data.start;
  prepared.hitScore=OrbitHits.score(prepared.notes);
  // Override the default first-leg estimate after OrbitChart sets n.spin (rad/s).
  for(const n of prepared.notes)if(n.headSpin!=null)n.spin=n.headSpin;
  return prepared;
}
function prepareBeats(){
  const first=View.firstAppearance(chart,+$("flow").value,+$("touch").value);
  chart.beats=$("countIn").checked?OrbitHits.countBeats(chart.notes[0].t,first,chart.bpm,chart.clockCount,Math.abs(playRate)):[];
  return first;
}
function prepareOpening(){
  const first=prepareBeats();
  // Extend only the player clock for short intros. Music stays at chart zero.
  const start=Math.min(chart.judgeStart,(chart.beats[0]??first)-.12*Math.abs(playRate));
  if(start!==chart.start)View.setStart(chart,start);
  return start;
}
async function init(r){
  epoch++; stopSound();playing=false;state="loading";held.clear();
  audioData=reverseData=image=null;seeking=null;coverFade=null;
  for(const el of artwork)el.hidden=true;
  chart=prepareChart(r.chart);
  $("beatCount").textContent=(chart.clockCount??4)+" 拍";
  if(!current){
    sampleNames=r.samples||[];
    loadSettings(r.settings||{});
    if(chart.initial==="manual")preferred="manual";
  }
  mode=chart.initial||preferred;
  setRate(practiceRate());
  time=prepareOpening();
  $("count").textContent=chart.library.length;
  sensors=chart.boundaries.map(([zone,points])=>{
    const path=new Path2D();
    for(const [x,y] of points)path.lineTo(x,y);
    path.closePath();
    return [zone,path];
  });
  totals=categories.map(c=>chart.notes.filter(n=>bucket(n)===c).length);
  makeRows("noteCounts",categories); makeRows("handGrades",gradeNames); clearPlan();
  document.title=chart.title+" · Orbit Lab / OrbitChart";
  $("title").textContent=chart.title;
  $("artist").textContent=chart.artist||"";
  $("wingTitle").textContent=chart.title;
  $("wingArtist").textContent=$("artist").textContent;
  $("wingLevel").textContent=(levels[chart.level]||chart.level)+"  "+levelText(chart.levels[chart.level]);
  $("designer").textContent=chart.des?"谱师　"+chart.des:"";
  for(const id of ["designer","artist","title"])$(id).title=$(id).textContent;
  songPicker.sync();
  $("difficulty").replaceChildren(...Object.entries(chart.levels).map(([k,v])=>new Option((levels[k]||k)+"  "+levelText(v),k,false,k===chart.level)));
  const id=++current;
  update();redraw();
  const [cover]=await Promise.all([
    (async()=>{
      if(!chart.cover)return null;
      const pic=new Image();pic.src="cover?"+id;
      for(const el of artwork)el.src=pic.src;
      await pic.decode();
      return pic;
    })().catch(()=>{if(id===current)tip("曲绘加载失败");return null;}),
    NoteSkin.ready,VisualEffects.ready,
    (async()=>{if(!chart.audio)return;
      const response=await fetch("audio?"+id);
      if(!response.ok)throw Error("音频读取失败");
      const data=await response.arrayBuffer();
      const decoded=await new OfflineAudioContext(2,1,48000).decodeAudioData(data);
      if(id===current)audioData=decoded;
    })().catch(()=>{if(id===current)tip(chart.audioFormat+" 音频读取或解码失败，仍可练习",6000);})
  ]);
  if(id!==current)return;
  if(cover){
    image=cover;
    for(const el of artwork)el.hidden=false;
    coverFade={last:clock(),elapsed:0};
  }
  state="ready";update();
  if(r.landing)Landing.show(r.landing);
  else Landing.hide();
  redraw();
  if(!VisualEffects.loaded){$("effects").value="vector";$("effects").options[0].disabled=true;tip("动态特效未能载入，已切换为原绘");}
  if(!NoteSkin.loaded){$("skin").value="vector";$("skin").options[0].disabled=true;tip("经典皮肤未能载入，已切换为原绘");}
  else if(chart.approx.length)tip(chart.approx.length+" 条轨迹使用分区插值");
  if(chart.wide)panel.classList.add("wide");
  if(chart.wide)tip("按 Enter 开始播放");
}
async function tick(at,withInput=false) {
  if(!chart || state==="loading")return;
  const serial=epoch;
  const packet={op:"tick",t:at>=chart.duration?at:Math.max(chart.judgeStart,at-judgeDelay())};
  if(withInput)packet.held=[...new Set(held.values())];
  const r=await send(packet);
  if(serial===epoch)accept(r);
}
function advancePlayback(){
  if(playing && playRate>0 && !pending){
    pending=true;
    percussion.schedule();
    const at=pos();
    tick(at).catch(fail).finally(()=>{pending=false;});
    if(at>=chart.duration){
      time=chart.duration;playing=false;stopSound();clearArrow();state="end";update();
    }
  }
}
function releaseInputs(){
  if(arrow)finishArrow(undefined,true).catch(fail);
  if(held.size===0)return;
  held.clear();
  if(mode==="manual")tick(pos(),true).catch(fail);
}
function syncBackground(){
  // A minimized window may stop receiving animation frames. Keep the judge
  // on the same absolute clock as the audio without drawing hidden frames.
  if(playing && (document.hidden||!document.hasFocus())){
    if(backgroundTimer===null)backgroundTimer=setInterval(()=>{
      if(document.hidden||clock()-lastPaint>.04)advancePlayback();
    },20);
  }else if(backgroundTimer!==null){
    clearInterval(backgroundTimer);backgroundTimer=null;
  }
}
function animate(){
  requestAnimationFrame(animate);
  if(document.hidden)return;
  lastPaint=clock();
  advancePlayback();
  if((playing||refresh||coverFade)&&!Landing.visible())redraw();
}
function setRate(value){
  playRate=value;
  if(chart)View.setPlaybackRate(chart,Math.abs(value));
}
function skip(seconds){
  const target=clampTime((state==="ready"&&seconds>0?0:pos())+seconds);
  return restart(mode,target,playing&&target<chart.duration,false,mode==="manual");
}
function clearArrow(){
  if(!arrow)return;
  clearTimeout(arrow.timer);
  if(arrow.active){
    setRate(practiceRate());
    prepareBeats();
    $("scanHint").hidden=true;
  }
  arrow=null;
}
function beginArrow(key){
  if(arrow)return;
  const press=arrow={key,direction:key==="ArrowLeft"?-1:1,active:false,run:playing};
  press.timer=setTimeout(async()=>{
    try{
      if(!playing)await enableAudio();
      if(arrow!==press)return;
      if(mode!=="auto"||state==="loading"||prefs.open||$("picker").open)return clearArrow();
      press.active=true;
      if(playing&&press.direction>0)changePracticeRate(3);
      else{
        time=pos();
        setRate(3*press.direction);
        prepareBeats();
        playing=true;state="playing";
        syncSound();
      }
      $("scanHint").textContent=press.direction<0?"◀◀ 3×":"3× ▶▶";
      $("scanHint").hidden=false;
      update();
    }catch(error){clearArrow();fail(error);}
  },280);
}
async function finishArrow(run,cancelTap=false){
  const press=arrow;
  if(!press)return;
  const at=pos();
  if(press.active&&press.direction>0&&(run??press.run)&&at<chart.duration){
    changePracticeRate(practiceRate());
    clearArrow();update();return;
  }
  clearArrow();
  if(!press.active){
    if(!cancelTap&&mode==="auto"&&!prefs.open&&!$("picker").open)
      await skip(press.direction*5);
    return;
  }
  // Rebuild the forward-only judge once, at the final scrub position.
  await restart(mode,at,(run??press.run)&&at<chart.duration);
}
for(const id of ["volume","speed"]){
  $(id).addEventListener("pointerup",()=>$(id).blur());
}
async function restart(next=mode,start=null,run=true,ready=false,manualSeek=false){
  if(state==="loading")return;
  clearArrow();
  if(start===null||ready)start=prepareOpening();
  const id=++epoch;
  playing=false;stopSound();held.clear();seeking=null;state="loading";update();
  if(run)await enableAudio();
  const target=manualSeek?start-judgeDelay():start;
  const r=await send({op:manualSeek?"seek":"restart",mode:next,t:target});
  if(id!==epoch)return;
  // The judge clamps negative pre-roll to its own start. Keep the earlier
  // player time until the audio clock catches up to the judge.
  accept(r,true);time=manualSeek||start<chart.judgeStart?start:r.t;playing=run;
  state=ready?"ready":playing?"playing":"paused";syncSound();update();redraw();
}
async function pause(){
  if(arrow?.active)return finishArrow(false);
  clearArrow();
  if(!playing)return;
  time=pos();playing=false;state="paused";stopSound();held.clear();update();
  await tick(time,true);
}
async function toggle(){
  if(playing)return pause();
  if(state==="loading")return;
  if(state!=="paused")return restart();
  await enableAudio();
  playing=true;state="playing";syncSound();update();
}
async function switchFile(op,extra={}){
  if(state==="loading")return;
  await pause();
  const lastState=state;
  state="loading";update();
  let r;
  try {r=await send({op,...extra});}
  finally {state=lastState;update();}
  if(r.cancel)return;
  if(r.chart)return init(r);
  if(r.reset){epoch++;accept(r,true);time=prepareOpening();state="paused";update();return toggle();}
}
function pressed(id,z){
  if(mode!=="manual"||!["playing","paused"].includes(state))return;
  if(z===held.get(id))return;
  if(z)held.set(id,z);else held.delete(id);
  tick(pos(),true).catch(fail);
}
function locate(evt){
  const b=ring.getBoundingClientRect(),r=240*Math.min((b.height-8)/550,(b.width-12)/550);
  const x=(evt.clientX-b.left-b.width/2)/r,y=(evt.clientY-b.top-b.height/2)/r;
  const d=Math.hypot(x,y),u=(Math.atan2(x,-y)*4/Math.PI+8)%8;
  if(d>1.145)return;
  if(d>1)return "K"+(Math.floor(u)+1);
  for(const [zone,path] of sensors)if(hitTest.isPointInPath(path,x,y))return zone;
  if(d<=.215)return "C";
  if(d>.47&&Math.abs(u-Math.round(u))<Math.min(.24,(d-.47)*1.35))return (d>=.782?"D":"E")+(Math.round(u)%8+1);
  return (d>=.606?"A":"B")+(Math.floor(u)+1);
}
ring.onpointerdown=e=>{
  ring.setPointerCapture(e.pointerId);
  if(mode!=="manual" && (document.fullscreenElement||panel.classList.contains("wide")))toggle().catch(fail);
  else pressed(e.pointerId,locate(e));
};
ring.onpointermove=e=>{if(ring.hasPointerCapture(e.pointerId))pressed(e.pointerId,locate(e));};
ring.onpointerup=ring.onlostpointercapture=ring.onpointercancel=e=>pressed(e.pointerId);
function action(id,fn){
  $(id).onclick=()=>{ $(id).blur();Promise.resolve().then(fn).catch(fail); };
}
async function selectMode(next){
  if(mode===next||state==="loading")return;
  preferred=next;
  await restart(next,null,playing,!playing);
}
async function changeTrack(step){
  if(state==="loading")return;
  const run=playing;
  await switchFile("song",songPicker.adjacent(step));
  if(run&&state==="ready")await restart();
}
action("backHalf",()=>skip(-.5));
action("aheadHalf",()=>skip(.5));
action("normalSpeed",()=>{$("speed").value=1;changed();});
action("play",toggle);
action("stop",()=>restart(mode,null,false,true));
action("home",()=>restart());
action("prev",()=>changeTrack(-1));
action("next",()=>changeTrack(1));
for(const id of ["auto","manual"])action(id,()=>selectMode(id));
action("open",()=>switchFile("open"));
action("replay",()=>switchFile("replay"));
action("save",async()=>{const r=await send({op:"save"});tip("已保存至 replays / "+r.saved);});
function menu(open){
  $("menu").hidden=!open;
  $("replays").setAttribute("aria-expanded",String(open));
}
$("replays").onclick=()=>menu($("menu").hidden);
document.addEventListener("click",e=>{if(!e.target.closest("#replays"))menu(false);});
action("mute",()=>{
  muted=!muted;adjustVolume();saveSettings();
});
action("expand",async()=>{
  if(panel.classList.contains("wide"))panel.classList.remove("wide");
  else if(document.fullscreenElement)await document.exitFullscreen();
  else await panel.requestFullscreen();
});
const songPicker=createSongPicker();
action("library",songPicker.open);
$("difficulty").onchange=()=>{$("difficulty").blur();switchFile("song",{id:chart.song,level:$("difficulty").value}).catch(fail);};
const track=$("density");
function dragTime(e){
  const b=track.getBoundingClientRect();
  const fraction=Math.max(0,Math.min(1,(e.clientX-b.left)/b.width));
  return chart.start+fraction*(chart.duration-chart.start);
}
track.onpointerdown=e=>{
  if(state==="loading"||!e.isPrimary||e.button!==0)return;
  if(mode==="manual")return tip("手动模式请用 ±0.5s 微调");
  track.setPointerCapture(e.pointerId);
  seeking=dragTime(e);refresh=true;
};
track.onpointermove=e=>{
  if(seeking!==null&&track.hasPointerCapture(e.pointerId)){seeking=dragTime(e);refresh=true;}
};
track.onpointerup=e=>{
  if(seeking===null||!track.hasPointerCapture(e.pointerId))return;
  seeking=null;track.blur();restart(mode,dragTime(e),playing).catch(fail);
};
track.onlostpointercapture=()=>{seeking=null;refresh=true;};
track.onkeydown=e=>{
  if(!["ArrowLeft","ArrowRight"].includes(e.code)||mode!=="replay")return;
  e.stopPropagation();e.preventDefault();
  restart(mode,Math.max(chart.start,Math.min(chart.duration,pos()+(e.code==="ArrowLeft"?-5:5))),playing).catch(fail);
};
for(let i=1;i<=10.25;i+=.25)$("touch").add(new Option(i>10?"SONIC":i.toFixed(2),i));
for(let i=70;i<=140;i+=5)$("size").add(new Option(i+"%",i/100,false,i===100));
function configure(){
  const speed=practiceRate();
  $("normalSpeed").textContent=speed.toFixed(2)+"×";
  $("speed").setAttribute("aria-valuetext",speed.toFixed(2)+" 倍");
  if(!arrow?.active&&playRate!==speed)changePracticeRate(speed);
  if(chart&&state==="ready")time=prepareOpening();
  $("flowValue").textContent=+$("flow").value>10?"SONIC":(+$("flow").value).toFixed(2);
  $("brightnessValue").textContent=$("brightness").value+"%";
  $("mixLevel").textContent=$("noteVolumeValue").textContent=$("noteVolume").value+"%";
  if(!coverFade)setCoverOpacity(1);
  $("labels").disabled=!$("zones").checked;
  $("keyGuide").hidden=!$("keys").checked;
  for(const id of ["flow","brightness","volume","noteVolume","speed"]){
    const slider=$(id);
    const p=(slider.value-slider.min)/(slider.max-slider.min);
    slider.style.setProperty("--pct",(p*100)+"%");
  }
  selectSoundPack();adjustVolume();refresh=true;
}
const defaults={speed:1,flow:8,touch:7.5,size:1,brightness:15,volume:80,noteVolume:100,audioOffset:0,judgeOffset:0,center:"combo",soundPack:"classic",skin:"classic",effects:"visual",judgeText:false,labels:false,zones:false,rotate:true,keys:false,sfx:true,countIn:true};
const textual=new Set(["center","soundPack","skin","effects"]);
const channels={};
const channelNames={
  tap:"TAP 正解音",hold:"HOLD 正解音",judge:"TAP / HOLD 判定音",ex:"EX",
  touch:"TOUCH",touchhold:"触摸长按",slide:"SLIDE",breakslide:"绝赞滑轨",break:"BREAK",firework:"烟花"
};
let saveTimer, savedPrefs=null, saving=null, resetAll=false;
const draftKey="orbit-prefs:"+location.pathname;
function restore(values){
  muted=values.muted===true;
  for(const name of Object.keys(channelNames)){
    const saved=values.channels?.[name]??(name==="judge"?values.channels?.tap:null);
    channels[name]={enabled:saved?.enabled!==false,volume:Number.isInteger(saved?.volume)?Math.min(150,Math.max(0,saved.volume)):100};
    renderChannel(name);
  }
  for(const [id,value] of Object.entries(defaults)){
    const el=$(id);
    if(typeof value==="boolean")el.checked=values[id]??value;
    else{
      el.value=values[id]??value;
      if(el.value==="")el.value=value;
    }
  }
  configure();
}
function snapshotSettings(){
  const values={muted,channels:structuredClone(channels)};
  for(const id of Object.keys(defaults)){
    const el=$(id);
    values[id]=el.type==="checkbox"?el.checked:textual.has(id)?el.value:el.type==="number"?Math.round(offset(id)*1000):+el.value;
  }
  return values;
}
function saveStatus(label,error=false){
  $("saveStatus").textContent=label;
  $("saveStatus").classList.toggle("failed",error);
}
function loadSettings(values){
  restore(values);
  savedPrefs=snapshotSettings();
  // sessionStorage is scoped to this tab. A refresh during a pending write
  // can replay the last edit even if the old WebSocket was already closed.
  let draft;
  try{draft=JSON.parse(sessionStorage.getItem(draftKey));}catch{}
  if(draft?.values&&draft.previous){
    savedPrefs=draft.previous;
    restore(draft.values);
    resetAll=!!draft.resetAll;
    saveSettings();
  }
}
function rememberDraft(){
  if(!savedPrefs)return;
  const values=snapshotSettings();
  try{sessionStorage.setItem(draftKey,JSON.stringify({previous:savedPrefs,values,resetAll}));}catch{}
  saveStatus("保存中…");
}
async function flushSettings(){
  try{
    while(true){
      const values=snapshotSettings(),force=resetAll;
      if(!force&&JSON.stringify(values)===JSON.stringify(savedPrefs))break;
      resetAll=false;
      try{await send({op:"settings",values,previous:force?null:savedPrefs});}
      catch(e){resetAll||=force;throw e;}
      savedPrefs=values;
    }
    try{sessionStorage.removeItem(draftKey);}catch{}
    saveStatus("已保存");
    return true;
  }catch(e){
    saveStatus("保存失败 · "+e.message,true);
    if(!prefs.open)tip("设置未保存 · "+e.message,6000);
    return false;
  }
}
function saveSettings(){
  clearTimeout(saveTimer);saveTimer=null;
  if(!savedPrefs)return Promise.resolve(false);
  rememberDraft();
  if(!saving)saving=flushSettings().finally(()=>{saving=null;});
  return saving;
}
function changed(){
  configure();rememberDraft();clearTimeout(saveTimer);
  saveTimer=setTimeout(saveSettings,100);
}
for(const id of Object.keys(defaults)){
  const el=$(id);
  el.oninput=()=>{
    if(id==="volume")muted=false;
    if(el.type==="number"){rememberDraft();return;}
    changed();
  };
  el.onchange=()=>{
    if(el.type==="number"){
      el.value=Math.round(offset(id)*1000);
      if(id==="audioOffset")syncMusic();
    }
    saveSettings();
  };
}
for(const btn of document.querySelectorAll("[data-delta]")){
  btn.onclick=()=>{
    const el=btn.parentElement.querySelector("input");
    el.value=+el.value+Number(btn.dataset.delta);
    el.onchange();
  };
}
function renderChannel(name){
  const {enabled,volume}=channels[name];
  const toggle=$("gate-"+name),slider=$("gain-"+name);
  toggle.setAttribute("aria-pressed",String(enabled));
  toggle.title=(enabled?"关闭 ":"开启 ")+channelNames[name];
  slider.value=volume;
  slider.style.setProperty("--pct",volume/1.5+"%");
  slider.setAttribute("aria-valuetext",volume+"%");
  $("level-"+name).textContent=volume+"%";
}
for(const [name,label] of Object.entries(channelNames)){
  const tile=document.createElement("div");
  tile.className="channel";
  tile.innerHTML=`<button type="button" class="gate" id="gate-${name}">${label}</button>
    <button type="button" class="listen" title="试听 ${label}" aria-label="试听 ${label}"><svg viewBox="0 0 16 16" class="solid" aria-hidden="true"><path d="M4 2.5Q4 1 5.4 2l8 5q1.5 1 0 2l-8 5Q4 15 4 13.5Z"/></svg></button>
    <div><input type="range" aria-label="${label} 音量" id="gain-${name}" min="0" max="150" step="1">
    <output id="level-${name}" for="gain-${name}"></output></div>`;
  $("audition").append(tile);
  $("gate-"+name).onclick=()=>{
    channels[name].enabled=!channels[name].enabled;
    renderChannel(name);changed();
  };
  const slider=$("gain-"+name);
  slider.oninput=()=>{
    channels[name].volume=+slider.value;
    renderChannel(name);changed();
  };
  slider.onchange=saveSettings;
  tile.querySelector(".listen").onclick=async()=>{
    await enableAudio();
    muted=false;$("sfx").checked=true;changed();
    percussion.audition(name,channels[name].volume);
  };
}
window.addEventListener("pagehide",()=>{if(saveTimer&&ws.readyState===1)saveSettings();});
const prefs=$("prefs");
function showRenderer(){
  const info=$("gpuName");
  if(!info.hidden)return;
  const canvas=document.createElement("canvas");
  const gl=canvas.getContext("webgl2");
  if(!gl)return;
  const ext=gl.getExtension("WEBGL_debug_renderer_info");
  if(ext){
    const value=gl.getParameter(ext.UNMASKED_RENDERER_WEBGL);
    const name=value.match(/^ANGLE \([^,]+, (.*?) (?:\(0x|Direct3D|,)/)?.[1]||value;
    info.textContent="渲染设备 · "+name;
    info.title=value;
    info.hidden=false;
  }
  gl.getExtension("WEBGL_lose_context")?.loseContext();
}
action("settings",async()=>{
  if(playing&&mode==="manual")await pause();
  prefs.showModal();
  showRenderer();
});
async function closeSettings(){
  if(await saveSettings())prefs.close();
}
prefs.onclick=e=>{
  if(e.target===prefs&&e.clientX<prefs.getBoundingClientRect().left)closeSettings();
};
prefs.oncancel=e=>{e.preventDefault();closeSettings();};
action("done",closeSettings);
action("closePrefs",async()=>{await saveSettings();prefs.close();});
action("defaults",()=>{resetAll=true;restore(defaults);syncMusic();saveSettings();prefs.querySelector(".prefBody").scrollTop=0;});
function keyzone(e){
  if(e.code==="Space")return "C";
  const rows=["JKL;ASDF","UIOPQWER","12345678"];
  const c=e.code==="Semicolon"?";":e.code.replace(/^(Key|Digit)/,"");
  for(let i=0;i<rows.length;i++){
    const j=rows[i].indexOf(c);
    if(c.length===1 && j>=0)return (e.shiftKey?"DEK":"ABK")[i]+(j+1);
  }
}
document.onkeydown=e=>{
  if(prefs.open||$("picker").open)return;
  if(Landing.visible()){
    if(e.ctrlKey&&e.code==="KeyF"||e.code==="Enter"&&e.target.tagName!=="BUTTON"){
      e.preventDefault();if(!e.repeat)$("startLibrary").click();
    }else if(e.code==="F2"||e.code==="F11"){
      e.preventDefault();if(!e.repeat)$(e.code==="F2"?"startImport":"startExpand").click();
    }
    return;
  }
  if(e.ctrlKey&&e.code==="KeyF"){e.preventDefault();$("library").click();return;}
  if(e.ctrlKey||e.metaKey||e.altKey)return;
  const k=e.code;
  if(k==="Escape"&&!$("menu").hidden){menu(false);return;}
  if((e.target===$("volume")||e.target===$("speed"))&&["ArrowLeft","ArrowRight","Home","End"].includes(k))return;
  if(e.target.tagName==="SELECT"&&["Enter","Space","ArrowUp","ArrowDown"].includes(k))return;
  const shortcuts={Enter:"play",Tab:mode==="auto"?"manual":"auto",KeyM:"mute",F1:"keys",F2:"open",F3:"replay",F4:"save",Home:"home",F11:"expand"};
  if(k==="Escape"&&panel.classList.contains("wide")){panel.classList.remove("wide");return;}
  if(!chart||state==="loading")return;
  if(mode==="auto"&&["Space","ArrowLeft","ArrowRight"].includes(k)){
    e.preventDefault();
    if(e.repeat)return;
    if(k==="Space")$("play").click();
    else beginArrow(k);
    return;
  }
  const z=keyzone(e);
  if(!shortcuts[k]&&!z&&!["ArrowLeft","ArrowRight","Minus","Equal","Period"].includes(k))return;
  e.preventDefault();if(e.repeat)return;
  if(shortcuts[k])$(shortcuts[k]).click();
  else if(z)pressed(k,z);
  else if(k==="Minus"||k==="Equal"){$("flow").value=+$("flow").value+(k==="Minus"?-.25:.25);changed();}
  else if(k==="Period"){
    (async()=>{
      if(state==="ready")await restart(mode,chart.start,false);
      await pause();time=Math.min(chart.duration,time+1/60);await tick(time,true);
    })().catch(fail);
  }else{
    const d=$("difficulty");
    if(d.disabled)return;
    d.selectedIndex=(d.selectedIndex+(k==="ArrowRight"?1:-1)+d.length)%d.length;
    d.onchange();
  }
};
document.onkeyup=e=>{
  if(arrow?.key===e.code)finishArrow().catch(fail);
  if(held.has(e.code))pressed(e.code);
};
window.addEventListener("blur",()=>{releaseInputs();syncBackground();});
window.addEventListener("focus",syncBackground);
document.addEventListener("visibilitychange",()=>{
  if(document.hidden)releaseInputs();
  syncBackground();
  advancePlayback();
  refresh=true;
});
new ResizeObserver(([entry])=>{
  const {width,height}=entry.contentRect;
  const wide=width>=1000 && height>=415 && width-height>=440;
  panel.classList.toggle("spacious",wide);
  panel.style.setProperty("--rail",Math.max(0,(width-height)/2)+"px");
  $("wing").hidden=!wide||$("keys").checked;
  refresh=true;
}).observe($("stage"));
new ResizeObserver(()=>refresh=true).observe(ring);
new ResizeObserver(()=>refresh=true).observe(track);
document.addEventListener("fullscreenchange",()=>{refresh=true;});
Landing.bind();restore(defaults);update();animate();

