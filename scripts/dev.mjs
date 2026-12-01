// npm run dev
// Starts the Firebase emulators and the web dev server together.
//
// The Functions emulator has 10 seconds to load the backend code by default. On a slow or
// busy machine (Windows with antivirus scanning node_modules, everything starting at once)
// that is not enough: the functions never load and every call fails with "Something broke
// on our end". FUNCTIONS_DISCOVERY_TIMEOUT (in seconds) gives it longer.
import { spawn, spawnSync } from 'node:child_process';
import { repoRoot } from './env.mjs';

const DISCOVERY_TIMEOUT_SECONDS = '60';

const sync = spawnSync('node', ['scripts/sync-functions-env.mjs', '--emulator'], {
  cwd: repoRoot,
  stdio: 'inherit',
});
if (sync.status !== 0) process.exit(sync.status ?? 1);

const child = spawn(
  'npx concurrently -k -n emu,web ' +
    '"firebase emulators:start --project demo-nobles-commons --only auth,firestore,functions" ' +
    '"npm run dev -w apps/web"',
  {
    cwd: repoRoot,
    stdio: 'inherit',
    shell: true,
    env: {
      ...process.env,
      FUNCTIONS_DISCOVERY_TIMEOUT: process.env.FUNCTIONS_DISCOVERY_TIMEOUT ?? DISCOVERY_TIMEOUT_SECONDS,
    },
  },
);
child.on('exit', (code) => process.exit(code ?? 0));
