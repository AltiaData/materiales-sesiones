#!/usr/bin/env bash
set -euo pipefail
# Run in an existing Ubuntu WSL distribution. Installs only into this directory.
runtime_root="${XDG_DATA_HOME:-$HOME/.local/share}/altia-codex-routing"
mkdir -p "$runtime_root/bin"
if [ ! -x "$runtime_root/bin/uv" ]; then
  curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR="$runtime_root/bin" UV_NO_MODIFY_PATH=1 sh
fi
if [ ! -x "$runtime_root/venv/bin/python" ]; then
  "$runtime_root/bin/uv" venv --python 3.12 "$runtime_root/venv"
fi
"$runtime_root/bin/uv" pip install --python "$runtime_root/venv/bin/python" 'omnigent[databricks]==0.23.0'
cd "$runtime_root"
if [ ! -x node-v24.16.0-linux-x64/bin/node ]; then
  curl -fsSLO https://nodejs.org/dist/v24.16.0/node-v24.16.0-linux-x64.tar.xz
  curl -fsSLO https://nodejs.org/dist/v24.16.0/SHASUMS256.txt
  grep ' node-v24.16.0-linux-x64.tar.xz$' SHASUMS256.txt | sha256sum -c -
  tar -xf node-v24.16.0-linux-x64.tar.xz
fi
export PATH="$runtime_root/node-v24.16.0-linux-x64/bin:$runtime_root/node-tools/node_modules/.bin:$runtime_root/venv/bin:$runtime_root/bin:/usr/local/bin:/usr/bin:/bin"
npm install --prefix "$runtime_root/node-tools" @openai/codex@0.172.0
# Ubuntu 22.04's tmux 3.2a is below Omnigent's 3.3 minimum.
# Build prerequisites: build-essential libevent-dev libncurses-dev bison pkg-config.
if [ ! -x "$runtime_root/bin/tmux" ]; then
  curl -fsSLo tmux-3.5a.tar.gz https://github.com/tmux/tmux/releases/download/3.5a/tmux-3.5a.tar.gz
  tar -xf tmux-3.5a.tar.gz
  (cd tmux-3.5a && ./configure --prefix="$runtime_root" && make -j2 && make install) > tmux-build.log 2>&1
fi
python - <<'PY'
import io, json, pathlib, urllib.request, zipfile, hashlib
target = pathlib.Path('bin/databricks')
if not target.exists():
    req = urllib.request.Request('https://api.github.com/repos/databricks/cli/releases/tags/v1.28.0', headers={'User-Agent': 'altia-demo-setup'})
    with urllib.request.urlopen(req, timeout=30) as r:
        release = json.load(r)
    asset = next(a for a in release['assets'] if a['name'] == 'databricks_cli_1.28.0_linux_amd64.zip')
    with urllib.request.urlopen(asset['browser_download_url'], timeout=45) as r:
        data = r.read()
    assert asset.get('digest') == 'sha256:' + hashlib.sha256(data).hexdigest(), 'Missing/mismatched SHA256'
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        target.write_bytes(archive.read('databricks'))
    target.chmod(0o755)
PY
node --version
codex --version
omni --version
databricks --version
tmux -V
bwrap --version
printf 'Runtime ready: %s\n' "$runtime_root"
