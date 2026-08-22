import test from 'node:test';
import assert from 'node:assert/strict';

import {
  approvalFromToolCall,
  attachToolApprovals,
} from '../src/features/assistant/approvalState.js';

test('hydrates a persisted approval from server-owned tool call data', () => {
  const approval = approvalFromToolCall({
    id: 'call-1',
    name: 'retry_failed_run_samples',
    status: 'proposed',
    requires_approval: true,
    result: { proposal: { title: 'Chạy lại 2 sample lỗi' } },
  });
  assert.equal(approval.id, 'call-1');
  assert.equal(approval.proposal.title, 'Chạy lại 2 sample lỗi');
  assert.equal(approval.status, 'proposed');
});

test('attaches persisted approvals only to the latest assistant message', () => {
  const messages = [
    { id: 'u1', role: 'user', content: 'retry', created_at: '2026-01-01T00:00:00Z' },
    { id: 'a1', role: 'assistant', content: 'Xác nhận', created_at: '2026-01-01T00:00:02Z' },
    { id: 'a2', role: 'assistant', content: 'Đã xong', created_at: '2026-01-01T00:00:05Z' },
  ];
  const hydrated = attachToolApprovals(messages, [
    {
      id: 'call-1',
      name: 'retry_failed_run_samples',
      status: 'skipped',
      requires_approval: true,
      created_at: '2026-01-01T00:00:01Z',
      result: { proposal: { title: 'Retry' } },
    },
  ]);
  assert.equal(hydrated[0].approvals, undefined);
  assert.equal(hydrated[1].approvals[0].status, 'skipped');
  assert.equal(hydrated[2].approvals, undefined);
});
