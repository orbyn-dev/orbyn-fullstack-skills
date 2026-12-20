// Optional Node helper. Only the caller's authorized adapter can perform effects.
import { Buffer } from 'node:buffer';

function requireValue(condition, reason) {
  if (!condition) throw new Error(reason);
}

function https(value) {
  requireValue(typeof value === 'string' && /^https:\/\//.test(value) &&
    !/[\s\x00-\x1f<>"'`\\|()[\]]/.test(value), 'Unsafe media URL');
  const url = new URL(value);
  requireValue(!url.username && !url.password, 'Unexpected credentials');
  return url;
}

const clean = body => body.replace(/\r\n/g, '\n');

export async function deliverMedia({ target, pair, pairs = [pair], placeholder,
  authorized, adapter, attachmentOrigins = [] }) {
  requireValue(authorized === true, 'Upload permission required');
  const origins = new Set([https(target).origin, ...attachmentOrigins]);
  requireValue(Array.isArray(pairs) && pairs.length && typeof placeholder === 'string' &&
    placeholder.trim(), 'Missing comparison or placeholder');
  const { base, head } = pairs[0];
  const rows = pairs.map(item => {
    requireValue([base, head, item.context].every(v => typeof v === 'string' && v.trim()) &&
      item.base === base && item.head === head, 'Missing or mismatched capture revisions');
    return ['before', 'after'].map(side => {
      const alt = item[side + 'Alt'];
      const buffer = item[side];
      requireValue(typeof alt === 'string' && alt.trim() && !/[\x00-\x1f`\\|<>[\]]/.test(alt),
        'Supply plain, single-line alt text');
      requireValue(Buffer.isBuffer(buffer) && buffer.length > 8 &&
        buffer.subarray(0, 8).toString('hex') === '89504e470d0a1a0a', 'Expected a PNG capture');
      return { alt, buffer: Buffer.from(buffer), name: side + '.png' };
    });
  });

  async function current(expected) {
    const state = await adapter.getState();
    requireValue(state.target === target && state.draft === true && state.base === base &&
      state.head === head, 'Wrong draft or stale capture. Recheck the revisions.');
    const body = clean(state.body);
    requireValue(expected === undefined || body === expected, 'PR description changed');
    return body;
  }

  const original = await current();
  const parts = original.split(clean(placeholder));
  requireValue(parts.length === 2, 'Expected one exact comparison placeholder');
  const urls = new Set();
  const table = ['| Before | After |', '| --- | --- |'];
  for (const row of rows) {
    const cells = [];
    for (const image of row) {
      await current(original);
      const src = await adapter.upload({ target, original, ...image });
      const url = https(src);
      requireValue(origins.has(url.origin) && !urls.has(url.href), 'Unexpected or repeated attachment');
      urls.add(url.href);
      image.src = src;
      cells.push('![' + image.alt + '](' + src + ')');
    }
    table.push('| ' + cells.join(' | ') + ' |');
  }
  const body = parts.join(table.join('\n'));
  await current(original);
  await adapter.save({ target, original, body });
  await adapter.reopen(target);
  await current(body);
  const sources = rows.map(row => row.map(image => image.src));
  requireValue(await adapter.verify({ target, sources }) === true, 'Saved images not verified');
  return { target, base, head, contexts: pairs.map(p => p.context), sources };
}

// The caller supplies trusted locators for the draft body, never a comment box.
export function browserAdapter({ page, editor, fileInput, save, reopen, table, getState, timeout = 15000 }) {
  async function check(target, locator, element = locator) {
    requireValue(page.url() === target && locator.page() === page &&
      await element.evaluate((el, url) => el.isConnected && el.ownerDocument.defaultView === window.top &&
        location.href === url, target), 'Unexpected PR page or frame');
  }
  // A locator can resolve to another document between validation and action.
  async function act(target, locator, action) {
    const element = await locator.elementHandle({ timeout });
    try {
      await check(target, locator, element);
      await action(element);
    } finally {
      await element.dispose();
    }
  }
  async function replace(target, expected, body) {
    await check(target, editor);
    const updated = await editor.evaluate((el, { expected, body }) => {
      if (!(el instanceof HTMLTextAreaElement) || el.value !== expected) return false;
      Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set.call(el, body);
      el.dispatchEvent(new Event('input', { bubbles: true }));
      return true;
    }, { expected, body });
    requireValue(updated, 'Editor changed during upload');
  }
  return {
    getState, reopen,
    async upload({ target, original, name, buffer }) {
      await check(target, editor);
      requireValue(await editor.inputValue() === original, 'Unexpected unsaved edits');
      await editor.focus();
      await editor.evaluate(el => el.setSelectionRange(el.value.length, el.value.length));
      await act(target, fileInput, input =>
        input.setInputFiles({ name, mimeType: 'image/png', buffer }, { timeout }));
      const handle = await editor.elementHandle();
      const result = await page.waitForFunction(({ el, original }) => {
        if (!el.value.startsWith(original)) throw new Error('Editor changed during upload');
        const extra = el.value.slice(original.length).trim();
        const markdown = extra.match(/^!\[[^\]\n]*\]\((https:\/\/[^)\s]+)\)$/);
        const html = extra.match(/^<img\s+(?:[^<>]*?\s)?src=["'](https:\/\/[^"'<>]+)["'][^<>]*>$/i);
        const src = markdown?.[1] ?? html?.[1];
        return src && { src, value: el.value };
      }, { el: handle, original }, { timeout });
      const { src, value } = await result.jsonValue();
      await replace(target, value, original);
      return src.replaceAll('&amp;', '&');
    },
    async save({ target, original, body }) {
      await replace(target, original, body);
      requireValue(await editor.inputValue() === body, 'Editor changed before save');
      await act(target, save, button => button.click({ timeout }));
    },
    async verify({ target, sources }) {
      await check(target, table);
      const rows = table.locator('tbody > tr');
      if (await rows.count() !== sources.length) return false;
      for (const [i, pair] of sources.entries()) {
        const cells = rows.nth(i).locator('td');
        if (await cells.count() !== 2) return false;
        for (const [j, src] of pair.entries()) {
          const img = cells.nth(j).locator('img');
          await img.scrollIntoViewIfNeeded({ timeout });
          await img.waitFor({ state: 'visible', timeout });
          if (!await img.evaluate(async (el, src) => {
            await el.decode();
            return el.complete && el.naturalWidth > 0 && el.src === new URL(src).href;
          }, src)) return false;
        }
      }
      return page.url() === target;
    },
  };
}
