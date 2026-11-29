import assert from 'node:assert/strict';
import { test } from 'node:test';
import { assertEditorHeadings, renderTextBlock, splitBodyImages } from '../src/note/infrastructure/browser/editor-body.js';

test('AI sections remain distinct headings across an inline image and single newlines', () => {
  const parts = splitBodyImages('導入\r\n[IMG:0]\r\n## 何が変わった？\r\n変更点\r\n## 何に使えそう？\n用途\n\n## おすすめと注意点\n注意\n## まずこれから\n手順');
  assert.equal(parts[1], '0');
  assert.equal(renderTextBlock(parts[0]).html, '<p>導入</p>');
  const result = renderTextBlock(parts[2]);
  assert.deepEqual(result.headings, ['何が変わった？', '何に使えそう？', 'おすすめと注意点', 'まずこれから']);
  assert.equal(result.html, '<h2>何が変わった？</h2><p>変更点</p><h2>何に使えそう？</h2><p>用途</p><h2>おすすめと注意点</h2><p>注意</p><h2>まずこれから</h2><p>手順</p>');
  assertEditorHeadings(result.headings, result.headings);
  assert.throws(() => assertEditorHeadings(result.headings, result.headings.slice(0, 1)), /stopped before publishing/);
  assert.throws(() => assertEditorHeadings(result.headings, [...result.headings].reverse()));
});

test('links end before subsequent headings and input HTML is escaped', () => {
  const source = 'https://example.com/notes?q=a&lang=ja#first';
  const profile = 'https://example.com/profile';
  const {html} = renderTextBlock('## <公式資料>\n- ' + source + '\n## Instagram\n案内 ' + profile + '\n次の文\n\n別段落', [profile]);
  assert.equal(html, '<h2>&lt;公式資料&gt;</h2><p>- <a href="https://example.com/notes?q=a&amp;lang=ja#first">https://example.com/notes?q=a&amp;lang=ja#first</a></p><h2>Instagram</h2><p>案内 <a href="https://example.com/profile">https://example.com/profile</a><br>次の文</p><p>別段落</p>');
});
