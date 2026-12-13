// Usage: node mock_final_J.js <dir>  — <dir> must hold out/icon-512.png and out/icon-maskable-512.png
const {chromium}=require('playwright');const fs=require('fs');const path=require('path');
const D=process.argv[2];const b64=f=>'data:image/png;base64,'+fs.readFileSync(path.join(D,f)).toString('base64');
const ANY=b64('out/icon-512.png'),MASK=b64('out/icon-maskable-512.png');
// neutral placeholder icons (no real brands): flat colour + simple glyph
const ph=[['#5B8DEF','☰'],['#F2994A','✉'],['#27AE60','☎'],['#9B51E0','♪'],['#EB5757','♥'],['#2D9CDB','☁'],['#F2C94C','☀'],['#828282','⚙'],['#56CCF2','✈'],['#6FCF97','✎'],['#BB6BD9','★']];
const lbl=['備忘錄','郵件','電話','音樂','健康','天氣','相機','設定','旅遊','筆記','書籤'];
function grid(shape,ours,dark){const lc=dark?"#fff":"#1d1d1f";let h='';for(let i=0;i<16;i++){if(i===6){h+=`<div class=c><img class="i ${shape}" src="${ours}"><span style="color:${lc}">社工題庫</span></div>`;continue}
const k=i>6?i-1:i;const [c,g]=ph[k%ph.length];h+=`<div class=c><div class="i ${shape} p" style="background:${c}">${g}</div><span style="color:${lc}">${lbl[k%lbl.length]}</span></div>`}return h}
function phone(title,wall,shape,ours,dark){return `<div class=ph><div class=scr style="background:${wall}"><div class=t style="color:${dark?'#fff':'#111'}">9:41</div><div class=g>${grid(shape,ours,dark)}</div></div><div class=cap>${title}</div></div>`}
const css=`body{margin:0;background:#EDEAE4;font-family:"Noto Sans TC",sans-serif;display:flex;gap:28px;padding:28px;flex-wrap:wrap}
.ph{width:300px}.scr{width:300px;height:560px;border-radius:38px;padding:44px 18px 0;box-sizing:border-box;box-shadow:0 0 0 8px #1b1b1b}
.t{font:600 14px sans-serif;text-align:center;margin:-30px 0 22px}.g{display:grid;grid-template-columns:repeat(4,1fr);gap:20px 10px}
.c{display:flex;flex-direction:column;align-items:center;gap:5px}.c span{font-size:10.5px;color:inherit;}
.i{width:56px;height:56px;display:block}.p{display:grid;place-items:center;color:#fff;font-size:24px}
.sq{border-radius:13px}.ci{border-radius:50%}.cap{text-align:center;margin-top:16px;font-size:14px;color:#333}`;
const walls={iosL:'linear-gradient(160deg,#F7E9D7,#D9E4EC 60%,#C9D6CF)',iosD:'linear-gradient(160deg,#1E2430,#0F1218 60%,#20262A)',andL:'linear-gradient(170deg,#E9EEF3,#CFDCE6)',andD:'linear-gradient(170deg,#121418,#24292F)'};
const html=`<html><head><style>${css}</style></head><body>
${phone('iPhone 淺色桫面',walls.iosL,'sq',ANY,false)}${phone('iPhone 深色桌面',walls.iosD,'sq',ANY,true)}
${phone('Android 淺色（圓形遮罩）',walls.andL,'ci',MASK,false)}${phone('Android 深色（圓形遮罩）',walls.andD,'ci',MASK,true)}</body></html>`.replace('桫','桌');
(async()=>{const br=await chromium.launch();const p=await br.newPage({viewport:{width:1360,height:680},deviceScaleFactor:2});
await p.setContent(html);await p.waitForTimeout(300);await p.screenshot({path:path.join(D,'out/mock_homescreens.png'),fullPage:true});
// maskable shapes board with safe-zone overlay
const shapes=[['圓形','50%'],['圓角方形','22%'],['方圓 (squircle)','30%'],['水滴','50% 50% 50% 8%'],['完整 (無遮罩)','0']];
let s=`<html><head><style>body{margin:0;background:#fff;font-family:"Noto Sans TC",sans-serif;padding:24px;display:flex;gap:26px}
.b{text-align:center;font-size:13px;color:#333}.w{position:relative;width:200px;height:200px}img{width:200px;height:200px;display:block}
.sz{position:absolute;left:20px;top:20px;width:160px;height:160px;border-radius:50%;border:2px dashed #E04A3A;box-sizing:border-box}</style></head><body>`;
for(const [n,r] of shapes){s+=`<div class=b><div class=w><img src="${MASK}" style="border-radius:${r}">${n.startsWith('完整')?'<div class=sz></div>':''}</div><p>${n}</p></div>`}
s+='</body></html>';await p.setViewportSize({width:1180,height:270});await p.setContent(s);await p.waitForTimeout(200);
await p.screenshot({path:path.join(D,'out/mock_maskable.png'),fullPage:true});await br.close();})();
