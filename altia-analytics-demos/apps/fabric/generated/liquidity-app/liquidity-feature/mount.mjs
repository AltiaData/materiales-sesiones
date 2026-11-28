import {scenarioService} from './service.mjs';
import {percent} from './domain.mjs';

// Mount only AFTER the official scaffold's Fabric SSO has resolved a session.
// getSubject reads the authenticated session; never a user-selectable owner field.
export async function mountLiquidityDemo(root, client, context, getSubject) {
  root.innerHTML=`<section class="liquidity"><header><p>ALTIA · Analítica corporativa</p><h1>Escenarios de liquidez</h1>
    <p>Datos sintéticos. Sensibilidad aritmética; no cálculo regulatorio.</p><p class="context"></p></header>
    <p role="status" class="status">Cargando modelo semántico…</p>
    <form><label>Título<input name="title" required maxlength="120"></label>
    <label>Justificación<textarea name="justification" required maxlength="2000"></textarea></label>
    <label>Horizonte (días)<input name="horizonDays" type="number" min="1" max="150" step="1" required></label>
    <label>Variación HQLA (%)<input name="hqla" type="number" value="5" min="-50" max="200" step="0.01" required></label>
    <label>Variación denominador (%)<input name="outflow" type="number" value="0" min="-50" max="200" step="0.01" required></label>
    <label>Objetivo ilustrativo (%)<input name="target" type="number" value="120" min="0.01" max="1000" step="0.01" required></label>
    <button type="button" class="simulate" disabled>Calcular sensibilidad</button><button type="submit" class="save" disabled>Guardar escenario</button></form>
    <section class="result" aria-live="polite"></section><h2>Escenarios guardados</h2><button class="reload">Recargar registros</button><ul class="saved"></ul></section>`;
  const $=s=>root.querySelector(s), form=$('form'), status=$('.status');
  $('.context').textContent=`Ejecución ${context.runId} · Origen ${context.sourceTimestamp} (sin zona horaria)`;
  form.elements.horizonDays.value=context.horizon;form.elements.horizonDays.max=context.horizon;
  const svc=scenarioService(client,context,getSubject);let requestId=crypto.randomUUID(),busy=false;
  const input=()=>({title:form.elements.title.value,justification:form.elements.justification.value,
    horizonDays:Number(form.elements.horizonDays.value),hqlaBps:Math.round(Number(form.elements.hqla.value)*100),
    outflowBps:Math.round(Number(form.elements.outflow.value)*100),targetBps:Math.round(Number(form.elements.target.value)*100)});
  function show() {
    const result=svc.preview(input());
    $('.result').textContent=`Mínimo del escenario: ${percent(result.minimum)}. Días bajo objetivo: ${result.daysBelow}.`;
    return result;
  }
  async function reload() {
    const records=await svc.list();$('.saved').replaceChildren();
    for(const record of records){const li=document.createElement('li');li.textContent=`${record.title} · ${record.id} · ${record.horizonDays} días · HQLA ${record.hqlaBps/100} % · denominador ${record.outflowBps/100} %`;$('.saved').append(li);}
  }
  form.addEventListener('input',()=>{requestId=crypto.randomUUID();$('.result').textContent='Parámetros modificados. Vuelve a calcular.';});
  $('.simulate').onclick=()=>{try{show();status.textContent='Sensibilidad calculada; todavía no guardada.';}catch(e){status.textContent=e.message;}};
  form.onsubmit=async event=>{
    event.preventDefault();if(busy||!form.reportValidity())return;busy=true;
    // Freeze editable values while awaiting persistence.
    for(const el of form.elements)el.disabled=true;
    try{show();const saved=await svc.save(input(),requestId);status.textContent=`Persistencia comprobada: ${saved.id}`;await reload();}
    catch(e){status.textContent=e.message;}
    finally{busy=false;for(const el of form.elements)el.disabled=false;}
  };
  $('.reload').onclick=()=>reload().catch(e=>status.textContent=e.message);
  try{await svc.load();await reload();$('.simulate').disabled=false;$('.save').disabled=false;status.textContent='Modelo cargado. Puedes preparar una sensibilidad.';}
  catch(e){status.textContent=e.message;}
}
