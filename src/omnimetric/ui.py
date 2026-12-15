"""메인 리포트(report.py, 형상·정보 보존)와 같은 디자인 토큰(om_tokens.css)·같은 첫 장 순서: 판정 한 줄(이유) → 항목 카드 → 확인할 곳 → 표.
report.py 는 건드리지 않는다(메인 리포트 바이트 그대로)."""
import html
from .report import tokens_css

e = lambda s: html.escape(str(s))
JC = {'합격': 'pass', '검토': 'warn', '불합격': 'fail'}

CSS = """
body{font-family:var(--om-font);font-size:var(--om-fs-base);line-height:var(--om-lh);margin:0;background:var(--om-bg);color:var(--om-text);word-break:keep-all;-webkit-print-color-adjust:exact;print-color-adjust:exact}
main{padding:var(--om-s5) var(--om-s6) var(--om-s6);max-width:1080px;margin:0 auto}
section{background:var(--om-surface);border:1px solid var(--om-line);border-radius:var(--om-r3);padding:var(--om-s5);margin-bottom:var(--om-s4)}
h3{font-size:var(--om-fs-md);margin:0 0 var(--om-s3);letter-spacing:-.01em}
table{border-collapse:collapse;width:100%;font-size:var(--om-fs-sm)}td,th{border-bottom:1px solid var(--om-line);padding:7px 8px;text-align:left;vertical-align:top}
th{color:var(--om-text-2);font-weight:600;font-size:var(--om-fs-xs);border-bottom:2px solid var(--om-navy);white-space:nowrap}
.num{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}
.s{color:var(--om-text-3);font-size:var(--om-fs-xs)}
.om-cover{background:var(--om-surface);padding:18px 32px 6px;border-bottom:1px solid var(--om-line)}.om-cover>div{max-width:1016px;margin:0 auto}
.p1{border-top:3px solid var(--om-navy)}
.vline{display:flex;align-items:baseline;gap:12px;font-size:var(--om-fs-md);margin:2px 0 var(--om-s4);padding:12px 14px;border-radius:var(--om-r2);background:var(--om-sunken)}
.vword{font-size:var(--om-fs-xl);line-height:1;font-weight:800;letter-spacing:-.02em;white-space:nowrap}.vreason{color:var(--om-text-2)}
.v-pass{background:var(--om-pass-bg)}.v-pass .vword{color:var(--om-pass)}.v-warn{background:var(--om-warn-bg)}.v-warn .vword{color:var(--om-warn)}.v-fail{background:var(--om-fail-bg)}.v-fail .vword{color:var(--om-fail)}
.cards{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}
.card{border:1px solid var(--om-line);border-left:4px solid var(--om-ref);border-radius:var(--om-r2);padding:10px 12px;background:var(--om-surface)}
.card.c-pass{border-left-color:var(--om-pass)}.card.c-warn{border-left-color:var(--om-warn);background:var(--om-warn-bg)}.card.c-fail{border-left-color:var(--om-fail);background:var(--om-fail-bg)}
.card .ct{display:flex;justify-content:space-between;align-items:center;gap:8px;font-weight:700;font-size:var(--om-fs-sm)}
.card .cv{font-size:var(--om-fs-lg);font-weight:800;font-variant-numeric:tabular-nums;margin:4px 0 2px;letter-spacing:-.01em}
.card .cd{color:var(--om-text-2);font-size:var(--om-fs-xs);line-height:1.45}
.todo{margin:var(--om-s4) 0 0;padding:0;list-style:none}.todo li{display:grid;grid-template-columns:5.5em minmax(8em,30%) 1fr;gap:12px;align-items:baseline;padding:9px 0;border-bottom:1px solid var(--om-line)}.todo li .om-j{justify-self:start}
.todo li:last-child{border-bottom:none}.todo b.where{font-weight:600;overflow-wrap:anywhere}
tr.j-warn td{background:var(--om-warn-bg)}tr.j-fail td{background:var(--om-fail-bg)}
.two{display:grid;grid-template-columns:minmax(0,5fr) minmax(0,6fr);gap:var(--om-s4);align-items:start}
.pic{width:100%;border:1px solid var(--om-line);border-radius:var(--om-r2);background:#fff}
.dot{display:inline-block;width:10px;height:10px;border-radius:50%;background:#F5B83D;margin-right:4px;vertical-align:-1px}
ul.notes{margin:0;padding-left:18px;color:var(--om-text-2);font-size:var(--om-fs-sm)}ul.notes li{margin:4px 0}
details summary{cursor:pointer;color:var(--om-accent);font-weight:600;font-size:var(--om-fs-sm)}
.todo li span{color:var(--om-text)}
.tw{overflow-x:auto;-webkit-overflow-scrolling:touch}
@media (max-width:480px){.cards{grid-template-columns:1fr}.om-top{flex-direction:column;gap:6px}.om-meta{text-align:left}}
@media (max-width:760px){section{overflow-x:auto}.todo li{grid-template-columns:5.5em 1fr}.todo li span{grid-column:2}main{padding:var(--om-s4)}.cards{grid-template-columns:1fr 1fr}.two{grid-template-columns:1fr}}
@media (min-width:1600px){main{max-width:1280px}.om-cover>div{max-width:1216px}}
@media print{@page{size:A4;margin:12mm}.pgbrk{page-break-after:always}body{background:#fff}main{padding:0;max-width:none}.om-cover{padding:0 0 4px;border:none}
 section{border:none;padding:6px 0;margin-bottom:8px}.p1{border-top:none}tr,.card,figure,.todo li{break-inside:avoid}details>*{display:block}}
"""


                                                                
COVER = (".om-wm{font-size:24px}.om-wm svg{width:26px;height:26px}.om-by{font-size:12px}.om-title{font-size:20px;margin-top:4px}.om-sub{font-size:13px}"
         ".om-work{font-size:13px}.om-meta{font-size:12px;line-height:1.5}.om-chk{font-size:12px}.om-foot{font-size:12px;margin-top:var(--om-s4)}")


                                                                                                    
