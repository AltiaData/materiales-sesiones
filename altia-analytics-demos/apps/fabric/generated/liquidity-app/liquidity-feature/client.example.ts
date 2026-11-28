// ADAPT imports to the generated official dataapp layout; do not invent schema types.
// This is an integration recipe, not a second authentication flow.
import { ConnectorsRayfinClient } from '@microsoft/rayfin-client';
import { fabricSemanticModel } from '@microsoft/rayfin-connector-fabric-semanticmodel';
import { connectorConfig, type LiquidityModelSchema } from '../../rayfin/connectors/liquidityModel/schema.js';
import type { ScenarioSchema } from './contracts.js';

// Inject only the public_config.py allowlist at build time; never import .env here.
type PublicConfig = { VITE_RAYFIN_API_URL: string; VITE_RAYFIN_PUBLISHABLE_KEY: string };
export function createLiquidityClient(config: PublicConfig) {
  if (!config.VITE_RAYFIN_API_URL || !config.VITE_RAYFIN_PUBLISHABLE_KEY) {
    throw new Error('Falta configuración pública Rayfin en el .env raíz');
  }
  return new ConnectorsRayfinClient<ScenarioSchema, Record<string, never>, {liquidityModel: LiquidityModelSchema}>(
  {
    baseUrl: config.VITE_RAYFIN_API_URL,
    publishableKey: config.VITE_RAYFIN_PUBLISHABLE_KEY,
    authStorage: true,
    connectors: { liquidityModel: connectorConfig },
  },
  { liquidityModel: fabricSemanticModel() },
);
}
// Keep the scaffold's Fabric SSO integration and pass this SAME client to the feature.
