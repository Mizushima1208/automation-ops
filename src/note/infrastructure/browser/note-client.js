import { chromium } from 'playwright';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import dotenv from 'dotenv';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
dotenv.config({ path: process.env.NOTE_ENV_FILE || path.resolve(__dirname, '..', '.env') });

const EMAIL = process.env.NOTE_EMAIL;
const PASSWORD = process.env.NOTE_PASSWORD;
const USERNAME = process.env.NOTE_USERNAME;
const STATE_PATH = process.env.NOTE_STATS_AUTH_STATE || path.join(os.homedir(), '.note-mcp-state.json');
const UA = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/127.0.0.0 Safari/537.36';

let browser = null;
let context = null;

async function getBrowser() {
  if (!browser) {
    browser = await chromium.launch({ headless: true });
  }
  return browser;
}

async function loginViaApi() {
  const res = await fetch('https://note.com/api/v1/sessions/sign_in', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'User-Agent': UA },
    body: JSON.stringify({ login: EMAIL, password: PASSWORD }),
  });
  if (!res.ok) throw new Error(`Login failed: ${res.status}`);
  const setCookie = res.headers.getSetCookie?.() || res.headers.raw?.()['set-cookie'] || [];
  const sessionCookie = setCookie.find(c => c.startsWith('_note_session_v5'));
  if (!sessionCookie) throw new Error('No session cookie in login response');
  const value = sessionCookie.split(';')[0].split('=')[1];
  return value;
}

async function getContext() {
  if (context) return context;
  const b = await getBrowser();
  let storage = null;
  if (fs.existsSync(STATE_PATH)) {
    try { storage = JSON.parse(fs.readFileSync(STATE_PATH, 'utf-8')); } catch {}
  }
  context = await b.newContext({
    userAgent: UA,
    storageState: storage || undefined,
    viewport: { width: 1400, height: 900 },
  });
  // Verify session or refresh
  const ok = await verifySession(context);
  if (!ok) {
    const sessionValue = await loginViaApi();
    await context.addCookies([{
      name: '_note_session_v5',
      value: sessionValue,
      domain: '.note.com',
      path: '/',
      secure: true,
      httpOnly: true,
      sameSite: 'Lax',
    }]);
    await saveState();
  }
  return context;
}

async function verifySession(ctx) {
  const page = await ctx.newPage();
  try {
    const res = await page.request.get('https://note.com/api/v2/current_user', { timeout: 10000 });
    if (res.ok()) return true;
  } catch {}
  finally { await page.close(); }
  return false;
}

async function saveState() {
  if (!context) return;
  const state = await context.storageState();
  fs.writeFileSync(STATE_PATH, JSON.stringify(state, null, 2), {mode:0o600});
}

