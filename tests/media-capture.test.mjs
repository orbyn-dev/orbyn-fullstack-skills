import { test } from 'node:test';
import assert from 'node:assert/strict';
import { capturePair } from '../skills/orbyn-webapp-testing/scripts/capture-pair.mjs';

test('pair retains revision and scenario identity and rejects mismatched or remote pages', async () => {
  const page = label => ({
    url: () => 'http://localhost:8080/',
    evaluate: async () => '[800,600,1,false,null,"normal"]',
    screenshot: async options => {
      assert.equal(options.type, 'png');
      return Buffer.from(label);
    }
  });
  const ids = { base: 'a1', head: 'b2', context: 'order-3-light' };
  const args = { ...ids, before: page('base'), after: page('head') };
  assert.deepEqual(await capturePair(args), {
    ...ids, before: Buffer.from('base'), after: Buffer.from('head')
  });
  await assert.rejects(capturePair({ ...args, head: ' ' }), /revision/);
  args.after.evaluate = async () => '[800,600,1,true,null,"dark"]';
  await assert.rejects(capturePair(args), /mismatch/);
  args.after.url = () => 'https://localhost.example.org/';
  await assert.rejects(capturePair(args), /loopback/);
});
