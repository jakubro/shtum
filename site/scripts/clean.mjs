#!/usr/bin/env node
/** Clear the build output and Astro's caches, which a changed remark plugin does not invalidate. */

import { rmSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

for (const name of ['../dist', '../.astro', '../node_modules/.astro']) {
  rmSync(fileURLToPath(new URL(name, import.meta.url)), { recursive: true, force: true })
}
