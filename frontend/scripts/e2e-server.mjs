import { spawn, spawnSync } from 'node:child_process';
import { resolve } from 'node:path';
import { randomUUID } from 'node:crypto';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('../../', import.meta.url));
const python = resolve(root, process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python');
const env = { ...process.env, SELECTION_DATA_DIR: resolve(root, `runtime/e2e-${randomUUID()}`),
  SELECTION_PUBLIC_ORIGIN: 'http://127.0.0.1:8011', SELECTION_AI_MODE:'stub', SELECTION_AI_STUB_FAULT:'none', SELECTION_AI_TIMEOUT_SECONDS:'60' };
function setup(args) {
  const result = spawnSync(python, ['-m', 'selection_agent.cli', ...args], { cwd: root, env, stdio: 'inherit' });
  if (result.status !== 0) process.exit(result.status ?? 1);
}
setup(['seed-demo']);
setup(['configure-user', 'demo_owner', '--role', 'selector', '--scopes', 'formal', 'test', '--test-owner']);
const server = spawn(python, ['-m', 'uvicorn', 'selection_agent.app:app', '--host', '127.0.0.1', '--port', '8011'],
  { cwd: root, env, stdio: 'inherit' });
const worker = spawn(python, ['-m', 'selection_agent.cli', 'worker'], { cwd: root, env, stdio: 'inherit' });
const aiWorker = spawn(python, ['-m', 'selection_agent.cli', 'ai-worker'], { cwd:root,env,stdio:'inherit',windowsHide:true });
for (const signal of ['SIGINT', 'SIGTERM']) process.on(signal, () => { server.kill(); worker.kill(); aiWorker.kill(); });
server.on('exit', code => { worker.kill(); aiWorker.kill(); process.exit(code ?? 0); });
