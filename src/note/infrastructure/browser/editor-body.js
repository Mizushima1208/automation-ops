const escapeHtml = text => text.replace(/[&<>"']/g, c => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
})[c]);

export const splitBodyImages = body => body.replace(/\r\n?/g, '\n').split(/\[IMG:(\d+)\]/);
const headingLine = /^ {0,3}#{1,6}[ \t]+(\S.*?)\s*$/;

export function renderTextBlock(text, requiredLinks = []) {
  const blocks = [];
  const headings = [];
  let paragraph = [];
  const flush = () => {
    if (paragraph.length) blocks.push('<p>' + paragraph.join('<br>') + '</p>');
    paragraph = [];
  };
  const renderLine = line => {
    const standalone = line.match(/^\s*(?:[-*]\s+)?(https:\/\/[^\s<>]+)\s*$/)?.[1];
    const urls = [...new Set([...requiredLinks, ...(standalone ? [standalone] : [])])];
    let html = '';
    let offset = 0;
    while (offset < line.length) {
      const hit = urls.map(url => ({ url, at: line.indexOf(url, offset) }))
        .filter(x => x.at >= 0)
        .sort((a, b) => a.at - b.at || b.url.length - a.url.length)[0];
      if (!hit) return html + escapeHtml(line.slice(offset));
      const url = escapeHtml(hit.url);
      html += escapeHtml(line.slice(offset, hit.at)) + '<a href="' + url + '">' + url + '</a>';
      offset = hit.at + hit.url.length;
    }
    return html;
  };
  for (const line of text.split('\n')) {
    if (!line.trim()) { flush(); continue; }
    const heading = headingLine.exec(line)?.[1];
    if (heading) {
      flush();
      headings.push(heading);
      // note supports h2/h3; use uniform section headings in the public article.
      blocks.push('<h2>' + escapeHtml(heading) + '</h2>');
    } else {
      paragraph.push(renderLine(line));
    }
  }
  flush();
  return { html: blocks.join(''), headings };
}

export function assertEditorHeadings(expected, actual) {
  const normalize = value => value.replace(/\s+/g, ' ').trim();
  if (expected.length !== actual.length ||
      expected.some((heading, i) => normalize(heading) !== normalize(actual[i])))
    throw new Error('Article section headings do not match the editor document; stopped before publishing');
}

const entities = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", nbsp: ' ' };
function headingText(html) {
  return html.replace(/<[^>]+>/g, '').replace(/&(#x[\da-f]+|#\d+|amp|lt|gt|quot|apos|nbsp);/gi, (match, key) => {
    if (key[0] !== '#') return entities[key.toLowerCase()] ?? match;
    const n = key[1].toLowerCase() === 'x' ? Number.parseInt(key.slice(2), 16) : Number(key.slice(1));
    return n >= 0 && n <= 0x10ffff ? String.fromCodePoint(n) : match;
  });
}

export function assertPublishedHeadings(body, html) {
  const expected = splitBodyImages(body).flatMap((part, i) => i % 2 ? [] : renderTextBlock(part).headings);
  const actual = [...html.matchAll(/<h([23])\b[^>]*>([\s\S]*?)<\/h\1>/gi)].map(m => headingText(m[2]));
  assertEditorHeadings(expected, actual);
}
