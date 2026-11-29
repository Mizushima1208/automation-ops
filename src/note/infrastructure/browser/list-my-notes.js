import { getMyNotes, cleanup } from './note-client.js';
import fs from 'node:fs';
const out = process.argv[2];
if (!out) throw new Error('Output path required');
try {
  const result = await getMyNotes({status:'all',limit:200});
  fs.writeFileSync(out, JSON.stringify(result,null,2));
  console.log(`[note] published-title inventory: ${result.count} notes`);
} finally { await cleanup(); }
