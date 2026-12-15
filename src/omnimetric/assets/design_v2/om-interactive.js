
(function () {
  'use strict';
  var doc = document, root = doc.documentElement;
  root.classList.add('om-js');

  var mqReduce = window.matchMedia ? window.matchMedia('(prefers-reduced-motion: reduce)') : { matches: false };
  function reduced() { return !!mqReduce.matches; }

  /* 글자 — 리포트 언어(html lang)에 맞춤. window.OM_I18N 으로 덮어쓸 수 있음 */
  var LABELS = {
    ko: { before: '원본', after: '결과', slider: '원본·결과 경계 — 좌우로 끌거나 화살표 키', side: '나란히 보기', overlay: '겹쳐 밀어 보기',
          hint: '가운데 막대를 끌면 같은 자리의 원본과 결과가 겹쳐 보입니다', zoom: '크게 보기', close: '닫기',
          copy: '복사', copied: '복사됨', copyFail: '복사 안 됨 — 글자를 직접 선택하세요', expand: '펼치기', collapse: '접기' },
    en: { before: 'Original', after: 'Result', slider: 'Original/result divider — drag or use arrow keys', side: 'Side by side', overlay: 'Overlay slider',
          hint: 'Drag the divider to compare original and result at the same spot', zoom: 'Enlarge', close: 'Close',
          copy: 'Copy', copied: 'Copied', copyFail: 'Copy failed — select the text manually', expand: 'Expand', collapse: 'Collapse' },
    ja: { before: '元モデル', after: '結果', slider: '元モデルと結果の境界 — ドラッグまたは矢印キー', side: '並べて表示', overlay: '重ねて比較',
          hint: '中央の線をドラッグすると、同じ位置の元モデルと結果を重ねて比べられます', zoom: '拡大', close: '閉じる',
          copy: 'コピー', copied: 'コピーしました', copyFail: 'コピーできません — 文字を直接選択してください', expand: '開く', collapse: '閉じる' }
  };
  var lang = (root.getAttribute('lang') || 'ko').slice(0, 2).toLowerCase();
  var T = {}, k;
  for (k in LABELS.ko) T[k] = LABELS.ko[k];
  for (k in (LABELS[lang] || {})) T[k] = LABELS[lang][k];
  for (k in (window.OM_I18N || {})) T[k] = window.OM_I18N[k];

  function el(tag, cls, text) { var n = doc.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; }
  function each(sel, fn, ctx) { Array.prototype.forEach.call((ctx || doc).querySelectorAll(sel), fn); }
  function clamp(v, a, b) { return v < a ? a : v > b ? b : v; }
  var uid = 0; function nextId(p) { uid += 1; return 'om-' + p + '-' + uid; }

  /* 화면 읽기 프로그램용 알림 한 곳 */
  var live;
  function announce(msg) {
    if (!live) { live = el('div', 'om-sr om-ui'); live.setAttribute('aria-live', 'polite'); doc.body.appendChild(live); }
    live.textContent = ''; setTimeout(function () { live.textContent = msg; }, 30);
  }

  /* ---------- ① 용어 설명 말풍선 ----------
     data-om-tip="설명 글"                → 그 글을 보여 줌
     data-om-term="키" + (어딘가) data-om-def="키" → 그 요소(예: 표의 '뜻' 칸)의 글을 다시 씀 */
  var tipEl, tipOwner = null;
  function tipText(n) {
    if (n.hasAttribute('data-om-tip')) return n.getAttribute('data-om-tip').trim();
    var key = n.getAttribute('data-om-term'), defs = doc.querySelectorAll('[data-om-def]');
    for (var i = 0; i < defs.length; i++) if (defs[i].getAttribute('data-om-def') === key) return defs[i].textContent.replace(/\s+/g, ' ').trim();
    return '';
  }
  function placeTip(n) {
    var r = n.getBoundingClientRect(), vw = root.clientWidth, vh = root.clientHeight;
    var w = tipEl.offsetWidth, h = tipEl.offsetHeight, gap = 8;
    var top = r.bottom + gap, above = false;
    if (top + h > vh - 8 && r.top - gap - h > 8) { top = r.top - gap - h; above = true; }
    var left = clamp(r.left + r.width / 2 - w / 2, 12, vw - w - 12);
    tipEl.style.transform = ''; tipEl.classList.toggle('is-above', above);
    tipEl.style.top = Math.round(top) + 'px'; tipEl.style.left = Math.round(left) + 'px';
  }
  function showTip(n) {
    var t = n._omTip; if (!t) return;
    tipOwner = n; tipEl.textContent = t; placeTip(n);
    n.setAttribute('aria-describedby', tipEl.id); tipEl.classList.add('is-on');
  }
  function hideTip() {
    if (!tipOwner) return;
    tipOwner.removeAttribute('aria-describedby'); tipOwner = null; tipEl.classList.remove('is-on');
  }
  function initTips() {
    var nodes = doc.querySelectorAll('[data-om-tip],[data-om-term]');
    if (!nodes.length) return;
    tipEl = el('div', 'om-tip om-ui'); tipEl.id = 'om-tip'; tipEl.setAttribute('role', 'tooltip'); doc.body.appendChild(tipEl);
    Array.prototype.forEach.call(nodes, function (n) {
      var t = tipText(n); if (!t) return;
      n._omTip = t; n.classList.add('om-term');
      if (n.tabIndex < 0) n.tabIndex = 0;
      n.addEventListener('mouseenter', function () { showTip(n); });
      n.addEventListener('mouseleave', hideTip);
      n.addEventListener('focus', function () { showTip(n); });
      n.addEventListener('blur', hideTip);
      var ptype = 'mouse';
      n.addEventListener('pointerdown', function (e) { ptype = e.pointerType; });
      n.addEventListener('click', function () { // 휴대폰·펜: 눌러서 열고 닫기(마우스는 올리기만으로 충분)
        if (ptype === 'mouse') return;
        if (tipOwner === n) hideTip(); else showTip(n);
      });
    });
    doc.addEventListener('keydown', function (e) { if (e.key === 'Escape') hideTip(); });
    window.addEventListener('scroll', hideTip, { passive: true });
    window.addEventListener('resize', hideTip);
  }

  /* ---------- ② 원본/결과 밀기 비교 ----------
     <figure data-om-compare>            그림 한 장(왼쪽 반 = 원본, 오른쪽 반 = 결과) — 지금 리포트 형식
     <figure data-om-compare="pair">     그림 두 장(첫째 = 원본, 둘째 = 결과)
     묶음(부모)에 data-om-compare-group 이 있으면 '나란히 보기' 단추가 묶음에 하나만 생김 */
  function animatePos(box, from, to, ms, done) {
    var t0 = null;
    function step(ts) {
      if (t0 === null) t0 = ts;
      var p = clamp((ts - t0) / ms, 0, 1), e = p < .5 ? 2 * p * p : 1 - Math.pow(-2 * p + 2, 2) / 2; // ease-in-out(이동 → 제자리)
      box._omSet(from + (to - from) * e, true);
      if (p < 1) requestAnimationFrame(step); else if (done) done();
    }
    requestAnimationFrame(step);
  }
  function buildCompare(fig) {
    var mode = fig.getAttribute('data-om-compare') === 'pair' ? 'pair' : 'split';
    var imgs = fig.querySelectorAll(':scope > img');
    if (!imgs.length || (mode === 'pair' && imgs.length < 2)) return;
    var a = imgs[0], b = mode === 'pair' ? imgs[1] : imgs[0];
    var nw = a.naturalWidth, nh = a.naturalHeight;
    if (!nw || !nh) return;
    var box = el('div', 'om-cmp om-ui' + (mode === 'split' ? ' om-cmp--split' : ''));
    box.style.aspectRatio = (mode === 'split' ? nw / 2 : nw) + ' / ' + nh;
    var after = el('div', 'om-cmp__layer om-cmp__layer--after'), before = el('div', 'om-cmp__layer om-cmp__layer--before');
    var ia = el('img'); ia.src = b.currentSrc || b.src; ia.alt = ''; ia.draggable = false;
    var ib = el('img'); ib.src = a.currentSrc || a.src; ib.alt = ''; ib.draggable = false;
    after.appendChild(ia); before.appendChild(ib);
    var rail = el('div', 'om-cmp__rail'), handle = el('div', 'om-cmp__handle');
    handle.tabIndex = 0; handle.setAttribute('role', 'slider'); handle.setAttribute('aria-label', T.slider);
    handle.setAttribute('aria-valuemin', '0'); handle.setAttribute('aria-valuemax', '100');
    handle.innerHTML = '<svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true"><path d="M6 4 2 8l4 4M10 4l4 4-4 4" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>';
    rail.appendChild(handle);
    box.appendChild(after); box.appendChild(before); box.appendChild(rail);
    box.appendChild(el('span', 'om-cmp__tag om-cmp__tag--before', T.before));
    box.appendChild(el('span', 'om-cmp__tag om-cmp__tag--after', T.after));

    var pos = 50, raf = 0, pending = 50;
    box._omSet = function (v, quiet) {
      pending = clamp(v, 0, 100);
      if (raf) return;
      raf = requestAnimationFrame(function () {
        raf = 0; pos = pending;
        box.style.setProperty('--om-pos', pos + '%');
        box.setAttribute('data-near', pos < 14 ? 'before' : pos > 86 ? 'after' : '');
        if (!quiet) {
          handle.setAttribute('aria-valuenow', String(Math.round(pos)));
          handle.setAttribute('aria-valuetext', T.before + ' ' + Math.round(pos) + '% · ' + T.after + ' ' + Math.round(100 - pos) + '%');
        }
      });
    };
    box._omSet(50);

    function fromEvent(e) { var r = box.getBoundingClientRect(); return (e.clientX - r.left) / r.width * 100; }
    box.addEventListener('pointerdown', function (e) {
      if (e.button !== 0) return;
      box._omTouched = true; box.classList.add('is-drag');
      box.setPointerCapture(e.pointerId); box._omSet(fromEvent(e)); handle.focus({ preventScroll: true });
      e.preventDefault();
    });
    box.addEventListener('pointermove', function (e) { if (box.classList.contains('is-drag')) box._omSet(fromEvent(e)); });
    function end() { box.classList.remove('is-drag'); }
    box.addEventListener('pointerup', end); box.addEventListener('pointercancel', end);
    box.addEventListener('dblclick', function () { box._omSet(50); });
    handle.addEventListener('keydown', function (e) {
      var step = e.shiftKey ? 10 : 2, v = null;
      if (e.key === 'ArrowLeft' || e.key === 'ArrowDown') v = pos - step;
      else if (e.key === 'ArrowRight' || e.key === 'ArrowUp') v = pos + step;
      else if (e.key === 'Home') v = 0; else if (e.key === 'End') v = 100;
      if (v !== null) { box._omTouched = true; box._omSet(v); e.preventDefault(); }
    });

    fig.insertBefore(box, fig.firstChild);
    fig.classList.add('om-cmp-on');

    /* 처음 화면에 들어올 때 한 번만 막대를 살짝 밀었다 돌아옴 = '끌 수 있다'는 신호. 움직임 줄이기면 생략 */
    if (!reduced() && 'IntersectionObserver' in window) {
      var io = new IntersectionObserver(function (ents) {
        if (!ents[0].isIntersecting) return;
        io.disconnect();
        if (box._omTouched) return;
        setTimeout(function () {
          if (box._omTouched) return;
          animatePos(box, 50, 38, 420, function () { if (!box._omTouched) animatePos(box, 38, 50, 480, function () { box._omSet(50); }); });
        }, 250);
      }, { threshold: 0.6 });
      io.observe(box);
    }
  }
  function initCompare() {
    var figs = doc.querySelectorAll('[data-om-compare]');
    if (!figs.length) return;
    var groups = [];
    Array.prototype.forEach.call(figs, function (fig) {
      var first = fig.querySelector(':scope > img'); if (!first) return;
      var go = function () {
        buildCompare(fig);
        var g = fig.closest('[data-om-compare-group]') || fig;
        if (fig.classList.contains('om-cmp-on') && groups.indexOf(g) < 0) { groups.push(g); addToggle(g); }
      };
      if (first.complete && first.naturalWidth) go(); else first.addEventListener('load', go, { once: true });
    });
  }
  function addToggle(g) {
    var bar = el('div', 'om-cmp-bar om-ui');
    var hint = el('span', 'om-hint', T.hint);
    var btn = el('button', 'om-cmp-toggle', T.side); btn.type = 'button'; btn.setAttribute('aria-pressed', 'false');
    btn.addEventListener('click', function () {
      var side = !g.classList.contains('om-cmp-side');
      g.classList.toggle('om-cmp-side', side);
      btn.textContent = side ? T.overlay : T.side; btn.setAttribute('aria-pressed', String(side));
      hint.style.visibility = side ? 'hidden' : '';
    });
    bar.appendChild(hint); bar.appendChild(btn);
    if (g.matches('[data-om-compare]')) g.insertBefore(bar, g.firstChild); else g.parentNode.insertBefore(bar, g);
  }

  /* ---------- ③ 크게 보기 ----------
     <img data-om-zoom>  또는  <img data-om-zoom="설명 글">
     설명 글이 비어 있으면 figcaption → 그림 바로 다음 문단(예: 오차 지도 색 설명) 순으로 가져옴 */
  var box3, box3Img, box3Cap, lastTrigger;
  function zoomCaption(img) {
    var v = (img.getAttribute('data-om-zoom') || '').trim(); if (v) return v;
    var fig = img.closest('figure'), fc = fig && fig.querySelector('figcaption');
    if (fc) return fc.textContent.trim();
    var holder = img.closest('.om-zoom') || img, nx = holder.nextElementSibling;
    return nx && nx.tagName === 'P' ? nx.textContent.trim() : '';
  }
  function openZoom(img) {
    if (!box3) {
      box3 = el('dialog', 'om-lightbox om-ui'); box3.setAttribute('aria-label', T.zoom);
      box3Img = el('img', 'om-lightbox__img'); box3Img.alt = '';
      box3Cap = el('p', 'om-lightbox__cap');
      var x = el('button', 'om-lightbox__close', '×'); x.type = 'button'; x.setAttribute('aria-label', T.close);
      x.addEventListener('click', function () { box3.close(); });
      box3Img.addEventListener('click', function () { box3.close(); });
      box3.addEventListener('click', function (e) { if (e.target === box3) box3.close(); }); // 바깥 누르면 닫힘
      box3.addEventListener('close', function () { if (lastTrigger) lastTrigger.focus({ preventScroll: true }); });
      box3.appendChild(x); box3.appendChild(box3Img); box3.appendChild(box3Cap);
      doc.body.appendChild(box3);
    }
    lastTrigger = img;
    box3Img.src = img.currentSrc || img.src; box3Img.alt = img.alt || '';
    var cap = zoomCaption(img); box3Cap.textContent = cap; box3Cap.hidden = !cap;
    box3.showModal();
  }
  function initZoom() {
    if (typeof HTMLDialogElement !== 'function') return; // 아주 오래된 브라우저 — 그냥 원래 그림
    each('img[data-om-zoom]', function (img) {
      var wrap = el('span', 'om-zoom');
      img.parentNode.insertBefore(wrap, img); wrap.appendChild(img);
      wrap.appendChild(el('span', 'om-zoom__hint om-ui', '⤢ ' + T.zoom));
      img.tabIndex = 0; img.setAttribute('role', 'button'); img.setAttribute('aria-label', (img.alt ? img.alt + ' — ' : '') + T.zoom);
      img.addEventListener('click', function () { openZoom(img); });
      img.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); openZoom(img); } });
    });
  }

  /* ---------- ④ 접기·펼치기 ----------
     <section data-om-collapse>          기본 펼침
     <section data-om-collapse="closed"> 처음부터 접힘(화면만 — 인쇄는 늘 펼침)
     첫 제목(h1~h4, 섹션 바로 아래)이 단추가 되고, 그 뒤 내용이 접힘 */
  function initCollapse() {
    each('[data-om-collapse]', function (sec) {
      var h = sec.querySelector(':scope > h1, :scope > h2, :scope > h3, :scope > h4');
      if (!h) return;
      var body = el('div', 'om-collapse__body'), inner = el('div', 'om-collapse__inner');
      body.id = nextId('cb'); body.appendChild(inner);
      var n = h.nextSibling;
      while (n) { var nx = n.nextSibling; inner.appendChild(n); n = nx; }
      sec.appendChild(body);
      var btn = el('button', 'om-collapse__btn'); btn.type = 'button';
      while (h.firstChild) btn.appendChild(h.firstChild);
      h.appendChild(btn);
      btn.setAttribute('aria-controls', body.id);
      function set(open) {
        sec.classList.toggle('is-collapsed', !open);
        btn.setAttribute('aria-expanded', String(open));
        btn.title = open ? T.collapse : T.expand;
        if ('inert' in inner) inner.inert = !open;
      }
      set(sec.getAttribute('data-om-collapse') !== 'closed');
      btn.addEventListener('click', function () { set(sec.classList.contains('is-collapsed')); });
      sec._omOpen = function () { set(true); };
    });
  }

  /* ---------- ⑥ 복사 단추 ----------
     <b data-om-copy>OMF-…</b>  → 화면 글자 그대로 복사.  data-om-copy="값" 이면 그 값 */
  function copyText(text) {
    function legacy() {
      return new Promise(function (ok, no) {
        var ta = el('textarea'); ta.value = text; ta.setAttribute('readonly', '');
        ta.style.cssText = 'position:fixed;top:0;left:0;opacity:0;';
        doc.body.appendChild(ta); ta.select();
        var done = false; try { done = doc.execCommand('copy'); } catch (e) { done = false; }
        doc.body.removeChild(ta); if (done) ok(); else no();
      });
    }
    if (navigator.clipboard && navigator.clipboard.writeText) return navigator.clipboard.writeText(text).catch(legacy);
    return legacy();
  }
  function selectNode(n) { var r = doc.createRange(); r.selectNodeContents(n); var s = window.getSelection(); s.removeAllRanges(); s.addRange(r); }
  function initCopy() {
    each('[data-om-copy]', function (n) {
      var val = (n.getAttribute('data-om-copy') || n.textContent).trim(); if (!val) return;
      var b = el('button', 'om-copy om-ui', T.copy); b.type = 'button'; b.setAttribute('aria-label', T.copy + ': ' + val);
      var timer;
      b.addEventListener('click', function () {
        copyText(val).then(function () {
          b.textContent = T.copied; b.classList.add('is-done'); announce(T.copied + ': ' + val);
        }, function () {
          selectNode(n); b.textContent = T.copyFail; announce(T.copyFail);
        });
        clearTimeout(timer);
        timer = setTimeout(function () { b.textContent = T.copy; b.classList.remove('is-done'); }, 1800);
      });
      n.insertAdjacentElement('afterend', b);
    });
  }

  /* ---------- 인쇄 직전: 열린 창 닫고 모두 펼침(CSS가 이미 펼치지만 브라우저 차이 대비) ---------- */
  function beforePrint() {
    if (tipEl) hideTip();
    if (box3 && box3.open) box3.close();
    each('[data-om-collapse]', function (sec) { if (sec._omOpen) sec._omOpen(); });
  }
  window.addEventListener('beforeprint', beforePrint);

  function init() {
    initCollapse(); // 먼저 — 다른 요소가 섹션 안에서 옮겨지기 전에 구조를 잡음
    initTips(); initCompare(); initZoom(); initCopy();
  }
  if (doc.readyState === 'loading') doc.addEventListener('DOMContentLoaded', init); else init();
})();
