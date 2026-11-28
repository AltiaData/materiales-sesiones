import {execFileSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {resolve} from 'node:path';
const root=resolve(fileURLToPath(new URL('..',import.meta.url)),'../../../..');
execFileSync(resolve(root,'.venv/Scripts/python.exe'),[resolve(root,'scripts/sync_fabric_app_config.py')],{stdio:'inherit'});
