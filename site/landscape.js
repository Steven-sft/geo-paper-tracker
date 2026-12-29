// A deterministic pen-and-ink mountain panorama. All geometry is decorative.
(() => {
  const el = document.querySelector('#mountains'), c = el.getContext('2d')
  let seed=403
  const rand=()=> (seed=seed*16807%2147483647)/2147483647
  const noise=Array.from({length:2048},()=>rand()-.5)
  function rough(x,n=6) {
    let v=0
    for(let i=0;i<n;i++){
      const a=Math.floor(x), f=x-a
      v+=(noise[a%2048]*(1-f)+noise[(a+1)%2048]*f)*(.54**i)
      x=x*2.05+17
    }
    return v
  }
  c.scale(2,2)
  function line(points,color,width=.8,fill=false){
    c.beginPath()
    for(const [x,y] of points)c.lineTo(x,y)
    if(fill){c.fillStyle=color;c.fill()}
    else {c.strokeStyle=color;c.lineWidth=width;c.stroke()}
  }
  const W=1240,H=215
  for(let x=0;x<W;x+=70)line([[x,0],[x,H]],'#589c941c')
  for(let y=0;y<H;y+=54)line([[0,y],[W,y]],'#589c941c')
  for(let x=0;x<W;x+=140)for(let y=54;y<H;y+=108){
    line([[x-3,y],[x+3,y]],'#1c756e55')
    line([[x,y-3],[x,y+3]],'#1c756e55')
  }
  // Contours in the sky
  for(let i=0;i<43;i++){
    const p=[]
    for(let x=0;x<=W;x+=3){
      let y=27+Math.sin(x/110+i*.03)*40+Math.cos(x/49-i*.026)*9+rough(x/104+10+i*.01,3)*17
      y+=i*5.2-115
      if(x>1040) y-= (x-1040)*.45
      p.push([x,y])
    }
    line(p,i%5?'#4c948c21':'#4c948c36',.7)
  }
  c.fillStyle='#f1a567'
  c.beginPath();c.arc(829,80,42,0,Math.PI*2);c.fill()
  for(let i=0;i<68;i++){
    const x=735+rand()*170,y=38+rand()*80
    line([[x,y],[x+rand()*85,y]],'#f3fbf54a',rand()*1.2)
  }
  function ridge(nodes,tint,amplitude,trees=0,ink=0) {
    const offset=rand()*1000
    const top=Array.from({length:W+1},(_,x)=>{
      let i=nodes.findIndex(v=>v[0]>x)
      const [a,b]=nodes[i-1], [d,e]=nodes[i]
      return b+(e-b)*(x-a)/(d-a)+rough(offset+x/29,7)*amplitude
    })
    const path=top.map((y,x)=>[x,y])
    const gradient=c.createLinearGradient(0,Math.min(...top),0,H+5)
    gradient.addColorStop(0,tint);gradient.addColorStop(1,trees===2?'#115752':'#c6e1d8')
    line([...path,[W,H],[0,H]],gradient,0,true)
    if(ink){
      for(let j=0;j<110;j++) {
        const points=[]
        for(let x=1;x<W;x+=2){
          const xx=Math.min(W,Math.max(0,Math.round(x+j*.88*Math.sin(x/46+j*.007))))
          points.push([x,top[xx]+j*(1.35+.5*Math.sin(x/64))])
        }
        line(points,'rgba(240,252,240,'+ink+')',.55)
      }
    }
    if(trees) for(let k=0;k<2800;k++){
      const x=Math.floor(rand()*W),y=top[x]+rand()*10,h=(1+rand()**3*7)*trees
      const color=rand()>.4?tint:'#19615e88'
      line([[x,y],[x,y-h]],color,.6)
      for(let j=0;j<3;j++){
        const dy=y-h+j*h*.22,b=h*(.09+j*.032)
        line([[x,dy],[x-b,dy+h*.47],[x+b,dy+h*.47]],color,0,true)
      }
    }
    return top
  }
  ridge([[0,177],[335,145],[432,113],[546,122],[641,75],[695,104],[777,90],[801,105],[872,81],[922,105],[1090,58],[1241,110]],'#b6d5ca',15)
  ridge([[0,192],[450,172],[543,110],[568,113],[642,132],[733,98],[790,115],[820,126],[907,88],[968,104],[1031,83],[1146,121],[1241,79]],'#91bfb5',18,0,.18)
  ridge([[0,203],[476,173],[605,144],[673,113],[753,140],[857,124],[911,90],[932,84],[978,50],[1004,74],[1042,88],[1090,127],[1241,86]],'#52948e',20,0,.32)
  ridge([[0,224],[437,189],[524,173],[586,143],[620,149],[668,133],[751,164],[847,147],[922,159],[1066,110],[1115,87],[1155,106],[1241,77]],'#45867f',11,0,.2)
  // Lake
  line([[0,176],[W,176],[W,H],[0,H]],'#c1ddd6',0,true)
  for(let i=0;i<1050;i++){
    const x=rand()*W,y=176+rand()*41
    line([[x,y],[x+rand()*75,y]],rand()>.47?'#f3f5eaa8':'#538f874f',rand()*.9)
  }
  ridge([[0,218],[470,210],[578,183],[622,175],[661,158],[712,170],[767,184],[831,196],[859,209],[915,224],[955,198],[1051,174],[1122,138],[1190,123],[1241,130]],'#387872',8,.68,.16)
  ridge([[0,252],[516,224],[591,205],[679,192],[753,218],[946,226],[1010,201],[1112,190],[1190,160],[1241,142]],'#185b56',6,2,.17)
  for(const [x,y,s] of [[713,68,1],[694,78,.72],[739,62,.58],[726,80,.56],[765,70,.46]]){
    c.beginPath();c.moveTo(x-7*s,y-2*s);c.quadraticCurveTo(x-2*s,y-2*s,x,y+1*s);c.quadraticCurveTo(x+1*s,y-2*s,x+7*s,y-4*s)
    c.strokeStyle='#255756';c.lineWidth=1.3*s;c.stroke()
  }
  // Fine print grain
  const im=c.getImageData(0,0,el.width,el.height)
  for(let i=0;i<im.data.length;i+=4){
    const g=(rand()-.5)*19
    for(let j=0;j<3;j++) im.data[i+j]+=g
  }
  c.putImageData(im,0,0)
})()
