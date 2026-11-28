"""Emit ONLY whitelisted public settings for the scaffold scripts, never credentials."""
import json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from liquidity_demo.config import settings,required
def public_config(cfg):
    keys=['FABRIC_WORKSPACE_NAME','FABRIC_WORKSPACE_ID','FABRIC_SEMANTIC_MODEL_ID']
    result={k:required(cfg,k) for k in keys}
    for key in ['VITE_RAYFIN_API_URL','VITE_RAYFIN_PUBLISHABLE_KEY']:
        result[key]=cfg.get(key,'')
    for key in ['VITE_FABRIC_WORKSPACE_ID','VITE_FABRIC_ITEM_ID','VITE_FABRIC_PORTAL_URL','VITE_FABRIC_TENANT_ID']:
        if cfg.get(key):
            result[key]=cfg[key]
    return result

if __name__=='__main__':
    print(json.dumps(public_config(settings(ROOT))))
