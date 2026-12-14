"use strict";
// Original percussion voices, synthesised once at the output device's sample rate.
const OrbitHits=(()=>{
  function createBank(ctx,bank={}){
    const sr=ctx.sampleRate,tau=2*Math.PI;
    function voice(name,length,peak,build){
      if(Object.hasOwn(bank,name))return; // Decoded WAVs always take priority.
      const buffer=ctx.createBuffer(1,Math.ceil(sr*length),sr);
      const out=buffer.getChannelData(0);
      function tone(freq,level,decay,drop=0,delay=0,attack=.00055){
        const start=Math.round(delay*sr);
        for(let i=start;i<out.length;i++){
          const t=(i-start)/sr;
          const phase=freq*t+drop*.009*(1-Math.exp(-t/.009));
          out[i]+=level*Math.sin(tau*phase)*Math.exp(-t/decay)*Math.min(1,t/attack);
        }
      }
      function noise(level,decay,low,high,delay=0,attack=.0004){
        let seed=71523,x=0,y=0;
        const a=1-Math.exp(-tau*low/sr),b=1-Math.exp(-tau*high/sr);
        const start=Math.round(delay*sr);
        for(let i=start;i<out.length;i++){
          seed=(Math.imul(1664525,seed)+1013904223)>>>0;
          const white=seed/2147483648-1;
          x+=a*(white-x);y+=b*(white-y);
          const t=(i-start)/sr;
          out[i]+=level*(y-x)*Math.exp(-t/decay)*Math.min(1,t/attack);
        }
      }
      build(tone,noise,out);
      let max=.001;
      for(let i=0;i<out.length;i++){
        out[i]=Math.tanh(out[i]*1.55)*Math.min(1,(out.length-i)/(.009*sr));
        max=Math.max(max,Math.abs(out[i]));
      }
      for(let i=0;i<out.length;i++)out[i]*=peak/max;
      bank[name]=buffer;
    }
    // Pitched attack plus a short wooden contact. The upstream mixer layers
    // answer and judgment, so neither of these contains the other.
    voice("answer_classic",.102,.85,(t,n)=>{
      t(865,.83,.019,480);t(1720,.39,.013,250);
      n(.46,.008,1800,12000);
    });
    voice("judge_classic",.107,.96,(t,n)=>{
      t(332,.73,.019,440);t(553,.27,.019);n(2,.011,980,12200);n(.9,.011,700,6500,.004);
    });
    voice("judge_ex_classic",.165,.96,(t,n)=>{
      t(385,.65,.022,360);n(1.45,.016,1200,10800);
      t(2200,.51,.032);t(3300,.25,.021,0,.014);
    });
    voice("touch_classic",.195,.91,(t,n)=>{
      t(1250,.76,.034,-600);t(2500,.36,.028,-800);
      t(1860,.43,.027,0,.02);n(.5,.009,2400,11000);
    });
    voice("touch_Hold_riser",1.35,.85,(t,n,out)=>{
      for(let i=0;i<out.length;i++){
        const u=i/out.length,phase=tau*(310+245*u)*i/sr;
        out[i]=(.28+.42*u)*(.9+.1*Math.sin(26*tau*u))*(Math.sin(phase)+.26*Math.sin(2*phase));
      }
    });
    voice("touch_hanabi",.62,.86,(t,n)=>{
      t(158,.72,.074,190);n(1.35,.087,650,12000);
      for(let j=1;j<=16;j++)n(.87-j*.04,.014,3400,12100,.04+j*.023+Math.sin(j*32)*.016);
    });
    function fanfare(t,n,base){
      n(.65,.091,1100,13500);
      for(const [i,k] of [1,1.25,1.5,2].entries()){
        t(base*k,.51,.108,-85,.012*i,.009);
        t(base*k*2.01,.16,.075,-110,.012*i,.005);
      }
    }
    voice("break_cheer_classic",.58,.89,(t,n)=>fanfare(t,n,659));
    voice("break_judge_classic",.205,.96,(t,n)=>{
      t(155,.86,.054,245);t(1318,.49,.036);n(1.95,.018,700,11000);
    });
    voice("break_slide_cheer_classic",.63,.95,(t,n)=>fanfare(t,n,880));
    voice("break_slide_judge_classic",.29,.98,(t,n)=>{
      t(193,.79,.041,528);t(1760,.47,.053);t(2640,.32,.042,0,.012);n(1.72,.018,900,11000);
    });
    // A continuous swept noise band and two gliding partials give the
    // slide a distinct travel sound even on a headless track.
    function sweep(br){
      return (t,n,out)=>{
        let seed=25891,a=0,b=0,phase=0;
        for(let i=0;i<out.length;i++){
          const u=i/out.length,sec=i/sr;
          seed=(Math.imul(seed,1664525)+1013904223)>>>0;
          const white=seed/2147483648-1;
          const freq=(br?1.24:1)*(340+1030*(1-Math.exp(-6*u))-870*u*u);
          a+=(1-Math.exp(-tau*freq*.83/sr))*(white-a);
          b+=(1-Math.exp(-tau*freq*5/sr))*(white-b);
          phase+=tau*freq/sr;
          const env=Math.min(1,sec/.011)*(1-u)**1.22;
          out[i]=env*(1.3*(b-a)+.32*Math.sin(phase)+.11*Math.sin(phase*1.502));
        }
        n(.84,.022,500,9900);
        if(br){t(1318,.44,.135,-520);t(1975,.41,.119,-720,.022);}
      };
    }
    voice("slide_classic",.64,.97,sweep(false));
    voice("break_slide_start_classic",.70,1,sweep(true));
    return bank;
  }

  const isGlide=ev=>ev.name==="slide_classic"||ev.name==="break_slide_start_classic";
  const examples={
    tap:{kind:"tap"},ex:{kind:"tap",ex:true},hold:{kind:"hold",end:.43},
    touch:{kind:"touch"},touchhold:{kind:"touchhold",end:.95},
    break:{kind:"tap",br:true},firework:{kind:"touch",firework:true},
    slide:{kind:"slide",shoot:0,end:.72},breakslide:{kind:"slide",br:true,shoot:0,end:.72}
  };
  // Both packs share touch_Hold_riser and touch_hanabi. The supplied
  // Majdata pack has one completion sample for a BREAK slide.
  const alternate={
    answer_classic:"answer",judge_classic:"tap_perfect",judge_ex_classic:"tap_ex",
    touch_classic:"touch",slide_classic:"slide",break_slide_start_classic:"slide_break_start",
    break_judge_classic:"break_tap",break_cheer_classic:"break",
    break_slide_cheer_classic:"break_slide"
  };
  class Mixer{
    constructor(ctx,files=[]){
      this.ctx=ctx;
      this.api=createHitAudio();
      this.custom=new Set();
      this.recent=new Map();
      this.ready=this.load(files);
    }
    async load(files){
      const ctx=this.ctx;
      const decoded=Object.create(null);
      await Promise.all(files.map(async name=>{
        try{
          const response=await fetch("sfx/"+name+".wav");
          if(!response.ok)return;
          decoded[name]=await ctx.decodeAudioData(await response.arrayBuffer());
          this.custom.add(name);
        }catch{ /* Unreadable samples retain the built-in voice. */ }
      }));
      this.decoded=decoded;
      const spare=new Set(Object.values(alternate));
      this.classic=createBank(ctx,Object.fromEntries(Object.entries(decoded).filter(([k])=>!spare.has(k))));
      // hitsounds.js retains this object. Replace its slots when changing packs,
      // keeping already-decoded buffers, the music clock and mixer gains intact.
      this.bank={...this.classic};
      hitSampleBanks.set(ctx.sampleRate,Promise.resolve(this.bank));
      await this.api.load(ctx);
      this.select("classic");
    }
    select(pack){
      if(!this.classic||this.pack===pack)return false;
      this.stop();
      this.pack=pack;
      this.sources={};
      for(const [slot,base] of Object.entries(this.classic)){
        const alt=pack==="majdata"?alternate[slot]:null;
        const file=alt&&this.decoded[alt]?alt:slot;
        this.sources[slot]=file;
        this.bank[slot]=this.decoded[file]||base;
      }
      if(pack==="majdata"&&this.decoded.break_slide){
        delete this.bank.break_slide_judge_classic;
        delete this.sources.break_slide_judge_classic;
      }
      return true;
    }
    configure(enabled,volume,channels={}){
      const levels={};
      for(const [name,{enabled:on,volume:v}] of Object.entries(channels))
        levels[name]=on?v/100:0;
      this.api.configure({enabled,volume,...levels});
    }
    stop(){
      this.api.stop();this.recent.clear();this.events=[];this.index=0;
    }
    trigger(ev,when,elapsed=0,speed=1){
      const now=this.ctx.currentTime;
      if(!this.bank[ev.name])return;
      if(isGlide(ev)&&this.custom.has(this.sources[ev.name])){
        // Leave WAV pitch intact. On seek, start inside the original clip.
        elapsed/=speed;
        speed=1;
        if(elapsed>=this.bank[ev.name].duration)return;
        ev={...ev,end:elapsed?ev.t+this.bank[ev.name].duration:null};
      }
      this.api.trigger(ev,Math.max(now,when),speed,elapsed);
    }
    overlaps(ev,time){
      if(isGlide(ev)&&this.custom.has(this.sources[ev.name]))return time<ev.t+this.bank[ev.name].duration*this.speed;
      return ev.end!==null&&time<ev.end;
    }
    start(score,from,origin,auto,speed=1){
      this.speed=speed;
      this.events=auto?score:score.filter(isGlide);
      this.origin=origin;
      this.index=0;
      while(this.index<this.events.length&&this.events[this.index].t<from-1e-6){
        const ev=this.events[this.index++];
        if(this.overlaps(ev,from))this.trigger(ev,origin+from/speed,from-ev.t,speed);
      }
      this.schedule();
    }
    schedule(){
      const now=this.ctx.currentTime;
      while(this.index<this.events.length){
        const ev=this.events[this.index],when=this.origin+ev.t/this.speed;
        if(when>now+1.5)break;
        if(when>=now-.025)this.trigger(ev,when,0,this.speed);
        else if(this.overlaps(ev,(now-this.origin)*this.speed))
          this.trigger(ev,now,(now-when)*this.speed,this.speed);
        this.index++;
      }
    }
    judge(packet,notes){
      const pending=new Map();
      const play=(id,end,t)=>{
        const n=notes[id];
        for(const ev of this.api.events([n])){
          if(!this.api.audible(ev))continue;
          if(isGlide(ev))continue; // The chart clock already launched the slide.
          if((ev.t>n.t)!==end)continue;
          if(Math.abs(t-(this.recent.get(ev.name)??-Infinity))<.001)continue;
          const key=ev.name+":"+Math.round(t*1000);
          const prior=pending.get(key);
          if(!prior)pending.set(key,{ev,t});
          else if(prior.ev.group!==ev.group){
            prior.ev.routes??={[prior.ev.group]:prior.ev.level};
            prior.ev.routes[ev.group]=ev.level;
          }
        }
      };
      for(const [id,g,t] of packet.heads)if(g<7)play(id,false,t);
      for(const [id,g,,t] of packet.events)if(g<7){
        const n=notes[id];
        play(id,n.kind==="slide"||(n.kind.endsWith("hold")&&n.end>n.t),t);
      }
      for(const {ev,t} of pending.values()){
        this.recent.set(ev.name,t);
        this.trigger(ev,this.ctx.currentTime,0,this.speed);
      }
    }
    audition(name,volume=100){
      const start=this.ctx.currentTime+.025;
      const note=examples[name==="judge"?"tap":name];
      for(const ev of score([{t:0,end:0,...note}])){
        if(ev.group!==name)continue;
        this.trigger({...ev,group:"preview",level:ev.level*volume/100},start+ev.t);
      }
    }
  }
  function score(notes){
    const events=HitAudio.events(notes);
    const ends=new Map();
    for(const n of notes)if(n.kind==="slide"){
      const key=Math.round(n.shoot*1e6)+":"+Number(n.br||false);
      ends.set(key,Math.max(n.end,ends.get(key)??-Infinity));
    }
    for(const ev of events)if(isGlide(ev)){
      const key=Math.round(ev.t*1e6)+":"+Number(ev.group==="breakslide");
      // Stretch only our generated sweep. OrbitChart uses its own sustain
      // envelope and seek handling for events with an explicit end.
      ev.end=Math.max(ev.t+.32,ends.get(key));
    }
    return events;
  }
  // Walk back from the first hit in musical beats. Tempo timestamps are in
  // milliseconds, while note times and the Web Audio clock use seconds.
  const rimLength=.16; // duration of sfx/count-in-rim.wav
  function countBeats(hit,appearance,tempos,count=4,speed=1){
    let t=hit,i=tempos.length-1;
    while(i>0&&tempos[i][0]/1000>=t)i--;
    function previous(){
      let left=1;
      while(i>0){
        const boundary=tempos[i][0]/1000;
        const beats=(t-boundary)*tempos[i][1]/60;
        if(beats>left)break;
        left-=beats;t=boundary;i--;
      }
      t-=left*60/(tempos[i]?.[1]??120);
      return t;
    }
    const beats=[];
    while(beats.length<count){
      const last=t,at=previous();
      if(!Number.isFinite(at)||at>=last)return [];
      if(at+rimLength*speed<=appearance+1e-8)beats.push(at);
    }
    return beats.reverse();
  }

  class CountIn{
    constructor(ctx,master){
      this.ctx=ctx;
      this.bus=ctx.createGain();
      this.bus.connect(master);
      this.nodes=new Set();
      this.ready=this.load();
    }
    async load(){
      const response=await fetch("sfx/count-in-rim.wav");
      if(!response.ok)throw Error("鼓边采样读取失败");
      this.buffer=await this.ctx.decodeAudioData(await response.arrayBuffer());
    }
    start(beats,from,origin,speed=1){
      this.stop();
      if(!this.buffer)return;
      for(const at of beats){
        if(at<from)continue;
        const node=this.ctx.createBufferSource();
        node.buffer=this.buffer;
        node.connect(this.bus);
        this.nodes.add(node);
        node.onended=()=>{node.disconnect();this.nodes.delete(node);};
        node.start(origin+at/speed);
      }
    }
    stop(){
      for(const node of this.nodes){node.stop();node.disconnect();}
      this.nodes.clear();
    }
  }
  return {Mixer,score,createBank,examples,alternate,countBeats,CountIn};
})();
