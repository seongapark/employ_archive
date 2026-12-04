import { test } from 'node:test';
import assert from 'node:assert/strict';
import { renderForm, MAX, defaultYear, tableYears } from '../../app/js/screens/brief.js';

const ctx = {
  orgs: [{ org: 'BOK', name_ko: 'BOK' }, { org: 'KDI', name_ko: 'KDI' }, { org: 'KLI', name_ko: 'KLI' },
         { org: 'IMF', name_ko: 'IMF' }, { org: 'KEIS', name_ko: 'KEIS' }],
  records: ['BOK', 'KDI', 'KLI', 'IMF'].map(org => ({ org, published_at: '2026-11-26', report_title: `${org} 보고서` })),
};

test('세 개를 고르면 나머지는 막고, 발표일을 보여준다', () => {
  const html = renderForm(ctx, new Set(['BOK', 'KDI', 'KLI']), '');
  assert.equal(MAX, 3);
  assert.match(html, /data-pick="IMF"[^>]*disabled/);
  assert.doesNotMatch(html, /data-pick="BOK"[^>]*disabled/);
  assert.match(html, /최근 보고서 .*BOK 보고서/);
});

test('수치 없는 기관은 고를 수 없고, 아무것도 안 고르면 보내기가 꺼진다', () => {
  const html = renderForm(ctx, new Set(), 'a@b.kr');
  assert.match(html, /data-pick="KEIS"[^>]*disabled/);
  assert.match(html, /id="briefSend" disabled/);
  assert.match(html, /value="a@b.kr"/);
});

test('기준 연도는 10월부터 다음 해, 고른 연도 전망이 없는 기관에 표시', () => {
  assert.equal(defaultYear(new Date(2026, 8, 30)), 2026);
  assert.equal(defaultYear(new Date(2026, 9, 1)), 2027);
  const c = { ...ctx, records: [{ org: 'BOK', published_at: '2026-11-26', report_title: 'b', target_year: 2027 }] };
  const html = renderForm(c, new Set(), '', { year: 2027, today: new Date(2026, 11, 4) });
  assert.match(html, /id="briefYear"[\s\S]*?<option value="2027" selected>2027년/);
  assert.doesNotMatch(html, /BOK<\/div>[\s\S]*?2027년 전망 없음[\s\S]*?KDI/);
  assert.match(renderForm(c, new Set(), '', { year: 2026, today: new Date(2026, 11, 4) }), /2026년 전망 없음/);
});

test('표 시작/끝 연도는 고른 기관 최근 보고서가 전망을 낸 연도만, 최대 3개년', () => {
  const r = (org, pub, y, period) => ({ org, published_at: pub, report_title: 't', target_year: y, target_period: period });
  const records = [r('BOK', '2026-11-26', 2025), r('BOK', '2026-11-26', 2026), r('BOK', '2026-11-26', 2027),
                   r('BOK', '2026-08-27', 2024),                       // 지난 회차는 안 센다
                   r('BOK', '2026-11-26', 2028, 'h1'),                 // 반기도 안 센다
                   r('IMF', '2026-10-13', 2030), r('IMF', '2026-10-13', 2027)];
  assert.deepEqual(tableYears(records, ['BOK'], 2027), { ends: [2025, 2026, 2027], starts: [2025, 2026, 2027], start: 2025, end: 2027 });
  assert.deepEqual(tableYears(records, ['BOK', 'IMF'], 2027, null, 2030).starts, [2030]);   // 3개년 안에 다른 연도 없으면 끝 연도만
  const t = tableYears(records, ['BOK', 'IMF'], 2027, 2026, 2026);
  assert.deepEqual([t.ends, t.start, t.end], [[2025, 2026, 2027, 2030], 2026, 2026]);
  assert.equal(tableYears(records, ['BOK'], 2027, 2020, 2027).start, 2025);          // 목록에 없는 시작은 첫 연도로
  const html = renderForm({ orgs: [{ org: 'BOK', name_ko: 'BOK' }], records }, new Set(['BOK']), '', { year: 2027, start: 2026 });
  assert.match(html, /id="briefStart"[\s\S]*?<option value="2026" selected>/);
  assert.match(html, /id="briefEnd"[\s\S]*?<option value="2027" selected>[\s\S]*?<\/select>/);
});
