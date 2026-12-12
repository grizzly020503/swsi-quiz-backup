const {chromium}=require('playwright');const fs=require('fs');const [,,D]=process.argv;
const files=fs.readdirSync(D+'/svg').filter(f=>f.endsWith('.svg')).sort();
const uri=f=>'data:image/svg+xml;base64,'+Buffer.from(fs.readFileSync(D+'/svg/'+f,'utf8')).toString('base64');
(async()=>{const b=await chromium.launch();const p=await b.newPage({deviceScaleFactor:1});fs.mkdirSync(D+'/png',{recursive:true});
const report={};
for(const f of files){const n=f.replace('.svg','');
 for(const s of [512,192,180,60,32,16]){await p.setViewportSize({width:s,height:s});
  await p.setContent(`<body style="margin:0"><img src="${uri(f)}" style="width:${s}px;height:${s}px;display:block"></body>`);
  await p.screenshot({path:`${D}/png/${n}_${s}.png`,clip:{x:0,y:0,width:s,height:s}});}
 // analysis at 512: bg = corner pixel; mark pixels = differ from bg
 await p.setViewportSize({width:512,height:512});
 await p.setContent(`<body style="margin:0"><canvas id=c width=512 height=512></canvas></body>`);
 report[n]=await p.evaluate(async(u)=>{const im=new Image();im.src=u;await im.decode();const c=document.getElementById('c').getContext('2d');c.drawImage(im,0,0,512,512);
  const d=c.getImageData(0,0,512,512).data;const bg=[d[0],d[1],d[2]];let maxR=0,count=0;const cols={};
  for(let y=0;y<512;y++)for(let x=0;x<512;x++){const i=(y*512+x)*4;const df=Math.abs(d[i]-bg[0])+Math.abs(d[i+1]-bg[1])+Math.abs(d[i+2]-bg[2]);
   if(df>24){count++;const r=Math.hypot(x-255.5,y-255.5);if(r>maxR)maxR=r;const k=[d[i],d[i+1],d[i+2]].map(v=>Math.round(v/8)*8).join(',');cols[k]=(cols[k]||0)+1;}}
  const L=(r,g,b)=>{const f=v=>{v/=255;return v<=.03928?v/12.92:Math.pow((v+.055)/1.055,2.4)};return .2126*f(r)+.7152*f(g)+.0722*f(b)};
  const main=Object.entries(cols).sort((a,b)=>b[1]-a[1])[0][0].split(',').map(Number);
  const l1=L(...bg),l2=L(...main);const cr=(Math.max(l1,l2)+.05)/(Math.min(l1,l2)+.05);
  return {bg:bg.join(','),main:main.join(','),contrast:+cr.toFixed(2),coverage:+(count/512/512).toFixed(3),maxRadiusFrac:+(maxR/256).toFixed(3),maskable_safe:maxR<=204.8};},uri(f));
}
fs.writeFileSync(D+'/tech_checks.json',JSON.stringify(report,null,1));console.log(JSON.stringify(report,null,1));await b.close();})();
