import type {Inputs,Simulation} from './domain.mjs';
import type {ScenarioRecord,DemoContext} from './contracts';
export function scenarioService(client:unknown, context:DemoContext, getSubject:()=>string, loadForecast?:()=>Promise<unknown>):{
 load():Promise<unknown[]>; preview(input:Inputs):Simulation; list():Promise<ScenarioRecord[]>; save(input:Inputs,id:string):Promise<ScenarioRecord>;
};
