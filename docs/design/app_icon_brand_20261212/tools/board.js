const {chromium}=require('playwright');const fs=require('fs');const [,,D,out,list]=process.argv;
const files=(list?list.split(','):fs.readdirSync(D+'/svg').filter(f=>f.endsWith('.svg')).sort().map(f=>f.replace('.svg','')));
const u=n=>'data:image/svg+xml;base64,'+Buffer.from(fs.readFileSync(D+'/svg/'+n+'.svg','utf8')).toString('base64');
// neutral neighbour tiles (generic, not real brands)
const nb=[['#34C759','●'],['#0A84FF','✉'],['#FF9F0A','◐'],['#FF375F','♪'],['#5E5CE6','▦'],['#FFD60A','✎']];
const tile=(bg,g,r)=>`<div style="width:56px;height:56px;border-radius:${r};background:${bg};display:flex;align-items:center;justify-content:center;color:#fff;font:26px sans-serif">${g}</div>`;
const app=(n,r,label,lc)=>`<div style="width:64px;text-align:center"><img src="${u(n)}" style="width:56px;height:56px;border-radius:${r};display:block;margin:0 auto">${label?`<div style="font:11px sans-serif;color:${lc};margin-top:4px">社工題庫</div>`:''}</div>`;
const nba=(i,r,label,lc)=>`<div style="width:64px;text-align:center"><div style="margin:0 auto;width:56px">${tile(nb[i][0],nb[i][1],r)}</div>${label?`<div style="font:11px sans-serif;color:${lc};margin-top:4px">App</div>`:''}</div>`;
const row=(n,bg,r,label,lc,extra='')=>`<div style="background:${bg};padding:12px 8px;display:flex;gap:6px;justify-content:center;${extra}">${nba(0,r,label,lc)}${nba(1,r,label,lc)}${app(n,r,label,lc)}${nba(2,r,label,lc)}</div>`;
const col=n=>`<div style="width:300px;flex:none;font:13px sans-serif;color:#333">
<div style="display:flex;align-items:end;gap:10px;padding:10px;background:#fff"><img src="${u(n)}" style="width:120px;height:120px;border-radius:27px">
<div style="display:flex;flex-direction:column;gap:6px;align-items:center"><img src="${u(n)}" style="width:60px;height:60px;border-radius:13px"><div style="display:flex;gap:6px;align-items:end"><img src="${u(n)}" style="width:32px;height:32px;border-radius:7px"><img src="${u(n)}" style="width:16px;height:16px"></div></div></div>
<div style="padding:4px 10px;font-weight:700">${n}</div>
<div style="font-size:11px;color:#666;padding:2px 10px">iOS 淺色</div>${row(n,'linear-gradient(135deg,#dfe6ee,#efe7da)','13px',1,'#222')}
<div style="font-size:11px;color:#666;padding:2px 10px">iOS 深色</div>${row(n,'linear-gradient(135deg,#1c1f26,#2c2633)','13px',1,'#eee')}
<div style="font-size:11px;color:#666;padding:2px 10px">Android 圓形裁切（maskable）</div>${row(n,'#3b4a5a','50%',1,'#eee')}
<div style="font-size:11px;color:#666;padding:2px 10px">灰階</div>${row(n,'linear-gradient(135deg,#dfe6ee,#efe7da)','13px',1,'#222','filter:grayscale(1)')}
<div style="font-size:11px;color:#666;padding:2px 10px">不顯示名稱</div>${row(n,'#6d7f8f','13px',0,'')}
</div>`;
(async()=>{const b=await chromium.launch();const p=await b.newPage({viewport:{width:310*files.length,height:800},deviceScaleFactor:2});
await p.setContent(`<body style="margin:0;background:#e9e9ec;display:flex;gap:10px;padding:10px;width:max-content">${files.map(col).join('')}</body>`);
await p.screenshot({path:out,fullPage:true});await b.close();})();
