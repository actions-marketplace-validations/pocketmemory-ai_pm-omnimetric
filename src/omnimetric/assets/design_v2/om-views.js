
(function () {
  'use strict';
  var d = document, R = d.documentElement, V = ['summary', 'engineer', 'audit'];
  R.classList.add('om-js');
  function q(s, c) { return Array.prototype.slice.call((c || d).querySelectorAll(s)); }
  function set(v, push) {
    if (V.indexOf(v) < 0) v = 'summary';
    R.setAttribute('data-view', v);
    q('.om-views a').forEach(function (a) {
      var on = a.getAttribute('data-view') === v; a.classList.toggle('is-on', on);
      if (on) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
    });
    if (push) { try { history.replaceState(null, '', '?view=' + v + location.hash); } catch (e) { /* file: 등 */ } }
  }
  var m = /[?&]view=(\w+)/.exec(location.search); set(m ? m[1] : 'summary');
  q('.om-views a').forEach(function (a) {
    a.addEventListener('click', function (e) { e.preventDefault(); set(a.getAttribute('data-view'), true); window.scrollTo(0, 0); });
  });
  q('[data-om-print]').forEach(function (b) { b.addEventListener('click', function () { window.print(); }); });
  q('[data-om-signs]').forEach(function (sel) { sel.addEventListener('change', function () {   // 결재란 이름 고르기(담당·검토·승인 / 작성·검토·승인) — 1쪽 결재란과 7. 확인 칸 함께
    var w = sel.value.split('·'); q('[data-om-sign]').forEach(function (x) { var i = +x.getAttribute('data-om-sign'); if (w[i]) x.textContent = w[i]; }); }); });
  var D = {}; try { D = JSON.parse(d.getElementById('om-data').textContent); } catch (e) { D = {}; }
  // 부품 순위: 정렬 · 불합격·주의만
  var tb = d.querySelector('.ptab tbody'), asc = false;
  q('[data-om-sort]').forEach(function (b) {
    b.addEventListener('click', function () {
      if (!tb) return; asc = !asc;
      var rs = q('tr', tb); rs.sort(function (x, y) { var a = +x.getAttribute('data-mm'), c = +y.getAttribute('data-mm'); return asc ? a - c : c - a; });
      rs.forEach(function (r) { tb.appendChild(r); });
    });
  });
  q('[data-om-only]').forEach(function (c) {
    c.addEventListener('change', function () {
      q('.ptab tbody tr').forEach(function (r) { var j = r.getAttribute('data-j'); r.classList.toggle('om-hide', c.checked && j !== 'fail' && j !== 'warn'); });
    });
  });
  // CSV(부품별 값) — 페이지 안 자료로 만듦
  q('[data-om-csv]').forEach(function (b) {
    b.addEventListener('click', function () {
      var rows = [['rank', 'part_id', 'part', 'max_mm', 'max_pct_of_part', 'sample_points', 'status']];
      (D.parts || []).forEach(function (p, i) { rows.push([i + 1, p.id, p.name, p.mm.toFixed(3), p.pct == null ? '' : p.pct.toFixed(3), p.n, p.st]); });
      var csv = '﻿' + rows.map(function (r) { return r.map(function (x) { x = String(x); return /[",\n]/.test(x) ? '"' + x.replace(/"/g, '""') + '"' : x; }).join(','); }).join('\r\n');
      var a = d.createElement('a'); a.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }));
      a.download = 'omnimetric_parts.csv'; d.body.appendChild(a); a.click(); setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 500);
    });
  });
  window.omPartsCSV = function () { return (D.parts || []).length; };
  // 줄 누르기 ↔ 문제 장면 강조
  var scenes = q('figure.scene');
  function clear() { q('tr.is-sel').forEach(function (r) { r.classList.remove('is-sel'); }); scenes.forEach(function (f) { f.classList.remove('is-sel'); }); }
  function pick(rowList, si) {
    clear(); rowList.forEach(function (r) { r.classList.add('is-sel'); });
    if (si != null && scenes[si]) scenes[si].classList.add('is-sel');
  }
  function sceneFor(r) {
    if (r.hasAttribute('data-scene')) return +r.getAttribute('data-scene');
    var id = r.getAttribute('data-rid');
    if (id === 'G1' || id === 'X1') return 0;
    if (id === 'G7') { var f = d.querySelector('.ptab tr[data-j=fail][data-scene]'); return f ? +f.getAttribute('data-scene') : null; }
    return null;
  }
  q('.ptab tbody tr, table.ind tr[data-rid]').forEach(function (r) {
    r.addEventListener('click', function () { if (r.classList.contains('is-sel')) { clear(); return; } pick([r], sceneFor(r)); });
  });
  scenes.forEach(function (f, i) {
    var cap = f.querySelector('figcaption'); if (!cap) return; cap.style.cursor = 'pointer';
    cap.addEventListener('click', function () {
      pick(q('.ptab tr[data-scene="' + i + '"]').concat(i === 0 ? q('table.ind tr[data-rid=G1]') : []), i);
    });
  });
  // 내 공차(참고 표시만 — 판정 칸 글자는 그대로)
  q('[data-om-mytol]').forEach(function (inp) {

    // 12/9 A3: 모델 전체 — 판정 규칙은 엔진 tolerance()와 같음(실측 최대 ≤ 공차면 안, 보장 상한까지 ≤ 공차면 '보장', 사이는 '경계')
    function all(t) {
      var T = D.tol; if (!T || !(t >= 0)) return null;
      var f = function (v) { return v < 0.1 ? v.toFixed(3) : v < 10 ? v.toFixed(2) : v.toFixed(1); };
      var gapOk = T.gap == null || T.gap <= t, ok = T.mx <= t && gapOk, ub = T.ub == null ? null : Math.max(T.mx, T.ub);
      var s = !ok ? (T.mx > t ? T.s.bad : T.s.ok) : ub == null ? T.s.ok : ub <= t ? T.s.ok_c : T.s.border;
      s = s.replace('{mx}', f(T.mx)).replace('{ub}', ub == null ? '' : f(ub));
      if (!gapOk) s += ' · ' + T.s.gap.replace('{g}', f(T.gap));
      var lo = function (q) { return !q || q.length < 4 ? null : t >= Math.max(q[2], q[3]) ? 100 : t >= q[2] ? 99 : t >= q[1] ? 90 : t >= q[0] ? 50 : 0; };   // 한 방향에서 확실히 안에 드는 몫(아래 한계)
      var l0 = lo(T.q[0]), l1 = lo(T.q[1]);
      if (l0 != null && l1 != null) { var w = (l0 + l1) / 2; s += ' · ' + T.s.surf.replace('{w}', w >= 100 ? '100%' : '≥ ' + w + '%'); }   // 엔진 within_pct(두 방향 평균)의 아래 한계
      return { txt: s, ok: ok && (ub == null || ub <= t) };
    }
    var res = inp.closest('.om-ctl') && inp.closest('.om-ctl').querySelector('.om-mytol-res');
    function run() {
      var t = parseFloat(inp.value), n = 0, okN = 0, first = null;
      q('tr[data-mm]').forEach(function (r) {
        var s = r.querySelector('.om-mine'); if (s) s.remove();
        if (!(t >= 0)) return;
        var v = +r.getAttribute('data-mm'), ok = v <= t, c = r.querySelector('td');
        n++; if (ok) okN++; if (!first || (!ok && first.ok)) first = { r: r, ok: ok };
        s = d.createElement('span'); s.className = 'om-mine'; s.textContent = ok ? '○' : '✕';
        s.title = v.toFixed(3) + ' mm ' + (ok ? '≤ ' : '> ') + t + ' mm'; c.appendChild(s);
      });
      var al = all(t);
      if (res) {
        res.textContent = !(t >= 0) ? '' : (al ? al.txt + (n ? ' · ' : '') : '') + (n ? inp.getAttribute('data-res').replace('{n}', n).replace('{ok}', okN).replace('{bad}', n - okN) : (al ? '' : inp.getAttribute('data-none')));
        res.className = 'om-mytol-res' + (t >= 0 && (n || al) ? ((al ? al.ok : true) && okN === n ? ' is-ok' : ' is-bad') : '');
      }
      return first;
    }
    inp.addEventListener('input', run);
    inp.addEventListener('keydown', function (ev) {
      if (ev.key !== 'Enter') return; ev.preventDefault();
      var f = run(); if (f) { f.r.scrollIntoView({ behavior: 'smooth', block: 'center' }); f.r.classList.add('om-flash'); setTimeout(function () { f.r.classList.remove('om-flash'); }, 1600); }
    });
  });
})();