IX_CSS = """
.card[data-cat]{cursor:pointer;transition:transform var(--om-dur) var(--om-ease),box-shadow var(--om-dur) var(--om-ease),opacity var(--om-dur)}
.card[data-cat]:hover{transform:translateY(-2px);box-shadow:var(--om-shadow)}.card.on{outline:2px solid var(--om-accent);outline-offset:1px}
.cards.filtering .card:not(.on){opacity:.45}
.fbar{display:none;align-items:center;gap:10px;margin:var(--om-s3) 0 0;font-size:var(--om-fs-sm);color:var(--om-text-2)}.fbar.show{display:flex}
.btn{font:inherit;font-size:var(--om-fs-sm);border:1px solid var(--om-line-strong);background:var(--om-surface);color:var(--om-accent);border-radius:var(--om-r1);padding:4px 10px;cursor:pointer}
.btn:hover{background:var(--om-accent-soft)}
.todo li[data-go]{cursor:pointer;transition:background var(--om-dur)}.todo li[data-go]:hover{background:var(--om-accent-soft)}.todo li.hide{display:none}
tr.flash td{animation:flash 1.6s var(--om-ease)}@keyframes flash{0%,30%{background:var(--om-accent-soft)}}
tr.sel td{background:var(--om-accent-soft)!important}tr[data-id]{cursor:pointer}
table.sortable th{cursor:pointer;user-select:none}table.sortable th::after{content:' ↕';color:var(--om-line-strong);font-weight:400}
table.sortable th.asc::after{content:' ↑';color:var(--om-accent)}table.sortable th.desc::after{content:' ↓';color:var(--om-accent)}
.picwrap{position:relative;display:block}.pwc{display:flex;justify-content:center}.pwc .picwrap{display:inline-block;max-width:100%}.mk{position:absolute;transform:translate(-50%,-50%);width:26px;height:26px;border-radius:50%;border:2px solid #fff;background:var(--om-navy);color:#fff;
 font:700 11px/22px var(--om-font);text-align:center;cursor:pointer;box-shadow:0 1px 3px rgba(0,0,0,.35);transition:transform var(--om-dur) var(--om-ease);padding:0}
.mk.warn{background:#E8A21F;color:#1a1300}.mk.fail{background:#C0392B}.mk-s{width:22px;height:22px;font-size:11px;line-height:18px}.mk-dot{width:13px;height:13px;border-width:2px}.mk-dot:hover,.mk-dot.sel{transform:translate(-50%,-50%) scale(1.6)}.mk:hover,.mk.sel{transform:translate(-50%,-50%) scale(1.3);z-index:2}.mk.sel{box-shadow:0 0 0 4px rgba(61,82,201,.35)}
.mk .tip{display:none;position:absolute;left:50%;bottom:130%;transform:translateX(-50%);white-space:nowrap;background:var(--om-text);color:#fff;font-weight:500;font-size:12px;line-height:1.4;
 padding:6px 9px;border-radius:var(--om-r1);text-align:left;pointer-events:none}.mk:hover .tip,.mk:focus .tip{display:block}
details.fold>summary{list-style:none;display:flex;justify-content:space-between;align-items:center;cursor:pointer}details.fold>summary::-webkit-details-marker{display:none}
details.fold>summary h3{margin:0}details.fold>summary::after{content:'펼치기 ▾';color:var(--om-accent);font-size:var(--om-fs-sm);font-weight:600}
html[lang=en] details.fold>summary::after{content:'Show ▾'}details.fold[open]>summary::after{content:'접기 ▴'}html[lang=en] details.fold[open]>summary::after{content:'Hide ▴'}details.fold[open]>summary{margin-bottom:var(--om-s3)}
@media (prefers-reduced-motion:no-preference){main>section{animation:up .5s var(--om-ease) both}main>section:nth-of-type(2){animation-delay:.06s}main>section:nth-of-type(3){animation-delay:.12s}
 main>section:nth-of-type(n+4){animation-delay:.18s}.vword{animation:pop .45s var(--om-ease) .15s both}.card{animation:up .45s var(--om-ease) both}
 .card:nth-child(2){animation-delay:.04s}.card:nth-child(3){animation-delay:.08s}.card:nth-child(4){animation-delay:.12s}.card:nth-child(n+5){animation-delay:.16s}}
@keyframes up{from{opacity:0;transform:translateY(8px)}}@keyframes pop{from{opacity:0;transform:scale(.85)}}
@media print{.fbar,.btn,table.sortable th::after,details.fold>summary::after{display:none!important}.mk .tip{display:none!important}main>section,.card,.vword{animation:none!important}}
"""
IX_JS = r"""<script>(function(){
var $=function(s,r){return Array.prototype.slice.call((r||document).querySelectorAll(s))};
var cards=document.querySelector('.cards'),bar=document.querySelector('.fbar');
function filt(c){$('.card[data-cat]').forEach(function(x){x.classList.toggle('on',x.dataset.cat===c)});if(cards)cards.classList.toggle('filtering',!!c);
 $('.todo li').forEach(function(li){li.classList.toggle('hide',!!c&&li.dataset.cat!==c)});
 if(bar){bar.classList.toggle('show',!!c);var o=bar.querySelector('.n');if(o)o.textContent=$('.todo li:not(.hide)').length}}
$('.card[data-cat]').forEach(function(x){x.tabIndex=0;var f=function(){filt(x.classList.contains('on')?null:x.dataset.cat)};x.onclick=f;x.onkeydown=function(ev){if(ev.key==='Enter')f()}});
$('.fbar .btn').forEach(function(b){b.onclick=function(){filt(null)}});
function sel(id,scroll){$('tr.sel').forEach(function(t){t.classList.remove('sel')});$('.mk.sel').forEach(function(m){m.classList.remove('sel')});if(!id)return;
 var r=document.getElementById(id);if(r){var d=r.closest('details');if(d)d.open=true;r.classList.add('sel');
  if(scroll){r.scrollIntoView({behavior:'smooth',block:'center'});r.classList.remove('flash');void r.offsetWidth;r.classList.add('flash')}}
 $('.mk[data-id="'+id+'"]').forEach(function(m){m.classList.add('sel')})}
$('.todo li[data-go]').forEach(function(li){li.tabIndex=0;li.onclick=function(){sel(li.dataset.go,true)};li.onkeydown=function(ev){if(ev.key==='Enter')sel(li.dataset.go,true)}});
$('.mk').forEach(function(m){m.onclick=function(){sel(m.dataset.id,true)}});
$('tr[data-id]').forEach(function(r){r.onclick=function(){var on=r.classList.contains('sel');sel(on?null:r.id,false)}});
$('table.sortable').forEach(function(t){var hs=$('tr:first-child th',t);hs.forEach(function(h,i){h.onclick=function(){var asc=!h.classList.contains('asc');
 hs.forEach(function(x){x.classList.remove('asc','desc')});h.classList.add(asc?'asc':'desc');
 var rows=$('tr',t).slice(1),key=function(r){var c=r.children[i];var v=(c&&(c.dataset.v||c.textContent)||'').trim();var n=parseFloat(v.replace(/[,%°\s]/g,'').replace(/^[^-\d.]+/,''));return isNaN(n)?v.toLowerCase():n};
 rows.sort(function(a,b){var x=key(a),y=key(b);var q=(typeof x===typeof y)?(x<y?-1:x>y?1:0):(typeof x==='number'?-1:1);return asc?q:-q});
 rows.forEach(function(r){r.parentNode.appendChild(r)})}})});
window.addEventListener('beforeprint',function(){$('details').forEach(function(d){d.dataset.was=d.open?'1':'0';d.open=true})});
window.addEventListener('afterprint',function(){$('details').forEach(function(d){if(d.dataset.was==='0')d.open=false})});
})();</script>"""


