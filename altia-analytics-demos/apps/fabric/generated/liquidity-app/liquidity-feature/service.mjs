import {simulate,decodeTable,validateInputs,curveHash} from './domain.mjs';
import {forecastQuery} from './query.mjs';
const fields=['id','ownerId','title','justification','sourceRunId','sourceTimestamp','snapshotSha256','horizonDays','hqlaBps','outflowBps','targetBps','formulaVersion'];
const UUID=/^[a-f0-9]{8}-[a-f0-9]{4}-[1-5][a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/i;

export function scenarioService(client, context, getSubject, loadForecast) {
  let rows = null;
  async function load() {
    rows=null;
    const result=await (loadForecast ? loadForecast() : client.connectors.liquidityModel.executeQuery({query:forecastQuery(context.runId,context.horizon)}));
    if (result.status!=='success') throw new Error('Consulta del modelo fallida. Revisa identidad y permisos.');
    const received=decodeTable(result.table);
    if (received.some(r=>r.run_id!==context.runId || r.source_timestamp!==context.sourceTimestamp)) throw new Error('El modelo apunta a otra ejecución');
    simulate(received,{horizonDays:context.horizon,hqlaBps:0,outflowBps:0,targetBps:12000});
    if(received.length!==context.horizon || await curveHash(received)!==context.lcrSha256) throw new Error('La curva del modelo no coincide con la extracción verificada');
    rows=received;return received;
  }
  function preview(input) {
    if(!rows)throw new Error('Carga la base antes de crear escenarios');
    return simulate(rows,input);
  }
  function owner() {
    const id=getSubject();
    if(typeof id!=='string'||!id.trim())throw new Error('Inicia sesión con Fabric');
    return id;
  }
  async function list() {
    owner();
    const result=[];let cursor;
    do {
      let q=client.data.Scenario.select(fields).where({sourceRunId:{eq:context.runId}}).orderBy({id:'asc'}).first(100);
      if(cursor)q=q.after(cursor);
      const page=await q.executePaginated();result.push(...page.items);
      if(!page.hasNextPage)break;
      if(!page.endCursor||page.endCursor===cursor)throw new Error('Cursor de paginación inválido');
      cursor=page.endCursor;
    }while(true);
    return result;
  }
  async function save(input,id) {
    validateInputs(input);preview(input);
    if(!UUID.test(id))throw new Error('Identificador de solicitud inválido');
    const title=input.title?.trim(), justification=input.justification?.trim();
    if(!title||title.length>120||!justification||justification.length>2000)throw new Error('Completa título y justificación dentro de sus límites');
    const record={id,ownerId:owner(),title,justification,sourceRunId:context.runId,sourceTimestamp:context.sourceTimestamp,
      snapshotSha256:context.sha256,horizonDays:input.horizonDays,hqlaBps:input.hqlaBps,outflowBps:input.outflowBps,
      targetBps:input.targetBps,formulaVersion:'uniform-bps-v1'};
    const read=()=>client.data.Scenario.select(fields).where({id:{eq:id}}).first(1).execute();
    try {await client.data.Scenario.create(record);}
    catch(error) {
      // Same UUID on retries; rely on primary key uniqueness, not non-atomic upsert.
      const found=await read();
      if(!found.length)throw error;
      if(fields.some(k=>found[0][k]!==record[k]))throw new Error('El ID ya existe con otros datos');
    }
    const found=await read();
    if(!found.length||fields.some(k=>found[0][k]!==record[k]))throw new Error('No se ha confirmado la persistencia del escenario');
    return found[0];
  }
  return {load,preview,save,list};
}
