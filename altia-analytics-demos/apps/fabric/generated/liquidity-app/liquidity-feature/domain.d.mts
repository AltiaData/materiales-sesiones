export interface Inputs {horizonDays:number; hqlaBps:number; outflowBps:number; targetBps:number; title?:string; justification?:string}
export interface Point {day_number:number; base:string; scenario:string}
export interface Simulation {points:Point[]; minimum:string; daysBelow:number; target:string; gapRatio:string}
export function simulate(rows:unknown[], input:Inputs):Simulation;
export function percent(value:string):string;
export function fixed(value:string):bigint;
export function decimal(value:bigint):string;
