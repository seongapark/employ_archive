import { test } from 'node:test';
import assert from 'node:assert/strict';
import { renderForm, MAX } from '../../app/js/screens/brief.js';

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
