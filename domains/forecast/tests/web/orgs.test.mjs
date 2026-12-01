import { test } from 'node:test';
import assert from 'node:assert/strict';
import { renderList } from '../../app/js/screens/orgs.js';

const ORGS = [
  { org: 'BOK', name_ko: 'BOK', report: '경제전망보고서' },
  { org: 'KDI', name_ko: 'KDI', report: '경제전망' },
  { org: 'KEIS', name_ko: 'KEIS', report: '고용동향브리프' },
];

// 기관 탭은 BOK 상세로 곧장 가지 않고 목록부터 보여준다(2026-12-01 사용자 결정).
test('기관 목록은 orgs.json 순서대로 모든 기관을 싣고, 데이터 없는 기관도 남긴다', () => {
  const ctx = {
    orgs: ORGS,
    records: [
      { org: 'KDI', published_at: '2026-11-12', target_year: 2026 },
      { org: 'BOK', published_at: '2026-08-28', target_year: 2026 },
    ],
    schedule: [
      { org: 'BOK', date: '2026-11-01' },
      { org: 'BOK', date: '2027-02-26' },
    ],
    today: '2026-12-01',
  };
  const html = renderList(ctx);
  const order = [...html.matchAll(/data-org="(\w+)"/g)].map(m => m[1]);
  assert.deepEqual(order, ['BOK', 'KDI', 'KEIS']);
  assert.ok(html.includes('다음 02.26 예정'));
  assert.equal(html.includes('11.01'), false);
  assert.ok(html.includes('수집된 전망 없음'));
});