def style(brand_css):
    return f"<style>{tokens_css()}{CSS}{IX_CSS}{brand_css}{COVER}</style>"


def kinds(items):
    """확인할 곳을 todo() 처럼 묶었을 때 (꼭 고칠 것 줄 수, 확인 줄 수) — 맨 위 판정 문장 숫자가 목록 줄 수와 같게"""
    keys = {(it[0], it[1], it[3]) for it in items}
    return sum(k[0] == 'fail' for k in keys), sum(k[0] != 'fail' for k in keys)


def ray_picture(T, C, d, xv, yv, c0, sc, size):
    """삼각형 T(n,3,3)·색 C(n,3)을 평행 투영 CPU 광선(open3d)으로 빠짐없이 그림 — 메인 리포트 render._ray_img 와 같은 방식, 늘 같은 결과.
    d = 보는 사람 쪽 방향, xv·yv = 화면 오른쪽·위, c0 = 화면 가운데 점, sc = 픽셀/길이."""
    import numpy as np, open3d as o3d
    from PIL import Image
    allv = T.reshape(-1, 3); sc_ = o3d.t.geometry.RaycastingScene()
    sc_.add_triangles(o3d.core.Tensor(allv.astype(np.float32)), o3d.core.Tensor(np.arange(len(allv), dtype=np.uint32).reshape(-1, 3)))
    gx, gy = np.meshgrid((np.arange(size[0]) + 0.5 - size[0] / 2) / sc, -(np.arange(size[1]) + 0.5 - size[1] / 2) / sc)
    R_ = float(np.linalg.norm(allv.max(0) - allv.min(0))) or 1.0
    O = c0 + d * R_ * 2 + gx[..., None] * xv + gy[..., None] * yv
    h = sc_.cast_rays(o3d.core.Tensor(np.concatenate([O, np.broadcast_to(-d, O.shape)], -1).reshape(-1, 6).astype(np.float32)))
    hit = np.isfinite(h['t_hit'].numpy()); pid = h['primitive_ids'].numpy().astype(np.int64); nrm = h['primitive_normals'].numpy()
    L1 = d * 0.6 + yv * 0.5 + xv * 0.3; L1 = L1 / np.linalg.norm(L1)
    shade = 0.35 + 0.65 * np.abs(nrm @ L1)
    rgb = np.full((len(hit), 3), 255.0); rgb[hit] = C[pid[hit]] * shade[hit, None] + (255 - C[pid[hit]]) * 0.08
    return Image.fromarray(np.clip(rgb, 0, 255).reshape(size[1], size[0], 3).astype(np.uint8))


