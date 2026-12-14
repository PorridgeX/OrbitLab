"use strict";
// Visual Maimai: texture sprites and animation tracks from the supplied build.
// All times are chart seconds. No wall clock or mutable particle simulation.
const VisualEffects=(()=>{
  const images={},unit=49,quarter=Math.PI/2;
  let tracks,loaded=false;
  const paths=["hit_ball","hit_effect_star_0","hit_effect_star_1","hit_effect_star_2","firework","Knob"];
  const ready=Promise.all([
    fetch("effects/curves.json").then(response=>response.json()).then(data=>{tracks=data;}),
    ...paths.map(async name=>{
      const img=new Image();img.src="effects/"+name+".png";
      await img.decode();images[name]=img;
    })
  ]).then(()=>{
    // Material tint is constant per sprite. Cache once, outside the frame loop.
    function tint(img,color){
      const canvas=document.createElement("canvas");
      canvas.width=img.width;canvas.height=img.height;
      const c=canvas.getContext("2d");
      c.drawImage(img,0,0);c.globalCompositeOperation="source-in";
      c.fillStyle=color;c.fillRect(0,0,img.width,img.height);
      return canvas;
    }
    images.touch=tint(images.hit_effect_star_2,"#fbc605");
    images.spark=tint(images.Knob,"#ffff00");
    const [from,to]=tracks.particles[1].color;
    images.sparks=Array.from({length:12},(_,i)=>tint(images.hit_effect_star_2,
      "rgb("+from.map((v,k)=>Math.round(v+(to[k]-v)*i/11)).join(",")+")"));
    loaded=true;
  }).catch(err=>console.warn("Visual Maimai effects",err));

  // Unity keyframes store time, value, incoming tangent and outgoing tangent.
  function curve(rows,t){
    if(t<=rows[0][0])return rows[0][1];
    for(let i=1;i<rows.length;i++){
      const a=rows[i-1],b=rows[i];
      if(t>b[0])continue;
      const dt=b[0]-a[0],u=(t-a[0])/dt,v=1-u;
      return a[1]*(1+2*u)*v*v+b[1]*(1+2*v)*u*u+dt*u*v*(a[3]*v-b[2]*u);
    }
    return rows.at(-1)[1];
  }
  function draw(c,img,w,h=w){
    if(w>.01)c.drawImage(img,-w/2,-h/2,w,h);
  }
  function light(c,scale,alpha){
    c.save();c.globalAlpha*=alpha;draw(c,images.hit_ball,542*unit/100*scale);c.restore();
  }
  function burst(c,age,touch){
    const a=touch?tracks.touch:tracks.tap;
    const size=curve(a.scale,age)*unit/100;
    if(!touch&&age<.25)light(c,curve(tracks.tapLight,age),curve(tracks.tapAlpha,age));
    const big=touch?images.touch:images.hit_effect_star_0,small=images.hit_effect_star_1;
    const s=touch ? .5 : .8;
    // The outer layer follows the two position tracks. The inner layer has
    // fixed radii, a 45-degree offset, and half the parent scale.
    for(let ring=0;ring<2;ring++){
      const d1=unit*(ring ? .70:curve(a.big,age)),d2=unit*(ring ? .65:curve(a.small,age));
      c.save();
      if(ring){c.rotate(-quarter/2);c.scale(.5,.5);}
      for(let j=0;j<4;j++){
        c.save();c.rotate(-quarter/2);c.translate(0,-d1);
        draw(c,big,big.width*size*s,big.height*size*s);c.restore();
        c.save();c.translate(0,-d2);c.rotate(-Math.PI/9);
        draw(c,small,small.width*size*.4,small.height*size*.4);c.restore();
        c.rotate(quarter);
      }
      c.restore();
    }
  }
  // Reconstruct each burst deterministically. Integrate velocity limiting
  // at 60 Hz once per initial speed, then sample by age for arbitrary seeks.
  const pathsBySpeed=new Map();
  function distance(p,speed,t){
    speed=Math.round(speed*32)/32;
    let path=pathsBySpeed.get(speed);
    if(!path){
      path=[0];let v=speed;
      for(let f=1;f<=45;f++){
        path.push(path.at(-1)+v/60);
        v=(v-p.dampen*Math.max(0,v-p.limit))*Math.exp(-p.drag/60);
      }
      pathsBySpeed.set(speed,path);
    }
    const frame=Math.max(0,t*60),i=Math.floor(frame);
    return unit*(p.radius+path[i]+(path[i+1]-path[i])*(frame-i));
  }
  function particles(c,p,age,seed,hold){
    if(age<0||age>=p.life)return;
    let x=(seed^0xa9b34f21)>>>0;
    const rand=()=>{x=(Math.imul(x,1664525)+1013904223)>>>0;return x/4294967296;};
    const range=([lo,hi])=>lo+(hi-lo)*rand();
    const count=p.count[0]+Math.floor(rand()*(p.count[1]-p.count[0]+1));
    const scale=curve(p.scale,age/p.life)*unit;
    for(let j=0;j<count;j++){
      const a=rand()*Math.PI*2,speed=range(p.speed),w=scale*range(p.size);
      const r=distance(p,speed,age),dx=Math.cos(a),dy=Math.sin(a);
      c.save();c.translate(r*dx,r*dy);
      if(hold){
        const trail=r-distance(p,speed,age-.03);
        c.rotate(a);c.beginPath();c.moveTo(-trail,0);c.lineTo(0,-w*.18);c.lineTo(0,w*.18);
        c.closePath();c.fillStyle="#fff593b0";c.fill();draw(c,images.spark,w);
      }else draw(c,images.sparks[Math.floor(rand()*12)],w);
      c.restore();
    }
  }
  function firework(c,t,seed,gap){
    // The original sprite starts fully transparent. Give close hits a visible
    // first frame, then rejoin the unmodified animation at its brightness peak.
    const peak=tracks.fireAlpha[1][0];
    if(gap<peak && t<peak){
      const density=1-gap/peak;
      t+=(peak-t)*density*(1-.65*Math.exp(-t/.025));
    }
    if(t<.5){
      const rotations=tracks.fireRotation,index=t*60,i=Math.floor(index);
      const angle=rotations[i]+(rotations[i+1]-rotations[i])*(index-i);
      c.save();c.rotate(angle);c.globalAlpha*=curve(tracks.fireAlpha,t);
      draw(c,images.firework,10.8*unit*curve(tracks.fireScale,t));c.restore();
    }
    particles(c,tracks.particles[1],t,seed,false);
    particles(c,tracks.particles[2],t,seed^0x5f3759df,false);
  }
  function impact(c,n,xy,age,size,release,angle){
    if(age<0)return;
    const holding=n.kind.endsWith("hold")&&n.end>n.t&&!release;
    if(!holding&&age>=(n.firework ? .7 : .5))return;
    c.save();
    if(n.firework&&!holding){
      c.beginPath();c.arc(0,0,242,0,Math.PI*2);c.clip();
    }
    c.translate(...xy);
    const seed=(Math.round(n.t*10000)^Math.imul(n.key+1,0x45d9f3b))>>>0;
    if(n.firework&&!holding)firework(c,age,seed,n.fireworkGap);
    c.scale(size,size);
    if(holding){
      const tick=Math.floor(age*10+1e-7);
      for(let k=Math.max(0,tick-1);k<=tick;k++){
        const t=Math.max(0,age-k/10);
        particles(c,tracks.particles[0],t,seed^Math.imul(k+1,2654435761),true);
      }
    }else if(age<.5){
      c.rotate(angle);
      burst(c,age,n.kind.startsWith("touch"));
    }
    c.restore();
  }
  return {ready,get loaded(){return loaded;},impact};
})();
