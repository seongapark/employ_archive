import { dateLabel, esc } from '../data.js';

// 보고서 추출 — 기관 최대 3개와 기준 연도·표 시작/끝 연도를 고르고, 기관별 최근 보고서 발표일을 확인한 뒤 보낸다.
// 실제 생성·발송은 워커 → GitHub Actions(forecast-brief.yml)가 한다. 1~2분 뒤 메일 도착.
// 비밀번호는 관리자 화면과 같은 것이다(워커 METRICS_TOKEN).
export const ENDPOINT = 'https://employ-archive-metrics.seongapark92.workers.dev/api/report';
export const MAX = 3;
const EMAIL_KEY = 'forecast-brief-email';
const picked = new Set();
const opts = { year: null, start: null, end: null };   // null = 기본값
export const MAX_SPAN = 3;   // 양식 표가 기관마다 3칸이다 (pipeline/brief.py MAX_SPAN)

// 보내는 날 기준 연도 — 10월부터는 다음 해 (pipeline/brief.py target_year 와 같다)
export function defaultYear(today = new Date()) {
  return today.getMonth() >= 9 ? today.getFullYear() + 1 : today.getFullYear();
}

function hasYear(records, latest, year) {
  return records.some(r => r.org === latest.org && r.published_at === latest.published_at
    && r.target_year === year && (r.target_period ?? 'annual') === 'annual');
}

function latestOf(records, org) {
  const recs = records.filter(r => r.org === org);
  return recs.length ? recs.reduce((a, b) => (b.published_at > a.published_at ? b : a)) : null;
}

// 표 시작/끝 연도 고르기 — 고른 기관(없으면 전체)의 최근 보고서가 실제로 전망을 낸 연도만 보인다.
// 고른 값이 목록에 없으면 끝 = 기준 연도(없으면 마지막 연도), 시작 = 끝에서 3개년 안 첫 연도.
export function tableYears(records, orgs, year, start = null, end = null) {
  const set = new Set();
  for (const org of orgs) {
    const latest = latestOf(records, org);
    if (!latest) continue;
    records.forEach(r => {
      if (r.org === org && r.published_at === latest.published_at && r.target_year != null
          && (r.target_period ?? 'annual') === 'annual') set.add(r.target_year);
    });
  }
  const ends = set.size ? [...set].sort((a, b) => a - b) : [year];
  const e = ends.includes(end) ? end : ends.includes(year) ? year : ends.at(-1);
  const starts = ends.filter(y => y <= e && y > e - MAX_SPAN);
  const s = starts.includes(start) ? start : starts[0];
  return { ends, starts, start: s, end: e };
}

