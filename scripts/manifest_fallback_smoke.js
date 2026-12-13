#!/usr/bin/env node
'use strict';
// Deterministic no-network fallback test; no credentials or student records.
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const assert=require('node:assert/strict');
const src=fs.readFileSync(path.join(__dirname,'../monthly_patch_parts/00.part'),'utf8');
const start='  const legacyLoadAll = loadAll;',end='  // Manifest replaces ALL as catalog source on the home screen.';
const a=src.indexOf(start),b=src.indexOf(end,a);
assert(a>=0&&b>a&&src.indexOf(start,a+1)<0);
const code=src.slice(a,b);
// Realistic legacy rows: 104–115 x 2 rounds x 200, then any extra sessions.
function bankRows(size,{extra=[],skip}={}){
  const sessions=[];
  for(let y=104;y<=115;y++)for(const r of ['第一次','第二次'])sessions.push([String(y),r]);
  sessions.push(...extra);
  const rows=[];
  for(const [year,round] of sessions){
    if(skip&&skip[0]===year&&skip[1]===round)continue;
    for(let n=0;n<200&&rows.length<size;n++)rows.push({id:'Q'+year+round+n,year,round});
  }
  while(rows.length<size)rows.push({id:'X'+rows.length,year:'104',round:'第一次'});
  return rows;
}
function scenario({loaded=0,broken=false,offline=false,size=4800,dupe=false,badId,legacyError=false,extra,skip}={}){
  const meta={shards:[{file:'a'},{file:'b'}]};
  let calls=0;
  const ctx={ALL:[],SUBJECTS:[],window:{_usingOfflineBackup:true},
    SWSI_CORE_SUBJECTS:['社會工作'],showLoading(){},swsiText:x=>String(x??''),
    canonicalRound:v=>{const s=String(v||'');return s.includes('二')||s.includes('2')?'2':s.includes('一')||s.includes('1')?'1':s;},
    QB:{manifest:null,loadedFiles:new Set(['a','b'].slice(0,loaded)),
      questionOwners:new Map(),allComplete:false,error:null,usingOffline:false},
    loadQuestionManifest:async()=>{
      if(offline)throw Error('manifest offline');
      ctx.QB.manifest=meta;},
    assertCompleteBank:()=>{
      if(broken)throw Error('完整題庫總量或跨 shard ID 驗證失敗');
      return true;},
    loadAll:async()=>{
      calls++;
      if(legacyError)throw Error('legacy storage unavailable');
      ctx.ALL=bankRows(size,{extra,skip});
      if(dupe)ctx.ALL[1].id=ctx.ALL[0].id;
      if(badId!==undefined)ctx.ALL[0].id=badId;},
    console:{warn(){}}
  };
  vm.runInNewContext(code,ctx);
  return {ctx,count:()=>calls};
}
(async()=>{
  let s=scenario();await s.ctx.loadAll();
  assert.equal(s.count(),0);assert.equal(s.ctx.QB.allComplete,false);
  s=scenario({loaded:2});s.ctx.QB.error=Error('previous failure');
  await s.ctx.loadAll();
  assert.equal(s.count(),0);assert.equal(s.ctx.QB.allComplete,true);
  assert.equal(s.ctx.QB.error,null);
  s=scenario({loaded:2,broken:true});
  s.ctx.QB.allComplete=true;
  await assert.rejects(()=>s.ctx.loadAll(),/完整題庫總量/);
  assert.equal(s.count(),0);assert.equal(s.ctx.QB.allComplete,false);
  s=scenario({loaded:1,offline:true});
  await assert.rejects(()=>s.ctx.loadAll(),/manifest offline/);
  assert.equal(s.count(),0);
  s=scenario({offline:true});await s.ctx.loadAll();
  assert.equal(s.count(),1);assert.equal(s.ctx.QB.allComplete,true);
  // A newer complete session (116-1) is a valid offline bank, not a failure.
  s=scenario({offline:true,size:5000,extra:[['116','第一次']]});await s.ctx.loadAll();
  assert.equal(s.ctx.QB.allComplete,true);
  for(const opts of [{size:4799},{size:4801},{dupe:true},{badId:''},{badId:'  '},{badId:null},
    // 5,000 rows but a 104–115 session is missing.
    {size:5000,extra:[['116','第一次'],['116','第二次']],skip:['104','第一次']},
    // Baseline plus a half-saved newer session.
    {size:4900,extra:[['116','第一次']]}]){
    s=scenario({offline:true,...opts});
    await assert.rejects(()=>s.ctx.loadAll(),/舊版備援題庫/);
    assert.equal(s.ctx.QB.allComplete,false);
    assert(s.ctx.QB.error);
  }
  s=scenario({offline:true,legacyError:true});s.ctx.QB.allComplete=true;
  await assert.rejects(()=>s.ctx.loadAll(),/legacy storage unavailable/);
  assert.equal(s.count(),1);assert.equal(s.ctx.QB.allComplete,false);
  assert.match(s.ctx.QB.error.message,/legacy storage unavailable/);
  console.log('MANIFEST FALLBACK FAIL-CLOSED QA OK');
})().catch(e=>{console.error(e);process.exitCode=1;});
