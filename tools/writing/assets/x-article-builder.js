// Page helpers for building an X Article draft in the in-app browser (x.com/compose/articles/edit/<id>).
// Loaded by the script article_build.py writes (window.__segs is prepended). Used on 2026-10-21 for the first Article.
//
// The loop, per segment k (see x-article-guide.md "The post that carries it"):
//   html: javascript_tool  await __pasteSeg(k)
//   code: computer key cmd+ArrowDown            (real keypress: puts X's own cursor at the end)
//         computer left_click the toolbar Insert, wait 1 s, left_click "Code"   (real clicks: the menu
//         closes when a script hands back control, so it can't be opened from here)
//         javascript_tool  await __fillCode(k)
// Images are not segments: their markers (">>> IMAGE n GOES HERE <<<") are pasted as text and Sid uploads them.
// Clear the body first if needed: click in it, javascript_tool __selectAll(), then computer key Backspace.

window.__ed = () => document.querySelector('[data-testid=composer]');

window.__toEnd = () => {
  const ed = __ed(); ed.focus();
  const r = document.createRange(); r.selectNodeContents(ed); r.collapse(false);
  const s = getSelection(); s.removeAllRanges(); s.addRange(r);
  document.dispatchEvent(new Event('selectionchange'));
};

window.__selectAll = () => {
  const ed = __ed(); const r = document.createRange(); r.selectNodeContents(ed);
  const s = getSelection(); s.removeAllRanges(); s.addRange(r);
  document.dispatchEvent(new Event('selectionchange'));
  return s.toString().length;
};

// A real Cmd+V doesn't reach the page from the pane; a paste event carrying text/html does, and Draft.js keeps
// headings, bold and lists. <pre> arrives as plain paragraphs, which is why code goes through Insert > Code.
window.__pasteHTML = (html) => {
  const ed = __ed(); __toEnd();
  const plain = new DOMParser().parseFromString(html, 'text/html').body.innerText;
  const dt = new DataTransfer(); dt.setData('text/html', html); dt.setData('text/plain', plain);
  return ed.dispatchEvent(new ClipboardEvent('paste', {clipboardData: dt, bubbles: true, cancelable: true}));
};

window.__pasteSeg = async (k) => {
  if (__segs[k].t !== 'html') return `segment ${k} is ${__segs[k].t}, not html`;
  __pasteHTML(__segs[k].v); await new Promise(r => setTimeout(r, 700));
  return `pasted ${k}`;
};

window.__setVal = (el, v) => {
  const proto = el.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
  Object.getOwnPropertyDescriptor(proto, 'value').set.call(el, v);
  el.dispatchEvent(new Event('input', {bubbles: true}));
};

// Fill the open "Insert code" dialog (its textarea has no placeholder attribute) and press its Insert.
window.__fillCode = async (k) => {
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  if (__segs[k].t !== 'code') return `segment ${k} is ${__segs[k].t}, not code`;
  const ta = document.querySelector('[role=dialog] textarea');
  if (!ta) return 'no code dialog open';
  ta.focus(); __setVal(ta, __segs[k].v); await sleep(300);
  const btn = [...document.querySelectorAll('[role=dialog] [role=button], [role=dialog] button')]
    .find(b => b.textContent.trim() === 'Insert');
  if (!btn) return 'no Insert button in the dialog';
  btn.click(); await sleep(900);
  return document.querySelector('[role=dialog] textarea') ? 'dialog still open' : 'ok';
};

// Check: code blocks in order and where they sit, the tail of the body, and X's own word count.
window.__report = () => {
  const b = [...__ed().querySelectorAll('[data-block=true]')];
  return {
    blocks: b.length,
    code: b.map((x, i) => x.tagName === 'SECTION' ? i + ': ' + x.innerText.slice(0, 24).replace(/\n/g, ' ') : null).filter(Boolean),
    expectedCode: __segs.filter(s => s.t === 'code').length,
    tail: b.slice(-2).map(x => x.tagName + ' ' + x.innerText.slice(0, 50)),
    words: (document.body.innerText.match(/\d[\d,]* words/) || [])[0],
  };
};

window.__segs.length;
