import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {simulate,percent,decodeTable} from '../apps/fabric/feature/domain.mjs';
import {forecastQuery} from '../apps/fabric/feature/query.mjs';
import {scenarioService} from '../apps/fabric/feature/service.mjs';
const run='sf_123456789012345678901234',timestamp='2026-11-01T12:34:56.123456789';
const rows=[1.25,1.10].map((v,i)=>({run_id:run,day_number:i+1,lcr_text:v.toFixed(12),source_timestamp:timestamp,data_classification:'synthetic-demo'}));
const context={runId:run,sourceTimestamp:timestamp,horizon:2,sha256:'a'.repeat(64),lcrSha256:createHash('sha256').update('1|1.250000000000\n2|1.100000000000\n').digest('hex')};
const base={horizonDays:2,hqlaBps:500,outflowBps:0,targetBps:12000,title:'Sensibilidad 5 %',justification:'Ensayo sintético'};
test('known +5% fixture produces 115.5%, one day below target',()=>{
  const result=simulate(rows,base);assert.equal(result.minimum,'1.155000000000');assert.equal(percent(result.minimum),'115,5 %');assert.equal(result.daysBelow,1);assert.equal(result.gapRatio,'-0.045000000000');
});
test('denominator increase applies division, not subtraction',()=>{
  assert.equal(simulate(rows,{...base,hqlaBps:0,outflowBps:1000}).minimum,'1.000000000000');
});
test('no ratio summation across days',()=>assert.equal(simulate(rows,{...base,hqlaBps:0}).minimum,'1.100000000000'));
test('duplicate, mixed run, empty and missing days rejected',()=>{
  for(const bad of [[],[rows[0],rows[0]],[rows[1]],[rows[0],{...rows[1],run_id:'other'}]])assert.throws(()=>simulate(bad,base));
});
test('invalid parameters and horizon rejected',()=>{
  for(const change of [{hqlaBps:-10000},{outflowBps:-10000},{horizonDays:3},{hqlaBps:1.1},{targetBps:NaN}])assert.throws(()=>simulate(rows,{...base,...change}));
});
test('DAX injection cannot enter the query',()=>assert.throws(()=>forecastQuery('" EVALUATE ROW("x",1)',30)));
test('arrays and named columns normalize without guessing missing fields',()=>{
  const columns=Object.keys(rows[0]);assert.deepEqual(decodeTable({columns,rows:rows.map(r=>Object.values(r))}),rows);
  assert.throws(()=>decodeTable({columns:['fake'],rows:[[1]]}));
});
function fakeClient(){
  const store=new Map();let creates=0;
  const client={connectors:{liquidityModel:{executeQuery:async()=>({status:'success',table:{columns:Object.keys(rows[0]),rows}})}},data:{Scenario:{
    create:async record=>{creates++;if(store.has(record.id))throw new Error('Duplicate');store.set(record.id,structuredClone(record));return record;},
    select:()=>{
      let filter={};const q={where:value=>{filter=value;return q;},first:()=>q,after:()=>q,orderBy:()=>q,
        execute:async()=>[...store.values()].filter(r=>!filter.id||r.id===filter.id.eq),
        executePaginated:async()=>({items:[...store.values()],hasNextPage:false})};return q;
    }
  }}};
  return {client,store,get creates(){return creates;}};
}
test('create then read verifies persistence; retry same UUID does not duplicate',async()=>{
  const f=fakeClient(),svc=scenarioService(f.client,context,()=> 'user-1');await svc.load();
  const id='12345678-1234-4123-8123-123456789abc';await svc.save(base,id);await svc.save(base,id);
  assert.equal(f.store.size,1);assert.equal((await svc.list())[0].ownerId,'user-1');
});
test('same ID different inputs fails instead of reporting success',async()=>{
  const f=fakeClient(),svc=scenarioService(f.client,context,()=> 'user-1');await svc.load();
  const id='12345678-1234-4123-8123-123456789abc';await svc.save(base,id);
  await assert.rejects(svc.save({...base,hqlaBps:600},id),/otros datos/);
});
test('failed connector never falls back to fixtures',async()=>{
  const f=fakeClient();f.client.connectors.liquidityModel.executeQuery=async()=>({status:'error'});
  const svc=scenarioService(f.client,context,()=> 'user-1');await assert.rejects(svc.load());assert.throws(()=>svc.preview(base));
});
test('missing authentication or model not loaded cannot save',async()=>{
  const f=fakeClient(),svc=scenarioService(f.client,context,()=>null);
  await assert.rejects(svc.save(base,'12345678-1234-4123-8123-123456789abc'));await svc.load();
  await assert.rejects(svc.save(base,'12345678-1234-4123-8123-123456789abc'),/sesión/);
});
test('snapshot mismatch prevents use',async()=>{
  const svc=scenarioService(fakeClient().client,{...context,sourceTimestamp:'wrong'},()=> 'user-1');await assert.rejects(svc.load(),/ejecución/);
});
test('changed ratios with same run and timestamp fail reconciliation',async()=>{
  const f=fakeClient();
  f.client.connectors.liquidityModel.executeQuery=async()=>({status:'success',table:{columns:Object.keys(rows[0]),rows:[rows[0],{...rows[1],lcr_text:'1.200000000000'}]}});
  const svc=scenarioService(f.client,context,()=> 'user-1');
  await assert.rejects(svc.load(),/curva/);assert.throws(()=>svc.preview(base));
});
