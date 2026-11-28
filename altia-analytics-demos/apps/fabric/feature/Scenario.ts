// Register this entity in the official scaffold's configured data service.
import { entity, role, uuid, text, int } from '@microsoft/rayfin-core';

@entity()
@role('authenticated', ['create', 'read'], {
  policy: (claims, item) => claims.sub.eq(item.ownerId),
})
export class Scenario {
  @uuid() id!: string;
  @text({max:255}) ownerId!: string;
  @text({min:1,max:120}) title!: string;
  @text({min:1,max:2000}) justification!: string;
  @text({min:27,max:27}) sourceRunId!: string;
  @text({min:29,max:29}) sourceTimestamp!: string;
  @text({min:64,max:64}) snapshotSha256!: string;
  @int({min:1,max:150}) horizonDays!: number;
  @int({min:-5000,max:20000}) hqlaBps!: number;
  @int({min:-5000,max:20000}) outflowBps!: number;
  @int({min:1,max:100000}) targetBps!: number;
  @text({min:14,max:40}) formulaVersion!: string;
}
// Create/read only: proposals are immutable. No update, delete or approval workflow.
// Persist inputs; recompute displays from the frozen model. Client-calculated outputs
// are not accepted as authoritative or stored as audited financial results.
