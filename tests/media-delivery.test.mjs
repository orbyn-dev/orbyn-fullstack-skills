import test from 'node:test';
import assert from 'node:assert/strict';
import { deliverMedia } from '../skills/orbyn-workflow/scripts/pr-media.mjs';

function fixture() {
  const target = 'https://review.example/pull/4';
  const placeholder = '| Before | After |\n|---|---|\n| base | candidate |';
  const state = { target, draft: true, base: 'a', head: 'b', body: 'intro\n' + placeholder + '\nnotes' };
  const pair = { base: 'a', head: 'b', context: 'light 800px',
    beforeAlt: 'Before save', afterAlt: 'After save',
    before: Buffer.from('89504e470d0a1a0a00', 'hex'), after: Buffer.from('89504e470d0a1a0a01', 'hex') };
  const calls = [];
  const adapter = {
    getState: () => state,
    upload: ({ name }) => { calls.push(name); return target + '/' + name; },
    save: ({ body }) => { calls.push('save'); state.body = body; },
    reopen: () => calls.push('reopen'),
    verify: ({ sources }) => {
      calls.push('verify');
      return sources[0][0].endsWith('before.png') && sources[0][1].endsWith('after.png');
    },
  };
  return { pair, target, placeholder, adapter, authorized: true, state, calls };
}

test('preserves surrounding text and verifies both cells after reopening', async () => {
  const input = fixture();
  await deliverMedia(input);
  assert.deepEqual(input.calls, ['before.png', 'after.png', 'save', 'reopen', 'verify']);
  assert.equal(input.state.body, 'intro\n| Before | After |\n| --- | --- |\n' +
    '| ![Before save](https://review.example/pull/4/before.png) | ![After save](https://review.example/pull/4/after.png) |\nnotes');
});

test('refuses stale captures and edits made during upload', async () => {
  const input = fixture();
  input.state.head = 'new';
  await assert.rejects(deliverMedia(input), /stale/);
  assert.deepEqual(input.calls, []);
  input.state.head = 'b';
  input.adapter.upload = () => {
    input.state.body = 'other edit';
    return input.target + '/before.png';
  };
  await assert.rejects(deliverMedia(input), /description changed/);
  assert.equal(input.state.body, 'other edit');
});

test('untrusted uploads and unverified rendering cannot pass', async () => {
  const input = fixture();
  await assert.rejects(deliverMedia({ ...input, authorized: false }), /permission/);
  assert.deepEqual(input.calls, []);
  const upload = input.adapter.upload;
  input.adapter.upload = () => 'https://unknown.example/file';
  await assert.rejects(deliverMedia(input), /Unexpected/);
  assert.ok(!input.calls.includes('save'));
  input.adapter.upload = upload;
  input.adapter.verify = () => false;
  await assert.rejects(deliverMedia(input), /not verified/);
});
