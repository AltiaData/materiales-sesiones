import {useEffect,useMemo,useState,type FormEvent} from 'react';
import {VegaVisual,KpiCard,type VisualizationSpec} from '@microsoft/fabric-visuals';
import type {DataTable} from '@microsoft/fabric-visuals-core';
import {useThemeContext} from '@/hooks/theme.context';
import {useSemanticModelQuery} from '@/hooks/use-semantic-model-query';
import {getRayfinClient} from '@/lib/rayfin-client';
import {toDataTable} from '@/lib/to-data-table';
import {forecast} from '@/queries';
import {scenarioService} from '../../liquidity-feature/service.mjs';
import {percent,type Inputs,type Simulation} from '../../liquidity-feature/domain.mjs';
import type {ScenarioRecord} from '../../liquidity-feature/contracts';
import context from '../../liquidity-feature/demo-context.json';
import scenarioSpec from '@/queries/liquidity/scenario.json';

const button='rounded-lg bg-brand px-4 py-2 text-on-brand font-semibold disabled:opacity-50 disabled:cursor-not-allowed focus-visible:ring-2 focus-visible:ring-ring';
const control='w-full border border-border rounded-lg bg-background p-3 focus-visible:ring-2 focus-visible:ring-ring';
const definition=forecast();

export function LiquidityWorkbench({subject}:{subject:string}) {
 const {theme}=useThemeContext();
 const {data,error,isLoading,refetch}=useSemanticModelQuery(definition);
 const [inputs,setInputs]=useState<Inputs>({horizonDays:context.horizon,hqlaBps:500,outflowBps:0,targetBps:12000,title:'',justification:''});
 const [simulation,setSimulation]=useState<Simulation|null>(null);
 const [records,setRecords]=useState<ScenarioRecord[]>([]);
 const [validatedService,setValidatedService]=useState<unknown>(null);
 const [status,setStatus]=useState('');
 const [recordError,setRecordError]=useState('');
 const [busy,setBusy]=useState(false);
 const [requestId,setRequestId]=useState(()=>crypto.randomUUID());
 const service=useMemo(()=>scenarioService(getRayfinClient(),context,()=>subject,async()=>data),[data,subject]);
 const baseReady=validatedService===service;
 useEffect(()=>{
  let active=true;
  if(data?.status==='success') service.load().then(()=>{if(active){setValidatedService(service);setSimulation(null);setStatus('Base verificada: 30 días de la ejecución fijada.');}}).catch(e=>{if(active)setStatus(e.message);});
  return()=>{active=false;};
 },[service,data]);
 useEffect(()=>{let active=true;service.list().then(r=>{if(active){setRecords(r);setRecordError('');}}).catch(e=>{if(active)setRecordError(e.message);});return()=>{active=false;};},[service]);
 function change(patch:Partial<Inputs>){setInputs(i=>({...i,...patch}));setSimulation(null);setRequestId(crypto.randomUUID());setStatus('Parámetros modificados. Calcula para ver la sensibilidad.');}
 function calculate(){try{setSimulation(service.preview(inputs));setStatus('Sensibilidad calculada; todavía no guardada.');}catch(e){setStatus((e as Error).message);}}
 async function reload(){try{setRecords(await service.list());setRecordError('');}catch(e){setRecordError((e as Error).message);}}
 async function save(event:FormEvent){event.preventDefault();if(busy||!baseReady)return;setBusy(true);try{const result=service.preview(inputs);const saved=await service.save(inputs,requestId);setSimulation(result);setStatus(`Persistencia comprobada: ${saved.id}`);await reload();}catch(e){setStatus((e as Error).message);}finally{setBusy(false);}}
 function openRecord(r:ScenarioRecord){setInputs({...r});setRequestId(crypto.randomUUID());try{setSimulation(service.preview(r));setStatus(`Escenario recuperado: ${r.id}`);}catch(e){setSimulation(null);setStatus((e as Error).message);}}
 const scenarioData=useMemo<Record<string,DataTable>|undefined>(()=>simulation?{
  curve:{columns:[{name:'day_number',displayName:'Día',format:'0'},{name:'coverage',displayName:'LCR',format:'0.0%'},{name:'series',displayName:'Curva'}],rows:simulation.points.flatMap(p=>[[p.day_number,Number(p.base),'Base'],[p.day_number,Number(p.scenario),'Sensibilidad']])},
  target:{columns:[{name:'target',displayName:'Objetivo',format:'0.0%'}],rows:[[Number(simulation.target)]]}
 }:undefined,[simulation]);
 // Numbers above are presentation only; domain.mjs calculates and compares with BigInt.
 return <>
  <div className="flex flex-wrap justify-between gap-3 rounded-lg bg-muted p-4 text-300">
   <p><strong>Base fija · {context.horizon} días</strong><br/>{context.sourceTimestamp} · sin zona horaria</p>
   <button className={button} disabled={isLoading||busy} onClick={()=>void refetch()}>Actualizar base</button>
  </div>
  <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
   <form onSubmit={save} className="rounded-xl border border-border p-5 bg-card space-y-4">
    <h2 className="text-500 font-semibold">Preparar sensibilidad</h2>
    <fieldset disabled={busy} className="space-y-4">
     <label className="block text-300">Título<input className={control} value={inputs.title} onChange={e=>change({title:e.target.value})} required maxLength={120}/></label>
     <label className="block text-300">Justificación<textarea className={control} value={inputs.justification} onChange={e=>change({justification:e.target.value})} required maxLength={2000} rows={3}/></label>
     <label className="block text-300">Horizonte (días)<input className={control} type="number" min={1} max={context.horizon} step={1} value={inputs.horizonDays} onChange={e=>change({horizonDays:Number(e.target.value)})} required/></label>
     <div className="grid grid-cols-2 gap-3">
      <label className="block text-300">HQLA (%)<input className={control} type="number" min={-50} max={200} step={0.01} value={inputs.hqlaBps/100} onChange={e=>change({hqlaBps:Math.round(Number(e.target.value)*100)})} required/></label>
      <label className="block text-300">Denominador (%)<input className={control} type="number" min={-50} max={200} step={0.01} value={inputs.outflowBps/100} onChange={e=>change({outflowBps:Math.round(Number(e.target.value)*100)})} required/></label>
     </div>
     <label className="block text-300">Objetivo ilustrativo (%)<input className={control} type="number" min={0.01} max={1000} step={0.01} value={inputs.targetBps/100} onChange={e=>change({targetBps:Math.round(Number(e.target.value)*100)})} required/></label>
     <div className="flex flex-wrap gap-2"><button type="button" className={button} disabled={!baseReady||isLoading} onClick={calculate}>Calcular</button><button type="submit" className={button} disabled={!baseReady||isLoading}>Guardar escenario</button></div>
    </fieldset>
    <p role="status" className="text-300 break-words">{status}</p>
   </form>
   <section className="lg:col-span-2 space-y-4" aria-label="Resultados de sensibilidad">
    {error&&<p role="alert" className="text-destructive">No se ha podido actualizar la base: {error.message}</p>}
    {isLoading&&<p role="status">Consultando el modelo…</p>}
    {!isLoading&&data?.status==='success'&&data.table.rows.length===0&&<p>No hay filas para esta ejecución.</p>}
    {baseReady&&data?.status==='success'&&<div className="h-96">
     {simulation&&scenarioData?<VegaVisual spec={scenarioSpec as VisualizationSpec} data={scenarioData} theme={theme} header={{title:'Base y sensibilidad',subtitle:'LCR diario · objetivo ilustrativo discontinuo'}}/>:<VegaVisual spec={definition.vegaLiteSpec} data={toDataTable(data.table,definition.columnMetadata)} theme={theme} header={{title:'Curva base de liquidez',subtitle:'Calcula una sensibilidad para comparar'}}/>}
    </div>}
    {baseReady&&simulation&&<><div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
     <KpiCard theme={theme} header={{title:'Mínimo de la sensibilidad'}} callout={{metric:{value:Number(simulation.minimum),format:'0.0%'}}}/>
     <KpiCard theme={theme} header={{title:'Días bajo el objetivo'}} callout={{metric:{value:simulation.daysBelow,format:'0'}}}/>
    </div><p className="text-300 text-muted-foreground">Objetivo {percent(simulation.target)}. Cálculo con precisión fija; los resultados describen una hipótesis uniforme.</p></>}
   </section>
  </div>
  <section className="rounded-xl border border-border p-5 space-y-4">
   <div className="flex justify-between gap-4"><h2 className="text-500 font-semibold">Mis escenarios guardados</h2><button className={button} onClick={()=>void reload()} disabled={busy}>Recargar registros</button></div>
   {recordError&&<p role="alert" className="text-destructive">No se pudieron recuperar los registros: {recordError}</p>}
   {!recordError&&!records.length&&<p className="text-muted-foreground">Todavía no has guardado escenarios para esta ejecución.</p>}
   <ul className="space-y-3">{records.map(r=><li key={r.id} className="border-t border-border pt-3 flex flex-wrap justify-between gap-3"><div><strong>{r.title}</strong><p>{r.justification}</p><p className="text-300 text-muted-foreground break-all">{r.id} · {r.horizonDays} días · HQLA {r.hqlaBps/100}% · denominador {r.outflowBps/100}%</p></div><button className={button} disabled={!baseReady||busy} onClick={()=>openRecord(r)}>Recuperar</button></li>)}</ul>
  </section>
  <details className="text-300 text-muted-foreground break-all"><summary>Trazabilidad de la base</summary><p>{context.runId}</p><p>SHA-256: {context.sha256}</p></details>
 </>;
}
