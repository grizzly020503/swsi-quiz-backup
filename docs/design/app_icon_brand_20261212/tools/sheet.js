// usage: node sheet.js DIR out.png  -> contact sheet of all svg at 200 and 60 and 16
const {chromium}=require('playwright');const fs=require('fs');const [,,D,out]=process.argv;
const files=fs.readdirSync(D+'/svg').filter(f=>f.endsWith('.svg')).sort();
const cell=f=>{const s=fs.readFileSync(D+'/svg/'+f,'utf8');const u='data:image/svg+xml;base64,'+Buffer.from(s).toString('base64');
return `<div style="text-align:center;font:12px sans-serif;color:#555"><img src="${u}" style="width:200px;height:200px;border-radius:44px;display:block"><div style="display:flex;gap:10px;justify-content:center;align-items:end;margin:8px 0"><img src="${u}" style="width:60px;height:60px;border-radius:13px"><img src="${u}" style="width:32px;height:32px;border-radius:7px"><img src="${u}" style="width:16px;height:16px"></div>${f}</div>`};
(async()=>{const b=await chromium.launch();const p=await b.newPage({viewport:{width:1400,height:400},deviceScaleFactor:1});
await p.setContent(`<body style="margin:0;padding:20px;background:#e7e7ea;display:flex;gap:24px;flex-wrap:wrap">${files.map(cell).join('')}</body>`);
await p.screenshot({path:out,fullPage:true});await b.close();})();
