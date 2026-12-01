import { dateLabel, esc } from '../data.js';

// 기관 탭의 첫 화면은 기관 목록이다. 예전엔 #/org 가 orgs.json 첫 기관(BOK)
// 상세로 곧장 넘겨서, 기관을 고른 적도 없는데 BOK 가 떴다(2026-12-01 사용자 지적).
// 순서는 orgs.json 그대로 — 화면이 다시 정렬하지 않는다.
// 수집된 전망이 없는 기관도 목록에 남긴다. 빠지면 '그 기관은 안 보나' 로 읽힌다.
export function renderList(ctx) {
  const items = ctx.orgs.map(o => {
    const recs = ctx.records.filter(r => r.org === o.org);
    const latest = recs.length
      ? recs.reduce((a, b) => (b.published_at > a.published_at ? b : a))
      : null;
    const next = ctx.schedule
      .filter(s => s.org === o.org && s.date >= ctx.today)
      .sort((a, b) => a.date.localeCompare(b.date))[0];
    const meta = [
      latest ? `최근 ${dateLabel(latest, ctx.orgs)}` : '수집된 전망 없음',
      next ? `다음 ${next.date.slice(5, 7)}.${next.date.slice(8, 10)} 예정` : '',
    ].filter(Boolean).join(' · ');
    return `
      <button type="button" class="card" data-org="${esc(o.org)}" style="display:flex;align-items:center;gap:10px;text-align:left;width:100%;cursor:pointer;padding:10px 14px;min-height:44px;">
        <div style="display:flex;flex-direction:column;gap:2px;min-width:0;">
          <div style="font-size:14px;font-weight:700;">${esc(o.name_ko)}</div>
          <div style="font-size:12px;color:#667085;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(o.report || '')}</div>
          <div class="num" style="font-size:11px;color:#98a2b3;">${esc(meta)}</div>
        </div>
        <svg style="margin-left:auto;flex:none;" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#98a2b3" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="9 18 15 12 9 6"></polyline></svg>
      </button>`;
  }).join('');
  const exportBtn = `<a href="#/brief" class="card" style="display:flex;align-items:center;justify-content:center;gap:6px;padding:10px 14px;min-height:44px;font-size:14px;font-weight:700;color:#23508f;text-decoration:none;">보고서 추출</a>`;
  return `<div style="display:flex;flex-direction:column;gap:6px;padding:12px 16px;">${exportBtn}${items}</div>`;
}

export function render(el, ctx) {
  el.innerHTML = renderList(ctx);
  el.querySelectorAll('[data-org]').forEach(card => {
    card.addEventListener('click', () => {
      ctx.navigate('#/org/' + encodeURIComponent(card.dataset.org));
    });
  });
}
