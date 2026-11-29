/**
 * note.com に画像付き記事を投稿するスタンドアロンスクリプト
 * Usage: node post-with-images.js <jsonPath>
 *
 * JSON format (新):
 * {
 *   "title": "記事タイトル",
 *   "eyecatch_image": "/path/to/eyecatch.jpg",   // note見出し画像(専用フィールド)
 *   "section_images": ["/path/i1.jpg", ...],     // 本文中に [IMG:N] マーカーで挿入
 *   "footer_images": ["/path/banner.jpg"],       // 本文末尾に貼り付け
 *   "body": "本文 ... [IMG:0] ... [IMG:1] ...",  // [IMG:N]はsection_images[N]
 *   "tags": "tag1,tag2",
 *   "publish": true
 * }
 *
 * 旧format互換: images[] はある場合、images[0]=eyecatch, images[1:]=section_images として扱う
 */
import { loadPublicationReceipt, reconcilePublication } from './publication-receipt.js';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import dotenv from 'dotenv';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
dotenv.config({ path: process.env.NOTE_ENV_FILE || path.resolve(__dirname, '..', '.env'), quiet:true });

const EMAIL = process.env.NOTE_EMAIL;
const PASSWORD = process.env.NOTE_PASSWORD;
const USERNAME = process.env.NOTE_USERNAME;
const STATE_PATH = process.env.NOTE_STATS_AUTH_STATE || path.join(os.homedir(), '.note-mcp-state.json');
const UA = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/127.0.0.0 Safari/537.36';

async function pasteImage(page, imgPath) {
  const before = await page.locator('.ProseMirror img').count();
  const imgData = fs.readFileSync(imgPath);
  await page.evaluate(async (imgBase64) => {
    const response = await fetch(`data:image/jpeg;base64,${imgBase64}`);
    const blob = await response.blob();
    const file = new File([blob], 'image.jpg', { type: 'image/jpeg' });
    const dt = new DataTransfer();
    dt.items.add(file);
    const pasteEvent = new ClipboardEvent('paste', {
      clipboardData: dt,
      bubbles: true,
      cancelable: true,
    });
    const editor = document.querySelector('[contenteditable="true"][role="textbox"], .ProseMirror');
    if (editor) editor.dispatchEvent(pasteEvent);
  }, imgData.toString('base64'));
  await page.waitForFunction(n => document.querySelectorAll('.ProseMirror img').length > n, before, {timeout:30000});
  await page.waitForFunction(() => [...document.querySelectorAll('.ProseMirror img')].every(img => img.complete && img.naturalWidth > 0 && /^https:/.test(img.src)), null, {timeout:30000});
}

/**
 * テキストを段落構造を保ってタイプする。
 * - \n\n (空行) → Enter で新段落
 * - \n (単一) → Shift+Enter で行内改行
 * ProseMirror は keyboard.type の \n を区切りに変換しないため、明示キープレスが必要。
 */
async function typeLineWithRequiredLinks(page, line, requiredLinks) {
  const escape = text => text.replace(/[&<>"']/g, c => ({
    '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'
  })[c]);
  const hits = requiredLinks.filter(url => line.includes(url));
  if (!hits.length) {
    await page.keyboard.type(line, { delay: 1 });
    return;
  }
  const positions = hits.map(url => ({url, at: line.indexOf(url)})).sort((a,b)=>a.at-b.at);
  let offset = 0;
  let html = '';
  for (const {url,at} of positions) {
    html += escape(line.slice(offset,at)) + '<a href="' + escape(url) + '">' + escape(url) + '</a>';
    offset = at + url.length;
  }
  html += escape(line.slice(offset));
  await page.evaluate(({html,line}) => {
    const data = new DataTransfer();
    data.setData('text/html', '<p>' + html + '</p>');
    data.setData('text/plain', line);
    const editor = document.querySelector('[contenteditable="true"][role="textbox"], .ProseMirror');
    if (!editor) throw new Error('Note editor not found');
    editor.dispatchEvent(new ClipboardEvent('paste', {clipboardData:data, bubbles:true, cancelable:true}));
  }, {html,line});
}
async function typeTextWithParagraphs(page, text, requiredLinks) {
  // 先頭末尾の余計な改行は段落数として数えない
  const trimmed = text.replace(/^\n+/, '').replace(/\n+$/, '');
  if (!trimmed) return;
  const paragraphs = trimmed.split(/\n{2,}/);
  for (let p = 0; p < paragraphs.length; p++) {
    const para = paragraphs[p];
    const lines = para.split('\n');
    for (let l = 0; l < lines.length; l++) {
      if (lines[l]) {
        await typeLineWithRequiredLinks(page, lines[l], requiredLinks);
      }
      if (l < lines.length - 1) {
        // 段落内の単一改行 → 行内改行(<br>)
        await page.keyboard.down('Shift');
        await page.keyboard.press('Enter');
        await page.keyboard.up('Shift');
      }
    }
    if (p < paragraphs.length - 1) {
      // 段落区切り → 新段落
      await page.keyboard.press('Enter');
    }
  }
}

