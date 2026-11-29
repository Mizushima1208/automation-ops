import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { loadPublicationReceipt, reconcilePublication } from '../src/note/infrastructure/browser/publication-receipt.js';

test('browser publisher receipt reserves one attempt and never retries after ambiguity', async () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'note-receipt-'));
  try {
    const file = path.join(root, 'receipt.json');
    const config = {title: 'isolated fixture', publication_slot: '2026-01-01'};
    const store = loadPublicationReceipt(file, config);
    store.write({status: 'started'}, {claim: true});
    const competing = loadPublicationReceipt(file, config);
    assert.throws(() => competing.write({status: 'started'}, {claim: true}), /already claimed/);
    store.write({status: 'submitting', noteKey: 'nfixture01'});
    let calls = 0;
    const result = await reconcilePublication({store, config, username: 'example',
      fetcher: async (url) => {
        calls++;
        assert.equal(url, 'https://note.com/api/v3/notes/nfixture01');
        return {ok: false};
      }});
    assert.equal(result.status, 'unknown');
    assert.equal(calls, 1);
    assert.equal(store.read().status, 'submitting');
  } finally {
    fs.rmSync(root, {recursive: true, force: true});
  }
});
