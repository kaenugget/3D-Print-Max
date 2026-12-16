// Run from the checkout with @napi-rs/canvas 0.1.80 and ffmpeg. Writes an MP4 to stdout.
// The clip uses the same three measured synthetic strokes as printmax demo.
const { createCanvas, loadImage } = require('@napi-rs/canvas')
const { execFileSync } = require('node:child_process')
const { once } = require('node:events')
const { writeFileSync } = require('node:fs')
const measure = (...flags) => execFileSync(process.env.PYTHON || 'python3', ['printmax', 'demo', ...flags], { encoding: 'utf8' })
const data = JSON.parse(measure('--json'))
const terminal = measure().split('\n').filter(line => /^    [123] /.test(line))
const W=1280, H=720, fps=24, seconds=42
const canvas=createCanvas(W,H), g=canvas.getContext('2d')
const ink='#162b36', paper='#f7f6f0', mint='#087d62', grey='#46606a'
const pink='#e90091', orange='#a44e00', red='#bf3144'
const ease=x => (x=Math.min(1,Math.max(0,x)), x*x*(3-2*x))
function box(x,y,w,h,c,r=0) {
  g.fillStyle=c; g.beginPath();g.roundRect(x,y,w,h,r);g.fill()
}
function text(s,x,y,size,c=ink,bold=false,mono=false){
  g.font=(bold?'bold ':'')+size+'px '+(mono?'Menlo, monospace':'Arial, sans-serif')
  g.fillStyle=c;g.fillText(s,x,y)
  if(x+g.measureText(s).width>W-24) throw Error('Overlong caption '+s)
}
function polygon(points,c){
  g.beginPath();for (const [x,y] of points)g.lineTo(x,y);g.closePath();g.fillStyle=c;g.fill()
}
function frameHeader(t, label){
  box(0,0,W,H,paper)
  for(let i=2;i>=0;i--)polygon([[50,33+i*7],[72,23+i*7],[94,33+i*7],[72,43+i*7]], [pink,ink,mint][i])
  text('3D PRINT MAX',110,51,26,ink,true)
  text('COASTER TEST   /   '+label,775,49,19,grey,true,true)
  box(52,82,1176,1,'#c8ceca')
  box(52,658,1176,3,'#dee2da'); box(52,658,1176*t/seconds,3,pink)
  text('Synthetic slice   /   Depth exaggerated for clarity',52,697,17,grey,false,true)
  text('kaenugget / 3D-Print-Max',955,697,18,grey,false,true)
}
function block(cx,cy,angle,tilt,lift,index,fix){
  const project=(x,y,z)=>[cx+x*Math.cos(angle)-y*Math.sin(angle),
    cy+(x*Math.sin(angle)+y*Math.cos(angle))*Math.cos(tilt)-z*Math.sin(tilt)]
  let z=0
  for (const [i,h] of [50,30,40].entries()){
    const white = (index===2 || (index===1 && !i)) && !fix
    const c=white?['#fff','#cad3d7','#95a9b0']:[pink,'#bd006c','#870452']
    let l=z+lift*i, top=l+h-1
    const p=v=>[[-120,-84],[120,-84],[120,84],[-120,84]].map(([x,y])=>project(x,y,v))
    const a=p(l),b=p(top)
    polygon([a[1],a[2],b[2],b[1]],c[2]);polygon([a[2],a[3],b[3],b[2]],c[1])
    polygon(b,c[0])
    for(let j=-80;j<=80;j+=6)polygon([project(-120,j,top),project(120,j,top),project(120,j+1,top),project(-120,j+1,top)],'#19364114')
    z+=h
  }
}
function samples(t,expansion,reveal,fix=0){
  box(52,232,1176,311,'#e0e7e5',18)
  for (let i=0;i<3;i++){
    const x=253+i*386, actual=fix>=0.5
    const p=(actual?data.after:data.before)[i], colour=[mint,orange,red][actual?0:i]
    const a=0.10+0.25*expansion+0.03*Math.sin(t*0.8)
    const cy=383+83*expansion
    g.beginPath();g.ellipse(x,cy+49,140,38,0,0,Math.PI*2);g.fillStyle='#17253810';g.fill()
    block(x,cy,a,0.03+expansion*1.08,expansion*32,i,actual)
    g.save();g.globalAlpha=reveal
    text('0'+(i+1)+'   '+p.slot,x-126,573,18,grey,true,true)
    text(p.magenta_mm.toFixed(2)+' mm',x+16,573,21,colour,true,true)
    text(['Meets target','Too thin','Wrong spool'][actual?0:i],x-123,615,30,colour,true)
    g.restore()
  }
}
async function main(){
  const before=await loadImage('examples/agent-check/proof.png')
  const after=await loadImage('docs/prints/corrected.png')
  const single=process.argv[2]
  for(let f=0;f<seconds*fps;f++){
    const t=f/fps
    if(single && ![3,10,18,26,33,39].includes(t))continue
    if(t<14){
      const show=ease((t-4.6)/1.4)
      frameHeader(t,'01   FIND THE PROBLEM')
      text(t<5?'Would you print 80 of these?':'Two strokes need fixing.',52,151,52,ink,true)
      text('The design calls for at least 0.36 mm of magenta on each stroke.',54,202,28,grey)
      samples(t,show,ease((t-5.4)/0.7))
      if(t<5)text('One stroke looks white. Can you spot the other problem?',54,605,30,ink,true)
    }else if(t<22){
      frameHeader(t,'02   MEASURE THE SLICE')
      text('Check the file before you print.',52,156,49,ink,true)
      box(52,200,1176,336,ink,18)
      text('$ '+('python3 printmax demo'.slice(0,Math.floor((t-14)*22))),94,268,29,'#92f3d2',true,true)
      if(t>15.1)text('Stroke       Magenta         Slot    Finding',94,336,26,'#a6bbc3',false,true)
      terminal.forEach((line,i)=>{
        if(t>15.4+i*0.5) text(line.trim(),94,389+i*54,26,['#91f5c7','#ffca75','#ff98ae'][i],true,true)
      })
      text('Both pink strokes look alike from above. Check how deep the colour goes.',54,604,27,grey)
    }else if(t<30){
      frameHeader(t,'03   RECHECK THE FIX')
      text(t<26?'Change the fill and depth.':'Recheck the corrected slice.',52,151,49,ink,true)
      text('Use magenta from A2 on stroke 3. Extend it through the bottom layer of stroke 2.',54,200,26,grey)
      samples(t,1-0.93*ease((t-24.9)/1.1)+0.93*ease((t-26)/1.2),1,t-25.5)
    }else if(t<36){
      frameHeader(t,'04   INSPECT THE PROOF')
      text('Before',56,136,32,ink,true);text('After',662,136,32,ink,true)
      g.drawImage(before,56,153,500,480);g.drawImage(after,662,153,500,480)
    }else{
      frameHeader(t,'05   TRY IT YOURSELF')
      text('Start with one coaster.',52,190,65,ink,true)
      text('Check a cooled swatch over the real backing.',54,255,34,grey)
      text('Your filament may need a different thickness.',54,301,34,grey)
      box(52,369,1176,112,ink,18)
      text('$ python3 printmax demo',94,438,36,'#92f3d2',true,true)
      text('Run from the download with Python 3.11 or later.',54,550,28,ink,true)
      text('The demo runs offline without a printer or an AI account.',54,595,26,grey)
    }
    if(single) writeFileSync(single+'/shot'+t+'.png',canvas.toBuffer('image/png'))
    else if(!process.stdout.write(canvas.data())) await once(process.stdout,'drain')
  }
}
main().catch(err=>{console.error(err);process.exit(1)})
