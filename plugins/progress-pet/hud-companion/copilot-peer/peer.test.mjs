import assert from 'node:assert/strict';
import { test } from 'node:test';
import { includedAllowance, runPeer } from './peer.mjs';

const quota = {
  planTier: 'free', isFreeUser: true, premiumRequestsBillable: false,
  snapshots: { premium_interactions: { hasQuota: true, remainingPercentage: 60,
    overageAllowedWithExhaustedQuota: false, usageAllowedWithExhaustedQuota: false } },
};
const args = { project: 'example', account: 'example', message: 'plane:example' };

function fixture({ reading = quota, login = 'example', failure } = {}) {
  const actions = [];
  const deps = {
    configDirectory: '/fixture',
    mailbox: ({ action }) => { actions.push(action); return { text: 'What is 6 times 7?' }; },
    client: {
      getAuthStatus: async () => ({ login, isAuthenticated: true }),
      createSession: async (options) => {
        assert.deepEqual(options.tools.availableTools, []);
        return {
          rpc: { quota: { refresh: async () => reading } },
          sendAndWait: async () => {
            actions.push('send');
            if (failure) throw failure;
            return { data: { content: '42' } };
          },
          disconnect: async () => {},
        };
      },
    },
  };
  return { actions, deps };
}

test('confirmed allowance and account route one reply', async () => {
  const { actions, deps } = fixture();
  await runPeer({ ...args, action: 'reply' }, deps);
  assert.deepEqual(actions, ['claim', 'send', 'reply']);
});

test('account mismatch and possible overage never claim or send', async () => {
  const wrong = fixture({ login: 'different' });
  await assert.rejects(runPeer({ ...args, action: 'reply' }, wrong.deps), /login/);
  assert.deepEqual(wrong.actions, []);
  const paid = fixture({ reading: { ...quota, premiumRequestsBillable: true } });
  assert.equal((await runPeer({ ...args, action: 'reply' }, paid.deps)).status, 'billing-unconfirmed');
  assert.deepEqual(paid.actions, []);
  assert.equal(includedAllowance({}).status, 'billing-unconfirmed');
});

test('typed terminal quota is recorded and ambiguous failure is held', async () => {
  const exact = fixture({ failure: { data: { errorType: 'quota', errorCode: 'quota_exceeded', completionEventId: 'terminal' } } });
  await runPeer({ ...args, action: 'reply' }, exact.deps);
  assert.deepEqual(exact.actions, ['claim', 'send', 'quota-stop']);
  const ambiguous = fixture({ failure: new Error('429: quota') });
  await assert.rejects(runPeer({ ...args, action: 'reply' }, ambiguous.deps), /held/);
  assert.deepEqual(ambiguous.actions, ['claim', 'send']);
});
