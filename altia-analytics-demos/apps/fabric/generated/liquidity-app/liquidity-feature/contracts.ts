export interface ScenarioRecord {
  id: string; ownerId: string; title: string; justification: string;
  sourceRunId: string; sourceTimestamp: string; snapshotSha256: string;
  horizonDays: number; hqlaBps: number; outflowBps: number; targetBps: number;
  formulaVersion: string;
}
export type ScenarioSchema = { Scenario: ScenarioRecord };
export interface DemoContext { runId: string; sourceTimestamp: string; horizon: number; sha256: string; lcrSha256: string }