function markdownToHtml(md) {
  // Minimal MD→HTML for note editor. note.com editor supports basic HTML paste.
  return md
    .split(/\n{2,}/)
    .map(block => {
      if (/^#{1,6}\s/.test(block)) {
        const level = block.match(/^#+/)[0].length;
        const text = block.replace(/^#+\s/, '');
        return `<h${level}>${escapeHtml(text)}</h${level}>`;
      }
      if (/^[-*]\s/m.test(block)) {
        const items = block.split(/\n/).map(l => l.replace(/^[-*]\s/, '')).map(t => `<li>${escapeHtml(t)}</li>`).join('');
        return `<ul>${items}</ul>`;
      }
      if (/^\|.*\|/.test(block)) {
        return `<pre>${escapeHtml(block)}</pre>`;
      }
      return `<p>${escapeHtml(block).replace(/\n/g, '<br>')}</p>`;
    })
    .join('\n');
}

function escapeHtml(s) {
  return s.replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
}

// ===== Public API =====

export async function postDraftNote({ title, body, bodyFormat = 'markdown' }) {
  const ctx = await getContext();
  const page = await ctx.newPage();
  try {
    await page.goto('https://note.com/notes/new', { waitUntil: 'domcontentloaded', timeout: 30000 });
    await page.waitForTimeout(3000);

    // Title field — usually textarea or contenteditable with placeholder "記事タイトル"
    const titleSelector = [
      'textarea[placeholder*="タイトル"]',
      'input[placeholder*="タイトル"]',
      '[aria-label*="タイトル"]',
      'textarea.o-editor__title',
    ].join(', ');
    await page.waitForSelector(titleSelector, { timeout: 15000 });
    await page.fill(titleSelector, title);

    // Body contenteditable area
    const bodySelector = [
      '[contenteditable="true"][role="textbox"]',
      '.ProseMirror',
      '[data-placeholder*="本文"]',
    ].join(', ');
    await page.waitForSelector(bodySelector, { timeout: 15000 });
    const bodyLocator = page.locator(bodySelector).first();
    await bodyLocator.click();
    const text = bodyFormat === 'html' ? body : body; // paste as plain text preserving line breaks
    await page.keyboard.type(text, { delay: 2 });

    await page.waitForTimeout(2000);

    // Click draft save — usually 下書き保存 button
    const draftBtn = page.getByRole('button', { name: /下書き保存|下書き/ }).first();
    await draftBtn.click({ timeout: 10000 });
    await page.waitForTimeout(3000);

    // Capture note key from URL
    const url = page.url();
    const keyMatch = url.match(/\/n\/([a-z0-9]+)/i) || url.match(/notes\/([a-z0-9]+)/i);
    const noteKey = keyMatch ? keyMatch[1] : null;

    await saveState();
    return { ok: true, noteKey, url, title };
  } finally {
    await page.close();
  }
}

export async function publishNote({ noteKey }) {
  const ctx = await getContext();
  const page = await ctx.newPage();
  try {
    await page.goto(`https://note.com/notes/${noteKey}/edit`, { waitUntil: 'domcontentloaded', timeout: 30000 });
    await page.waitForTimeout(3000);
    // Open publish settings
    const publishMenu = page.getByRole('button', { name: /公開設定|公開に進む|次へ/ }).first();
    await publishMenu.click({ timeout: 10000 });
    await page.waitForTimeout(2000);
    // Final publish button
    const finalBtn = page.getByRole('button', { name: /^公開$|投稿する|公開する/ }).first();
    await finalBtn.click({ timeout: 10000 });
    await page.waitForTimeout(4000);
    await saveState();
    return { ok: true, noteKey, url: page.url() };
  } finally {
    await page.close();
  }
}

export async function getMyNotes({ status = 'all', limit = 200 } = {}) {
  const ctx = await getContext();
  const page = await ctx.newPage();
  try {
    // Use undocumented API. ページ送りで全記事を取得する
    // (旧実装は page=1 固定で最初の6件しか返さないバグがあった)
    let all = [];
    for (let p = 1; p <= 100; p++) {
      const url = `https://note.com/api/v2/creators/${USERNAME}/contents?kind=note&page=${p}`;
      const res = await page.request.get(url, { headers: { 'User-Agent': UA } });
      if (!res.ok()) throw new Error(`API ${res.status()}`);
      const data = await res.json();
      const d = data?.data || {};
      const contents = d.contents || d.notes || [];
      all = all.concat(contents);
      if (d.isLastPage === true || contents.length === 0) break;
    }
    let notes = all.map(n => ({
      key: n.key, name: n.name, status: n.status, publish_at: n.publish_at,
      url: n.note_url || `https://note.com/${USERNAME}/n/${n.key}`,
    }));
    if (status !== 'all') notes = notes.filter(n => n.status === status);
    return { ok: true, count: notes.length, notes: notes.slice(0, limit) };
  } finally {
    await page.close();
  }
}

export async function searchNotes({ query, limit = 20 }) {
  const ctx = await getContext();
  const page = await ctx.newPage();
  try {
    const url = `https://note.com/api/v3/searches?context=note&q=${encodeURIComponent(query)}&size=${limit}`;
    const res = await page.request.get(url);
    const data = await res.json();
    const notes = data?.data?.notes?.contents || [];
    return { ok: true, count: notes.length, notes: notes.slice(0, limit) };
  } finally {
    await page.close();
  }
}

export async function editNote({ noteKey, title, body, bodyFormat = 'markdown' }) {
  const ctx = await getContext();
  const page = await ctx.newPage();
  try {
    await page.goto(`https://note.com/notes/${noteKey}/edit`, { waitUntil: 'domcontentloaded', timeout: 30000 });
    await page.waitForTimeout(3000);
    if (title) {
      const titleSelector = 'textarea[placeholder*="タイトル"], input[placeholder*="タイトル"]';
      await page.fill(titleSelector, title);
    }
    if (body) {
      const bodySelector = '[contenteditable="true"][role="textbox"], .ProseMirror';
      const locator = page.locator(bodySelector).first();
      await locator.click();
      await page.keyboard.press(process.platform === 'darwin' ? 'Meta+A' : 'Control+A');
      await page.keyboard.press('Backspace');
      await page.keyboard.type(body, { delay: 2 });
    }
    await page.waitForTimeout(2000);
    const saveBtn = page.getByRole('button', { name: /下書き保存|保存/ }).first();
    await saveBtn.click({ timeout: 10000 });
    await page.waitForTimeout(3000);
    await saveState();
    return { ok: true, noteKey, url: page.url() };
  } finally {
    await page.close();
  }
}

export async function uploadImage({ imagePath, noteKey }) {
  const ctx = await getContext();
  const page = await ctx.newPage();
  try {
    // Open existing note editor or create new
    const editUrl = noteKey
      ? `https://note.com/notes/${noteKey}/edit`
      : 'https://note.com/notes/new';
    await page.goto(editUrl, { waitUntil: 'domcontentloaded', timeout: 30000 });
    await page.waitForTimeout(4000);

    // Click into the body editor first
    const bodySelector = '[contenteditable="true"][role="textbox"], .ProseMirror';
    const bodyLocator = page.locator(bodySelector).first();
    await bodyLocator.click({ timeout: 10000 });
    // Move cursor to end
    await page.keyboard.press(process.platform === 'darwin' ? 'Meta+End' : 'Control+End');
    await page.waitForTimeout(500);

    // Press Enter to create a new line for the image
    await page.keyboard.press('Enter');
    await page.waitForTimeout(500);

    // Look for the "+" button or image toolbar button
    // note.com shows a floating toolbar with + button when on empty line
    const plusBtn = page.locator('button[aria-label*="追加"], button[aria-label*="画像"], [data-testid*="add"], .o-editorToolbar__button--image, button:has(svg)').first();

    // Try approach 1: fileChooser triggered by toolbar image button
    let uploaded = false;
    try {
      // Find image-related buttons in toolbar
      const imgBtns = page.locator('button').filter({ hasText: /画像/ });
      const count = await imgBtns.count();

      if (count > 0) {
        const [fileChooser] = await Promise.all([
          page.waitForEvent('filechooser', { timeout: 10000 }),
          imgBtns.first().click(),
        ]);
        await fileChooser.setFiles(imagePath);
        await page.waitForTimeout(5000);
        uploaded = true;
      }
    } catch (e) {
      console.log('[upload] toolbar button approach failed:', e.message);
    }

    // Try approach 2: direct drag-and-drop / paste via hidden input
    if (!uploaded) {
      try {
        // Some editors reveal file input after clicking add button
        const addBtns = page.locator('button').filter({ has: page.locator('svg') });
        for (let i = 0; i < Math.min(await addBtns.count(), 5); i++) {
          const btn = addBtns.nth(i);
          const label = await btn.getAttribute('aria-label').catch(() => '');
          if (label && (label.includes('画像') || label.includes('image') || label.includes('写真'))) {
            const [fileChooser] = await Promise.all([
              page.waitForEvent('filechooser', { timeout: 8000 }),
              btn.click(),
            ]);
            await fileChooser.setFiles(imagePath);
            await page.waitForTimeout(5000);
            uploaded = true;
            break;
          }
        }
      } catch (e) {
        console.log('[upload] svg button approach failed:', e.message);
      }
    }

    // Try approach 3: find any file input on the page
    if (!uploaded) {
      try {
        const inputs = page.locator('input[type="file"]');
        const inputCount = await inputs.count();
        if (inputCount > 0) {
          await inputs.first().setInputFiles(imagePath);
          await page.waitForTimeout(5000);
          uploaded = true;
        }
      } catch (e) {
        console.log('[upload] file input approach failed:', e.message);
      }
    }

    if (!uploaded) {
      return { ok: false, error: 'Could not find image upload mechanism in editor' };
    }

    // Try to capture uploaded URL
    const imgs = page.locator('img[src*="note.com"], img[src*="d2l930y2yz"]');
    const imgCount = await imgs.count();
    let src = null;
    if (imgCount > 0) {
      src = await imgs.last().getAttribute('src').catch(() => null);
    }

    // Save
    const saveBtn = page.getByRole('button', { name: /下書き保存|保存/ }).first();
    await saveBtn.click({ timeout: 10000 }).catch(() => {});
    await page.waitForTimeout(3000);

    await saveState();
    return { ok: uploaded, url: src, noteKey };
  } finally {
    await page.close();
  }
}

export async function setEyecatch({ noteKey, imagePath }) {
  const ctx = await getContext();
  const page = await ctx.newPage();
  try {
    await page.goto(`https://note.com/notes/${noteKey}/edit`, { waitUntil: 'domcontentloaded', timeout: 30000 });
    await page.waitForTimeout(3000);
    const publishMenu = page.getByRole('button', { name: /公開設定|次へ/ }).first();
    await publishMenu.click({ timeout: 10000 });
    await page.waitForTimeout(2000);
    // Eyecatch upload input
    const fileInput = page.locator('input[type="file"]').first();
    await fileInput.setInputFiles(imagePath);
    await page.waitForTimeout(5000);
    await saveState();
    return { ok: true, noteKey };
  } finally {
    await page.close();
  }
}

export async function cleanup() {
  if (context) await context.close();
  if (browser) await browser.close();
  context = null;
  browser = null;
}

export async function getAuthenticatedAccount() {
  const ctx = await getContext();
  const res = await ctx.request.get('https://note.com/api/v2/current_user', {timeout:15000});
  if (!res.ok()) throw new Error(`Session check failed: ${res.status()}`);
  const raw = await res.json();
  const user = raw.data?.user || raw.data;
  return {id:user?.id, urlname:user?.urlname, name:user?.name};
}
