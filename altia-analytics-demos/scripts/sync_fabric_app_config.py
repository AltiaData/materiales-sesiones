"""Merge only CLI-generated PUBLIC deployment values into the root .env.

The Rayfin CLI owns its generated deployment metadata; application builds read
only the root .env via public_config.py. Never copy a provider credential.
"""
from pathlib import Path
import re

ROOT=Path(__file__).resolve().parents[1]
GENERATED=ROOT/'apps/fabric/generated/liquidity-app'
KEYS={
    'VITE_RAYFIN_API_URL','VITE_RAYFIN_PUBLISHABLE_KEY',
    'VITE_FABRIC_WORKSPACE_ID','VITE_FABRIC_ITEM_ID',
    'VITE_FABRIC_PORTAL_URL','VITE_FABRIC_TENANT_ID',
}

def main():
    source=GENERATED/'.env.local'
    if not source.exists():
        print('Sin metadatos nuevos de Rayfin; se conserva la configuración raíz.')
        return
    public={}
    for line in source.read_text(encoding='utf-8-sig').splitlines():
        key,sep,value=line.partition('=')
        if sep and key.strip() in KEYS:
            value=value.strip().strip('"').strip("'")
            if value and '\n' not in value and '\r' not in value:
                public[key.strip()]=value
    target=ROOT/'.env'
    content=target.read_text(encoding='utf-8-sig')
    for key,value in public.items():
        line=f'{key}="{value}"'
        pattern=re.compile(r'^'+re.escape(key)+r'=.*$',re.M)
        content=pattern.sub(lambda _:line,content) if pattern.search(content) else content.rstrip()+'\n'+line+'\n'
    target.write_text(content,encoding='utf-8')
    print(f'Configuración pública sincronizada en .env raíz: {len(public)} variables; valores omitidos.')

if __name__=='__main__': main()
