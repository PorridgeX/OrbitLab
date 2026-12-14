"use strict";
// Visual Maimai: texture sprites and animation tracks from the supplied build.
// All times are chart seconds. No wall clock or mutable particle simulation.
const VisualEffects=(()=>{
  const images={},unit=49,quarter=Math.PI/2;
  let tracks,loaded=false;
  const paths=["hit_ball","hit_effect_star_1","hit_effect_star_2","firework"];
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
      // Keep repeated offline captures consistent with the first sprite draw.
      const c=canvas.getContext("2d",{willReadFrequently:true});
      c.drawImage(img,0,0);c.globalCompositeOperation="source-in";
      c.fillStyle=color;c.fillRect(0,0,img.width,img.height);
      return canvas;
    }
    images.touch=tint(images.hit_effect_star_2,"#fbc605");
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
  // Cache the soft outline once. Only the placement and scale change per hit.
  function outline(star){
    const tile=document.createElement("canvas");
    tile.width=tile.height=192;
    const c=tile.getContext("2d",{willReadFrequently:true}), count=star?10:6;
    c.translate(96,96);
    c.lineJoin="round";
    c.beginPath();
    for(let i=0;i<count;i++){
      const a=i*2*Math.PI/count-quarter, r=star && i%2 ? 39 : 72;
      c.lineTo(r*Math.cos(a),r*Math.sin(a));
    }
    c.closePath();
    for(const [width,color] of [[32,"#ffb4000d"],[22,"#ffd1251a"],[15,"#ffdd283e"],
      [10,"#ffed4e85"],[6,"#fff56cee"],[3,"#ffffc8ee"]]){
      c.lineWidth=width;c.strokeStyle=color;c.stroke();
    }
    // Preblur the small tiles once; dense chords should not blur a full frame.
    const frames=[tile];
    for(let i=1;i<=8;i++){
      const soft=document.createElement("canvas");
      soft.width=soft.height=tile.width;
      const g=soft.getContext("2d",{willReadFrequently:true});
      g.filter="blur("+i+"px)";
      g.drawImage(tile,0,0);
      frames.push(soft);
    }
    return frames;
  }
  const hexagon=outline(false),star=outline(true);
  // In local key coordinates: outermost offset, bend on the way home,
  // starting and final radii, rotation and time of maximum separation.
  const outlines=[
    {x:  0,y:  0,bx: -2,by:  3,r:15,end:22,tilt:.21,spin: .36,peak:.16},
    {x: 19,y:-14,bx:  6,by:  5,r: 8,end:16,tilt:.56,spin:-.84,peak:.14},
    {x: 21,y: 16,bx: -1,by: -9,r:13,end:20,tilt:.13,spin: .64,peak:.22},
    {x:-21,y: 15,bx:  6,by:  7,r:10,end:19,tilt:-.2,spin:-.55,peak:.18},
    {x:-16,y:-17,bx: -8,by:  3,r:11,end:17,tilt:.32,spin: .92,peak:.25},
  ];
  const burstLife=br=>br ? .36 : .32;
  function smooth(t){
    const u=Math.min(1,Math.max(0,t));
    return u*u*(3-2*u);
  }
  function outlineBurst(c,age,br,visual,outer,size){
    const p=age/burstLife(br);
    if(p>=1)return;
    // Local X follows the tangent of the judgment ring. Spread the centers
    // along it without stretching the hexagons or the stars themselves.
    const spread=outer ? 1.5 : 1;
    const scale=(outer ? 1.2 : 1)*(br ? 1.2 : 1);
    const tiles=br?star:hexagon;
    const blur=smooth((p-.56)/.4);
    const tile=tiles[Math.round(blur*(tiles.length-1))];
    if(visual && age<.12)light(c,.6*curve(tracks.tapLight,age*2),.3*curve(tracks.tapAlpha,age*2));
    // At large note sizes, move the burst inward as it opens to keep the
    // outer tips inside the playfield. The initial flash stays on the key.
    if(outer && size>1)c.translate(0,34*(size-1)/size*smooth(p/.18));
    c.globalAlpha*=1-smooth((p-.60)/.40);
    for(const shape of outlines){
      const launch=1-Math.max(0,1-p/shape.peak)**3;
      const home=smooth((p-shape.peak)/(.96-shape.peak));
      const reach=launch*(1-home), bend=4*home*(1-home);
      const radius=shape.r*(.42+.58*launch)+(shape.end-shape.r)*smooth(p);
      c.save();
      c.translate((shape.x*reach+shape.bx*bend)*spread,shape.y*reach+shape.by*bend);
      c.rotate(shape.tilt+shape.spin*(.23*launch+.77*home));
      draw(c,tile,radius*(192/72)*scale);
      c.restore();
    }
  }
  function touchBurst(c,age){
    const a=tracks.touch;
    const size=curve(a.scale,age)*unit/100;
    const big=images.touch,small=images.hit_effect_star_1;
    // The outer layer follows the two position tracks. The inner layer has
    // fixed radii, a 45-degree offset, and half the parent scale.
    for(let ring=0;ring<2;ring++){
      const d1=unit*(ring ? .70:curve(a.big,age)),d2=unit*(ring ? .65:curve(a.small,age));
      c.save();
      if(ring){c.rotate(-quarter/2);c.scale(.5,.5);}
      for(let j=0;j<4;j++){
        c.save();c.rotate(-quarter/2);c.translate(0,-d1);
        draw(c,big,big.width*size*.5,big.height*size*.5);c.restore();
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
  function particles(c,p,age,seed){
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
      draw(c,images.sparks[Math.floor(rand()*12)],w);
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
    particles(c,tracks.particles[1],t,seed);
    particles(c,tracks.particles[2],t,seed^0x5f3759df);
  }
  function duration(n,visual){
    if(n.firework)return visual ? .7 : .92;
    if(n.br||!n.kind.startsWith("touch"))return burstLife(n.br);
    return visual ? .5 : ClassicTouch.duration(n,true);
  }
  function impact(c,n,xy,age,size,release,angle,visual=loaded){
    if(age<0 || age>=duration(n,visual))return;
    const touch=n.kind.startsWith("touch");
    if(touch&&!visual){
      c.save();c.rotate(angle);
      ClassicTouch.impact(c,n,[0,-Math.hypot(...xy)],age,size,release);
      c.restore();
      if(!n.br)return;
    }
    c.save();
    if(visual&&n.firework){
      c.beginPath();c.arc(0,0,242,0,Math.PI*2);c.clip();
    }
    c.translate(...xy);
    if(visual&&n.firework){
      const seed=(Math.round(n.t*10000)^Math.imul(n.key+1,0x45d9f3b))>>>0;
      firework(c,age,seed,n.fireworkGap);
    }
    c.scale(size,size);c.rotate(angle);
    if(!touch||n.br)outlineBurst(c,age,n.br,visual,!touch,size);
    else if(age<.5){
      if(n.kind==="touch")ClassicTouch.tapAccent(c,n,age);
      touchBurst(c,age);
    }
    c.restore();
  }
  return {ready,get loaded(){return loaded;},duration,impact};
})();
