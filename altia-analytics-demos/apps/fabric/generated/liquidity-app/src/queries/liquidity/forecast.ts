import type { VisualizationSpec } from '@microsoft/fabric-visuals';
import query from './forecast.dax?raw';
import spec from './forecast.json';
export const columnMetadata = {
 '[run_id]': { name:'run_id',displayName:'Ejecución' },
 '[day_number]': { name:'day_number',displayName:'Día',format:'0' },
 '[lcr_text]': { name:'lcr_text',displayName:'LCR exacto' },
 '[source_timestamp]': { name:'source_timestamp',displayName:'Origen' },
 '[data_classification]': { name:'data_classification',displayName:'Clasificación' },
 '[coverage]': { name:'coverage',displayName:'Cobertura',format:'0.0%' },
};
export function forecast() {return {connection:'liquiditymodel',query,columnMetadata,vegaLiteSpec:spec as VisualizationSpec};}
