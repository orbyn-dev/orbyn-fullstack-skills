import { Buffer } from 'node:buffer';

function localURL(page) {
  const url = new URL(page.url());
  if (!['http:', 'https:'].includes(url.protocol) ||
      !['localhost', '127.0.0.1', '[::1]'].includes(url.hostname) ||
      url.username || url.password) {
    throw new Error('Capture requires a local app on loopback.');
  }
  return url.href;
}

async function display(page) {
  return page.evaluate(() => JSON.stringify([
    window.innerWidth, window.innerHeight, window.devicePixelRatio,
    matchMedia('(prefers-color-scheme: dark)').matches,
    document.documentElement.getAttribute('data-theme'),
    getComputedStyle(document.documentElement).colorScheme
  ]));
}

// The caller owns the pages and supplies the exact build and scenario IDs.
export async function capturePair({ before, after, base, head, context }) {
  if (![base, head, context].every(id => typeof id === 'string' && id.trim()) ||
      base === head || before === after) {
    throw new Error('Supply two pages, distinct revision IDs and a scenario ID.');
  }
  const pages = [before, after];
  const urls = pages.map(localURL);
  const expected = await display(before);
  const images = [];
  for (const [i, page] of pages.entries()) {
    const check = async () => {
      if (localURL(page) !== urls[i] || await display(page) !== expected) {
        throw new Error('Navigation, viewport or theme mismatch. Recapture both pages.');
      }
    };
    await check();
    const image = await page.screenshot({ type: 'png' });
    await check();
    if (!Buffer.isBuffer(image) || !image.length) throw new Error('Missing PNG capture.');
    images.push(image);
  }
  return { base, head, context, before: images[0], after: images[1] };
}
