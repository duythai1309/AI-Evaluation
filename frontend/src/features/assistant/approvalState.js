export function approvalFromToolCall(toolCall) {
  if (!toolCall?.requires_approval) return null;
  return {
    id: toolCall.id,
    toolName: toolCall.name,
    status: toolCall.status,
    proposal: toolCall.result?.proposal || {},
    canApprove: Boolean(toolCall.can_approve),
    minimumRole: toolCall.minimum_role || 'Editor',
  };
}

export function attachToolApprovals(messages, toolCalls) {
  const approvals = (toolCalls || []).map(approvalFromToolCall).filter(Boolean);
  if (!approvals.length || !messages?.length) return messages || [];
  const next = messages.map((message) => ({ ...message }));
  approvals.forEach((approval) => {
    const toolCall = (toolCalls || []).find((call) => call.id === approval.id);
    const createdAt = toolCall?.created_at ? new Date(toolCall.created_at).getTime() : null;
    let target = -1;
    if (Number.isFinite(createdAt)) {
      target = next.findIndex((message) => (
        message.role === 'assistant'
        && message.created_at
        && new Date(message.created_at).getTime() >= createdAt
      ));
    }
    if (target < 0) {
      for (let index = next.length - 1; index >= 0; index -= 1) {
        if (next[index].role === 'assistant') {
          target = index;
          break;
        }
      }
    }
    if (target >= 0) {
      next[target] = {
        ...next[target],
        approvals: [...(next[target].approvals || []), approval],
      };
    }
  });
  return next;
}
