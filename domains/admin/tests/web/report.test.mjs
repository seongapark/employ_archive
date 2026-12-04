import { test } from 'node:test';
import assert from 'node:assert/strict';
import worker from '../../worker/src/index.mjs';

const ORIGIN = 'https://seongapark.github.io';
const 요청 = (body, token = 'secret') => new Request('https://m.workers.dev/api/report', {
  method: 'POST', headers: { authorization: `Bearer ${token}`, origin: ORIGIN }, body: JSON.stringify(body) });

function 환경(status = 204) {
  const calls = [];
  const env = { ALLOWED_ORIGIN: ORIGIN, METRICS_TOKEN: 'secret', GH_DISPATCH_TOKEN: 'gh', REPORT_KEY: btoa('k'.repeat(32)),
    __fetch: async (url, init) => { calls.push({ url, init }); return new Response(null, { status }); } };
  return { env, calls };
}

test('비밀번호가 틀리면 GitHub 을 부르지 않는다', async () => {
  const { env, calls } = 환경();
  const r = await worker.fetch(요청({ orgs: ['BOK'], email: 'a@b.kr' }, 'nope'), env);
  assert.equal(r.status, 401);
  assert.equal(calls.length, 0);
});

test('기관 4개·모르는 기관·이상한 메일은 거절한다', async () => {
  const { env, calls } = 환경();
  for (const body of [{ orgs: ['BOK', 'KDI', 'KLI', 'IMF'], email: 'a@b.kr' },
                      { orgs: ['XXX'], email: 'a@b.kr' },
                      { orgs: ['BOK'], email: 'a@b.kr, c@d.kr' }]) {
    assert.equal((await worker.fetch(요청(body), env)).status, 400);
  }
  assert.equal(calls.length, 0);
});

test('정상 요청은 forecast-brief 워크플로를 기관·메일과 함께 부른다', async () => {
  const { env, calls } = 환경();
  const r = await worker.fetch(요청({ orgs: ['BOK', 'KDI'], email: 'a@korea.kr' }), env);
  assert.equal(r.status, 200);
  assert.match(calls[0].url, /workflows\/forecast-brief\.yml\/dispatches$/);
  const inputs = JSON.parse(calls[0].init.body).inputs;
  assert.equal(inputs.orgs, 'BOK,KDI');
  assert.equal(JSON.stringify(inputs).includes('korea.kr'), false);   // 주소는 봉인돼야 한다
});

test('GitHub 이 거절하면 502', async () => {
  const { env } = 환경(422);
  assert.equal((await worker.fetch(요청({ orgs: ['BOK'], email: 'a@b.kr' }), env)).status, 502);
});

test('기준 연도·표 시작/끝 연도를 넘기고, 안 고르면 빈 문자열', async () => {
  const { env, calls } = 환경();
  await worker.fetch(요청({ orgs: ['BOK'], email: 'a@b.kr', year: 2026, start: 2025, end: 2026 }), env);
  await worker.fetch(요청({ orgs: ['BOK'], email: 'a@b.kr' }), env);
  const [a, b] = calls.map(c => JSON.parse(c.init.body).inputs);
  assert.equal(a.year, '2026'); assert.equal(a.start, '2025'); assert.equal(a.end, '2026');
  assert.equal(b.year, ''); assert.equal(b.start, ''); assert.equal(b.end, '');
});

test('연도가 범위 밖이거나 표 연도가 뒤집히거나 3개년을 넘으면 400', async () => {
  const { env, calls } = 환경();
  for (const extra of [{ year: 1999 }, { year: '2027년' }, { end: 2041 }, { start: 2027, end: 2026 }, { start: 2024, end: 2027 }])
    assert.equal((await worker.fetch(요청({ orgs: ['BOK'], email: 'a@b.kr', ...extra }), env)).status, 400);
  assert.equal(calls.length, 0);
});