def script():
    return IX_JS


def chip(kind, text):
    return f"<b class='om-j om-j--{kind}'>{e(text)}</b>"


def verdict_line(kind, word, reason):
    return f"<div id=verdict-line class='vline v-{kind}'><b class=vword>{e(word)}</b><span class=vreason>{e(reason)}</span></div>"


def card(kind, chip_text, title, value, desc, cat=None):
    dc = f" data-cat='{e(cat)}'" if cat else ''
    return (f"<div class='card c-{kind}'{dc}><div class=ct><span>{e(title)}</span>{chip(kind, chip_text)}</div>"
            f"<div class=cv>{e(value)}</div><div class=cd>{e(desc)}</div></div>")


def fbar(label, reset):
    """카드를 눌러 걸렀을 때 보이는 줄: '이 항목만 보는 중 n곳 [전체 보기]'"""
    return f"<div class=fbar><span>{e(label)} <b class=n></b></span><button class=btn type=button>{e(reset)}</button></div>"


def todo(items, none_text, more_fmt=' 외 {n}곳'):
    """items = [(kind, chip_text, where, text[, cat[, row_id]])] — 확인할 곳(꼭 고칠 것 먼저). 같은 말은 한 줄로 묶고 6곳 넘으면 '외 n곳'.
    cat = 위 카드 이름(카드를 누르면 그 줄만), row_id = 누르면 이동할 표 줄."""
    if not items: return f"<p class=s>{e(none_text)}</p>"
    order = {'fail': 0, 'warn': 1, 'ref': 2}
    merged, meta = {}, {}
    for it in items:
        key = tuple(it[i] for i in (0, 1, 3)); merged.setdefault(key, []).append(it[2])
        meta.setdefault(key, (it[4] if len(it) > 4 else None, it[5] if len(it) > 5 else None))
    more = lambda ws: ' · '.join(ws[:6]) + (more_fmt.format(n=len(ws) - 6) if len(ws) > 6 else '')
    rows = sorted(((k, c, more(list(dict.fromkeys(ws))), t) + meta[(k, c, t)] for (k, c, t), ws in merged.items()), key=lambda x: order.get(x[0], 3))
    out = []
    for k, c, w, t, cat, go in rows:
        attr = (f" data-cat='{e(cat)}'" if cat else '') + (f" data-go='{e(go)}'" if go else '')
        out.append(f"<li{attr}>{chip(k, c)}<b class=where>{e(w)}</b><span>{e(t)}</span></li>")
    return '<ul class=todo>' + ''.join(out) + '</ul>'