export function renderForm(ctx, chosen, email, { year = defaultYear(), start = null, end = null, today = new Date() } = {}) {
  const rows = ctx.orgs.map(o => {
    const latest = latestOf(ctx.records, o.org);
    const on = chosen.has(o.org);
    const disabled = !latest || (!on && chosen.size >= MAX);
    return `
      <label class="card" style="display:flex;align-items:center;gap:10px;padding:10px 14px;min-height:44px;${disabled && !on ? 'opacity:.45;' : ''}">
        <input type="checkbox" data-pick="${esc(o.org)}" ${on ? 'checked' : ''} ${disabled ? 'disabled' : ''} style="width:18px;height:18px;flex:none;">
        <div style="display:flex;flex-direction:column;gap:2px;min-width:0;">
          <div style="font-size:14px;font-weight:700;">${esc(o.name_ko)}</div>
          <div class="num" style="font-size:12px;color:${on ? 'var(--text)' : '#667085'};">${latest ? `최근 보고서 ${esc(dateLabel(latest, ctx.orgs))} · ${esc(latest.report_title)}${hasYear(ctx.records, latest, year) ? '' : ` · <b style="color:#b42318;">${year}년 전망 없음</b>`}` : '수집된 전망 없음'}</div>
        </div>
      </label>`;
  }).join('');
  const y0 = today.getFullYear();
  const years = [...new Set([y0 - 1, y0, y0 + 1, year])].sort();
  const pool = chosen.size ? [...chosen] : ctx.orgs.map(o => o.org);
  const t = tableYears(ctx.records, pool, year, start, end);
  const option = (y, sel) => `<option value="${y}" ${y === sel ? 'selected' : ''}>${y}년</option>`;
  const field = 'flex:1;min-width:30%;display:flex;flex-direction:column;gap:4px;font-size:12px;color:#667085;';
  const input = 'font:inherit;font-size:14px;padding:10px 12px;border:1px solid var(--border);border-radius:8px;background:var(--card);color:var(--text);min-height:44px;';
  return `
    <div style="display:flex;flex-direction:column;gap:6px;padding:12px 16px;">
      <div style="font-size:13px;color:#667085;">보고서에 넣을 기관을 최대 ${MAX}개 고르세요. 기관별 최근 보고서 발표일을 확인한 뒤 보냅니다. (${chosen.size}/${MAX})</div>
      ${rows}
      <div style="display:flex;flex-wrap:wrap;gap:8px;margin-top:8px;">
        <label style="${field}">보고서 기준 연도
          <select id="briefYear" style="${input}">${years.map(y => option(y, year)).join('')}</select></label>
        <label style="${field}">표 시작 연도
          <select id="briefStart" style="${input}">${t.starts.map(y => option(y, t.start)).join('')}</select></label>
        <label style="${field}">표 끝 연도
          <select id="briefEnd" style="${input}">${t.ends.map(y => option(y, t.end)).join('')}</select></label>
      </div>
      <div style="font-size:12px;color:#667085;">표 연도는 고른 기관이 전망을 낸 연도만 보입니다(최대 ${MAX_SPAN}개년).</div>
      <input id="briefEmail" type="email" autocomplete="email" placeholder="받을 메일 주소" value="${esc(email)}" style="${input}margin-top:8px;">
      <input id="briefPw" type="password" autocomplete="current-password" placeholder="관리자 비밀번호" style="${input}">
      <button type="button" id="briefSend" ${chosen.size ? '' : 'disabled'} style="${input}background:#23508f;color:#fff;font-weight:700;border:none;cursor:pointer;${chosen.size ? '' : 'opacity:.5;'}">보고서 추출 · 메일로 받기</button>
      <div id="briefMsg" role="status" style="font-size:13px;min-height:18px;"></div>
    </div>`;
}

export function render(el, ctx, { fetch: f = globalThis.fetch, store = globalThis.localStorage } = {}) {
  const draw = () => {
    const email = el.querySelector('#briefEmail')?.value ?? store?.getItem(EMAIL_KEY) ?? '';
    const pw = el.querySelector('#briefPw')?.value ?? '';
    el.innerHTML = renderForm(ctx, picked, email, { ...opts, year: opts.year ?? defaultYear() });
    el.querySelector('#briefPw').value = pw;
    el.querySelectorAll('[data-pick]').forEach(cb => cb.addEventListener('change', () => {
      cb.checked ? picked.add(cb.dataset.pick) : picked.delete(cb.dataset.pick);
      draw();
    }));
    el.querySelector('#briefSend').addEventListener('click', send);
    el.querySelector('#briefYear').addEventListener('change', e => { opts.year = Number(e.target.value); draw(); });
    el.querySelector('#briefStart').addEventListener('change', e => { opts.start = Number(e.target.value); draw(); });
    el.querySelector('#briefEnd').addEventListener('change', e => { opts.end = Number(e.target.value); draw(); });
  };

  async function send() {
    const msg = el.querySelector('#briefMsg');
    const email = el.querySelector('#briefEmail').value.trim();
    const pw = el.querySelector('#briefPw').value;
    if (!email || !pw) { msg.textContent = '메일 주소와 비밀번호를 넣어 주세요.'; return; }
    const orgs = ctx.orgs.map(o => o.org).filter(o => picked.has(o));   // orgs.json 순서 = 표 열 순서
    const year = opts.year ?? defaultYear();
    const { start, end } = tableYears(ctx.records, orgs, year, opts.start, opts.end);   // 화면에 보인 값 그대로
    msg.textContent = '보내는 중…';
    try {
      const r = await f(ENDPOINT, {
        method: 'POST', headers: { 'content-type': 'application/json', authorization: `Bearer ${pw}` },
        body: JSON.stringify({ orgs, email, year, start, end }) });
      if (r.status === 401) { msg.textContent = '비밀번호가 맞지 않습니다.'; return; }
      if (!r.ok) { msg.textContent = `요청이 거절됐습니다 (${r.status}).`; return; }
      store?.setItem(EMAIL_KEY, email);
      msg.textContent = `요청했습니다. 1~2분 뒤 ${email} 로 도착합니다.`;
    } catch {
      msg.textContent = '네트워크 오류로 보내지 못했습니다.';
    }
  }

  draw();
}