/**
 * 本文を [IMG:N] マーカーで分割し、テキスト→画像→テキスト の順でタイプ&ペースト
 */
async function typeBodyWithInlineImages(page, body, sectionImages, requiredLinks) {
  const parts = body.split(/\[IMG:(\d+)\]/);
  // parts = [text0, "0", text1, "1", text2, ...]
  for (let i = 0; i < parts.length; i++) {
    if (i % 2 === 0) {
      // テキストブロック (段落構造を保ってタイプ)
      if (parts[i]) {
        await typeTextWithParagraphs(page, parts[i], requiredLinks);
      }
    } else {
      // [IMG:N] マーカー
      const imgIdx = parseInt(parts[i], 10);
      if (!sectionImages[imgIdx]) throw new Error(`Missing section image ${imgIdx}`);
      if (sectionImages[imgIdx]) {
        // テキスト終端後の改行を確保
        await page.keyboard.press('Enter');
        console.log(`[note] inline image ${imgIdx + 1}/${sectionImages.length}: ${sectionImages[imgIdx]}`);
        await pasteImage(page, sectionImages[imgIdx]);
        await page.keyboard.press('Enter');
        await page.waitForTimeout(800);
      }
    }
  }
  await page.waitForTimeout(2000);
}

async function main() {
  const args = process.argv.slice(2);
  const reconcileOnly = args[0] === '--reconcile';
  const jsonPath = args[reconcileOnly ? 1 : 0];
  if (!jsonPath || args.length !== (reconcileOnly ? 2 : 1)) {
    console.error('Usage: node post-with-images.js [--reconcile] <jsonPath>');
    process.exitCode = 2;
    return;
  }

  const config = JSON.parse(fs.readFileSync(jsonPath, 'utf-8'));
  let {
    title,
    note_key,               // 指定すれば既存記事を編集(リメイク)
    eyecatch_image,
    section_images = [],
    footer_images = [],
    images = [],            // legacy
    body,
    tags = '',
    publish = false,
  } = config;

  // 旧format互換: images[] が指定されてたら、最初をeyecatch、残りをsection扱い
  if (!eyecatch_image && images.length > 0) {
    eyecatch_image = images[0];
    if (section_images.length === 0 && images.length > 1) {
      section_images = images.slice(1);
    }
  }

  const receiptPath = config.receipt_path || `${jsonPath}.receipt.json`;
  const scheduled = config.publication_slot !== undefined;
  if (scheduled && (!path.isAbsolute(config.receipt_path || '') || !publish || note_key))
    throw new Error('Scheduled publication requires absolute receipt, no existing note key and publish:true');
  const store = loadPublicationReceipt(receiptPath, config);
  const reconcile = async () => {
    const result = await reconcilePublication({store, config, username:USERNAME});
    console.log(JSON.stringify(result));
    if (!result.ok) process.exitCode = 3;
    return result;
  };
  if (reconcileOnly) { await reconcile(); return; }

  let receipt = store.read();
  if ((receipt && scheduled) || ['published', 'submitted', 'submitting'].includes(receipt?.status)) {
    // Any existing scheduled attempt is reconciled without ever opening an editor.
    await reconcile();
    return;
  }
  if (receipt?.noteKey) note_key = receipt.noteKey;
  if (note_key && !/^n[a-z0-9]{6,30}$/.test(note_key)) throw new Error('Invalid note key');
  const saveReceipt = updates => { receipt = store.write(updates); return receipt; };

  console.log(`[note] title: ${title}`);
  console.log(`[note] eyecatch=${eyecatch_image ? '○' : '×'} sections=${section_images.length} footer=${footer_images.length} publish=${publish}`);

  const { chromium } = await import('playwright');
  const { getAuthenticatedAccount, cleanup } = await import('./note-client.js');
  const account = await getAuthenticatedAccount();
  await cleanup();
  if (account.urlname !== USERNAME) throw new Error('Unexpected note account');
  // Claim before opening a mutable editor. Concurrent invocations cannot both claim.
  if (scheduled) receipt = store.write({status:'started'}, {claim:true});
  const browser = await chromium.launch({ headless: false });
  let storage = null;
  if (fs.existsSync(STATE_PATH)) {
    try { storage = JSON.parse(fs.readFileSync(STATE_PATH, 'utf-8')); } catch {}
  }
  const context = await browser.newContext({ userAgent: UA, storageState: storage || undefined });
  const page = await context.newPage();

  try {
    // 1. Open editor (new or existing)
    const isEdit = Boolean(note_key);
    const editorUrl = isEdit
      ? `https://editor.note.com/notes/${note_key}/edit/`
      : 'https://editor.note.com/new';
    console.log(`[note] mode: ${isEdit ? 'EDIT' : 'NEW'} - ${editorUrl}`);
    await page.goto(editorUrl, { waitUntil: 'domcontentloaded', timeout: 30000 });
    await page.locator('textarea[placeholder*="タイトル"], input[placeholder*="タイトル"], [aria-label*="タイトル"]').first().waitFor({timeout:60000});
    const createdKey = page.url().match(/\/notes\/(n[a-z0-9]+)\/edit/i)?.[1];
    if (createdKey) saveReceipt({noteKey:createdKey, status:'draft'});

    // 2. Set title (edit mode: clear first)
    const titleSelector = 'textarea[placeholder*="タイトル"], input[placeholder*="タイトル"], [aria-label*="タイトル"]';
    await page.waitForSelector(titleSelector, { timeout: 15000 });
    if (isEdit) {
      await page.locator(titleSelector).first().click();
      await page.keyboard.press(process.platform === 'darwin' ? 'Meta+A' : 'Control+A');
      await page.keyboard.press('Backspace');
    }
    await page.fill(titleSelector, title);
    console.log('[note] title set');

    // 3. Click body editor and clear existing content (edit mode)
    const bodySelector = '[contenteditable="true"][role="textbox"], .ProseMirror';
    await page.waitForSelector(bodySelector, { timeout: 15000 });
    const bodyLocator = page.locator(bodySelector).first();
    await bodyLocator.click();
    if (isEdit) {
      console.log('[note] clearing existing body...');
      await page.keyboard.press(process.platform === 'darwin' ? 'Meta+A' : 'Control+A');
      await page.keyboard.press('Backspace');
      await page.waitForTimeout(1000);
    }

    // 3b. Upload eyecatch (見出し画像)
    //     フロー: aria="画像を追加" クリック → モーダル → "画像をアップロード" クリック → filechooser
    if (eyecatch_image && fs.existsSync(eyecatch_image)) {
      try {
        console.log(`[note] attempting eyecatch upload: ${eyecatch_image}`);
        const eyecatchBtn = page.locator('button[aria-label="画像を追加"], button:has(svg[aria-label="画像を追加"])').first();
        if (await eyecatchBtn.isVisible({ timeout: 3000 }).catch(() => false)) {
          await eyecatchBtn.click();
          await page.waitForTimeout(2000);
          // モーダル内「画像をアップロード」ボタン
          const uploadOption = page.locator('button:has-text("画像をアップロード")').first();
          const [fileChooser] = await Promise.all([
            page.waitForEvent('filechooser', { timeout: 10000 }),
            uploadOption.click(),
          ]);
          await fileChooser.setFiles(eyecatch_image);
          await page.waitForTimeout(6000); // アップロード+切り抜き待ち
          // 切り抜き/挿入確定ボタン
          const confirmBtn = page.getByRole('button', {
            name: /^保存$|^適用$|^追加$|^決定$|^OK$|^挿入$|^完了$|^この画像を使用$|^使用する$/,
          }).first();
          if (await confirmBtn.isVisible({ timeout: 5000 }).catch(() => false)) {
            await confirmBtn.click();
            await page.waitForTimeout(4000);
            console.log('[note] eyecatch confirm button clicked');
          }
          console.log('[note] eyecatch uploaded');
        } else {
          throw new Error('Eyecatch upload button not found');
        }
      } catch (e) {
        throw new Error(`Eyecatch upload failed: ${e.message}`);
      }
    }

    await page.screenshot({path: `${jsonPath}.cover.png`});

    // 4. Type body with inline section images
    console.log('[note] typing body with inline images...');
    await bodyLocator.click();
    const requiredLinks = config.required_editor_links || [];
    if (!Array.isArray(requiredLinks) || requiredLinks.length > 2 ||
        requiredLinks.some(u => typeof u !== 'string' || !u.startsWith('https://') || !body.includes(u)))
      throw new Error('Invalid required publication links');
    await typeBodyWithInlineImages(page, body, section_images, requiredLinks);
    if (requiredLinks.length) {
      const hrefs = await bodyLocator.locator('a[href]').evaluateAll(anchors => anchors.map(a => a.getAttribute('href')));
      if (requiredLinks.some(url => hrefs.filter(href => href === url).length !== 1))
        throw new Error('A required publication hyperlink was not found exactly once in the editor');
    }

    // 4b. Paste footer images (e.g., affiliate CTA banner) after body
    if (footer_images.length > 0) {
      await page.keyboard.press('Enter');
      await page.keyboard.press('Enter');
    }
    for (let i = 0; i < footer_images.length; i++) {
      console.log(`[note] footer image ${i + 1}/${footer_images.length}: ${footer_images[i]}`);
      await pasteImage(page, footer_images[i]);
      await page.keyboard.press('Enter');
      await page.waitForTimeout(1000);
    }

    await page.screenshot({path: `${jsonPath}.draft.png`, fullPage:true});

    // 5. edit モード: 下書き保存をスキップ、直接「公開設定」へ
    //    new モード: 一旦下書き保存
    let noteKey = note_key || null;
    if (!isEdit) {
      const draftBtn = page.getByRole('button', { name: /下書き保存|下書き/ }).first();
      await draftBtn.click({ timeout: 10000 });
      await page.waitForTimeout(3000);
      const url = page.url();
      const keyMatch = url.match(/\/n\/([a-z0-9]+)/i) || url.match(/notes\/([a-z0-9]+)/i);
      noteKey = keyMatch ? keyMatch[1] : null;
      if (!noteKey || noteKey === 'new') noteKey = createdKey;
      if (!noteKey) throw new Error('Draft key was not captured');
      saveReceipt({noteKey, status:'draft'});
      console.log(`[note] draft saved: noteKey=${noteKey}`);
    } else {
      console.log(`[note] edit mode, will go straight to publish settings: noteKey=${noteKey}`);
    }

    // 6. Publish flow with eyecatch upload (edit時も同じ)
    if (publish && noteKey) {
      // 6a. Click "公開設定/公開に進む/更新"
      const publishMenu = page.getByRole('button', {
        name: /公開設定|公開に進む|次へ|更新/,
      }).first();
      await publishMenu.click({ timeout: 10000 });
      await page.waitForTimeout(3000);

      await page.locator('input[type="radio"][value="free"]').check();

      // 6b. Cover was uploaded in the editor.

      // 6c. Enter tags
      if (tags) {
        try {
          const tagInput = page.locator('input[placeholder*="タグ"]').first();
          const tagList = tags.split(',').map(t => t.trim()).filter(Boolean);
          for (const tag of tagList) {
            await tagInput.fill(tag);
            await page.keyboard.press('Enter');
            await page.waitForTimeout(500);
          }
        } catch (e) {
          console.log('[note] tag input skipped:', e.message);
        }
      }

      // 6d. Final publish / update
      const finalBtn = page.getByRole('button', {
        name: /^公開$|投稿する|公開する|^更新$|更新する/,
      }).first();
      // Persist intent before the potentially accepted request. Click timeout
      // does not prove the remote side did not publish.
      saveReceipt({noteKey, status:'submitting'});
      await finalBtn.click({ timeout: 10000 });
      await page.waitForTimeout(5000);
      console.log(`[note] ${isEdit ? 'updated published' : 'published'}: https://note.com/${USERNAME}/n/${noteKey}`);
    }

    if (publish) {
      if (!noteKey) throw new Error('Missing published note key');
      const verified = await reconcile();
      if (!verified.ok) return;
    }

    // Save state
    const state = await context.storageState();
    fs.writeFileSync(STATE_PATH, JSON.stringify(state), {mode:0o600});

    await page.screenshot({ path: path.join(path.dirname(jsonPath), 'note_post_final.png') });
    console.log(`[note] done. noteKey=${noteKey}`);
    console.log(JSON.stringify({ ok: true, noteKey, url: `https://note.com/${USERNAME}/n/${noteKey}` }));

  } catch (error) {
    await page.screenshot({path: `${jsonPath}.error.png`, fullPage:true}).catch(()=>{});
    throw error;
  } finally {
    await browser.close();
  }
}

if (process.argv[2] !== '--reconcile' && process.env.NOTE_ALLOW_PUBLISH !== '1') {
  console.error('Publishing disabled; use the explicit publish mode in the application flow.');
  process.exit(2);
}

main().catch(e => {
  if (process.argv[2] === '--reconcile') {
    console.log(JSON.stringify({ok:false,status:'unknown',reason:'invalid_article_or_receipt'}));
    process.exitCode = 3;
  } else {
    console.error(e);
    process.exitCode = 1;
  }
});
