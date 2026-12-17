"use strict";
// Visual Maimai 经典 sprites. Unit conversions use the 480-unit judgment circle.
const NoteSkin=(()=>{
  const images=Object.create(null), names=[];
  const turn=Math.PI*2, clamp=v=>Math.min(1,Math.max(0,v));
  for(const base of ["tap","hold","star","star_double"]){
    for(const suffix of ["","_ex","_each","_break"])names.push(base+suffix);
  }
  for(const suffix of ["","_each","_break"]){
    names.push("slide"+suffix);
    for(let i=0;i<11;i++)names.push("wifi"+suffix+"_"+i);
  }
  names.push("touch","touch_each","touch_point","touch_point_each",
    "touchhold_0","touchhold_1","touchhold_2","touchhold_3","touchhold_border");
  let loaded=false;
  const ready=Promise.all(names.map(async name=>{
    const img=new Image();
    img.src="skin/"+name+".png";
    await img.decode();
    images[name]=img;
  })).then(()=>{loaded=true;},err=>console.warn("经典皮肤",err));

  // The note faces carry a baked black drop shadow. Only EX notes drop it:
  // their coloured glow sits behind the face and the shadow would read as a
  // dark rim. Non-EX notes keep the original sprite untouched.
  const shadowless=Object.create(null);
  function stripShadow(name){
    if(shadowless[name])return shadowless[name];
    const img=images[name],canvas=document.createElement("canvas");
    canvas.width=img.width;canvas.height=img.height;
    const g=canvas.getContext("2d",{willReadFrequently:true});
    g.drawImage(img,0,0);
    const data=g.getImageData(0,0,canvas.width,canvas.height);
    const p=data.data;
    let changed=false;
    for(let i=0;i<p.length;i+=4)
      if(p[i+3]&&Math.max(p[i],p[i+1],p[i+2])<160){p[i+3]=0;changed=true;}
    if(changed)g.putImageData(data,0,0);
    return (shadowless[name]=canvas);
  }

  // The EX halo sprites are white; tint them with the note's own colour.
  const exTint={tap:"#ff8fd0",star:"#8fd8ff",each:"#ffec80",br:"#ffb066"};
  const glows=Object.create(null);
  function exGlow(key,n,star){
    const color=n.br?exTint.br:n.each?exTint.each:star?exTint.star:exTint.tap;
    const id=key+"|"+color;
    if(glows[id])return glows[id];
    const img=images[key+"_ex"];
    const canvas=document.createElement("canvas");
    canvas.width=img.width;canvas.height=img.height;
    const g=canvas.getContext("2d");
    g.drawImage(img,0,0);
    g.globalCompositeOperation="source-in";
    g.fillStyle=color;g.fillRect(0,0,canvas.width,canvas.height);
    glows[id]=canvas;
    return canvas;
  }
  function suffix(n){return n.br?"_break":n.each?"_each":"";}
  function centered(c,key,scale){
    const img=typeof key==="string"?images[key]:key,w=img.width*scale,h=img.height*scale;
    c.drawImage(img,-w/2,-h/2,w,h);
  }
  function face(c,n,t,rotate){
    const star=n.kind==="star",key=star?(n.doubleStar?"star_double":"star"):"tap";
    if(star&&rotate)c.rotate((t-n.t)*(n.spin??4));
    if(!star)c.rotate((n.key-.5)*turn/8);
    const scale=star ? .52 : .49;
    if(n.ex)centered(c,exGlow(key,n,star),scale);
    centered(c,n.ex?stripShadow(key+suffix(n)):key+suffix(n),scale);
  }
  function hold(c,n,length,s){
    // The ~104 px wide face needs 120 px between tips for a regular hexagon.
    // The 200 px sprite has 10/12 px padding. Preserve 30 px of straight
    // rail even when head and tail coincide, then extend by travel only.
    c.rotate(-Math.PI/2);
    const unit=.49*s,w=122*unit,cap=56*unit;
    const top=-70*unit,bottom=length+72*unit;
    function strips(img){
      const join=top+cap,span=bottom-top-2*cap;
      // Overdraw a single source pixel at each join to prevent hairline gaps.
      c.drawImage(img,0,56,122,88,-w/2,join-unit,w,span+2*unit);
      c.drawImage(img,0,0,122,56,-w/2,top,w,cap);
      c.drawImage(img,0,144,122,56,-w/2,bottom-cap,w,cap);
    }
    if(n.ex)strips(exGlow("hold",n,false));
    strips(n.ex?stripShadow("hold"+suffix(n)):images["hold"+suffix(n)]);
  }
  function touch(c,n,t,lead,size){
    if(t>n.end||lead<=0)return;
    const p=clamp(1+(t-n.t)/lead),close=Math.expm1(5*clamp((p-.2)/.8))/Math.expm1(5);
    const held=n.kind==="touchhold",variant=n.each?"_each":"";
    c.save();c.translate(...n.xy);c.scale(size,size);
    c.globalAlpha*=clamp(p/.2);
    // Visual Maimai uses a 4.8-unit judgment radius and 100 sprite pixels per unit.
    const holdUnit=240/4.8/100;
    if(held&&t>n.t){
      const f=clamp((t-n.t)/Math.max(.001,n.end-n.t));
      c.save();c.beginPath();c.moveTo(0,0);
      c.arc(0,0,Math.hypot(211,210)*holdUnit/2,-Math.PI/2,-Math.PI/2+turn*f);c.closePath();c.clip();
      centered(c,"touchhold_border",holdUnit);c.restore();
    }
    c.save();
    // Hold wedges travel 0.30 units along the diagonals. The pivot Y is measured from the bottom.
    if(held)c.rotate(-3*Math.PI/4);
    const k=held?holdUnit:.44;
    const y=held?(30*(1-close)-82*(1-.7735814))*k:1+20*(1-close)-20*k;
    for(let i=0;i<4;i++){
      c.drawImage(images[held?"touchhold_"+i:"touch"+variant],-56*k,y,112*k,82*k);
      c.rotate(Math.PI/2);
    }
    c.restore();
    if(held)centered(c,"touch_point",holdUnit);
    else centered(c,"touch_point"+variant,.4);
    c.restore();
  }
  function note(c,n,t,lead,flow,size,rotate=true,head){
    if(n.kind.startsWith("touch"))return touch(c,n,t,lead,size);
    head ??= ClassicMotion.outer(flow,n.hs,n.t-t);
    const s=head.scale*size;
    if(s<.01)return;
    const a=(n.key*45-112.5)*Math.PI/180;
    c.save();
    if(n.kind==="hold"){
      const tail=ClassicMotion.outer(flow,n.hs,n.end-t);
      c.rotate(a);c.translate(tail.r,0);
      hold(c,n,head.r-tail.r,s);
    }else{
      c.translate(head.r*Math.cos(a),head.r*Math.sin(a));
      c.scale(s,s);face(c,n,t,rotate);
    }
    c.restore();
  }
  function traveler(c,n,x,y,angle,radius){
    c.save();c.translate(x,y);c.rotate(angle+Math.PI/2);
    centered(c,"star"+suffix(n),radius/55);c.restore();
  }
  function arrow(c,n,x,y,angle,size){
    c.save();c.translate(x,y);c.rotate(angle+Math.PI);
    centered(c,"slide"+suffix(n),.475*size);c.restore();
  }
  function fan(c,n,i,a,b,d,size){
    const img=images["wifi"+suffix(n)+"_"+i];
    // Each PNG is a pre-angled V. Align the joint to the middle path,
    // and the two ends to the outside paths, even when the size changes.
    const angle=Math.atan2(b[1]-(a[1]+d[1])/2,b[0]-(a[0]+d[0])/2);
    const inset=i===10?20:10, bottom=[18,19,21,25,25,26,27,27,27,27,34][i];
    const arm=(img.width-2*inset)/(1+Math.SQRT1_2);
    const scale=Math.hypot(a[0]-b[0],a[1]-b[1])/arm;
    c.save();c.translate(b[0],b[1]);c.rotate(angle);
    c.scale(1+(size-1)*.3,1);c.rotate(-3*Math.PI/8);c.scale(scale,scale);
    c.drawImage(img,-inset-arm,bottom-img.height);
    c.restore();
  }
  return {ready,get loaded(){return loaded;},note,traveler,arrow,fan};
})();
