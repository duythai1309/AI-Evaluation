import { useEffect, useRef, useState } from 'react';
import { Icon, PlusIcon, TrashIcon } from '../../components/Icons.jsx';
import { parseTabularFile } from '../../utils/parseTabularFile.js';
import { SUGGESTIONS } from './assistantContext.js';
import AssistantModelSelect from './AssistantModelSelect.jsx';
import { useAssistant } from './AssistantProvider.jsx';
import MessageContent from './MessageContent.jsx';
import {
  clampFrame,
  defaultFrame,
  moveFrame,
  resizeFrame,
} from './floatingFrame.js';

const FRAME_STORAGE_KEY = 'eval-platform:assistant-frame';

const viewport = () => ({ width: window.innerWidth, height: window.innerHeight });

function initialFrame() {
  const fallback = clampFrame({ ...defaultFrame(viewport()), x: window.innerWidth - 380, y: 24, width: 364, height: window.innerHeight - 40 }, viewport());
  try {
    const saved = JSON.parse(localStorage.getItem(FRAME_STORAGE_KEY));
    return saved ? clampFrame(saved, viewport()) : fallback;
  } catch {
    return fallback;
  }
}

const HistoryIcon = () => (
  <Icon size={16}>
    <path d="M3 12a9 9 0 1 0 3-6.7L3 8" />
    <path d="M3 3v5h5" />
    <path d="M12 7v5l3 2" />
  </Icon>
);

const CloseIcon = () => (
  <Icon size={18}>
    <path d="m18 6-12 12" />
    <path d="m6 6 12 12" />
  </Icon>
);

const SendIcon = () => (
  <Icon size={17}>
    <path d="m22 2-7 20-4-9-9-4Z" />
    <path d="M22 2 11 13" />
  </Icon>
);

function Welcome({ page, onSend }) {
  const suggestions = SUGGESTIONS[page] || SUGGESTIONS.overview;
  return (
    <div className="assistant-welcome">
      <div className="assistant-mark" aria-hidden="true">
        <svg width="50" height="36" viewBox="0 0 50 36" fill="none">
          <defs>
            <linearGradient id="assistant-mark-gradient" x1="0" y1="0" x2="0" y2="36" gradientUnits="userSpaceOnUse">
              <stop stopColor="var(--error)" />
              <stop offset="0.45" stopColor="var(--warning)" />
              <stop offset="0.7" stopColor="var(--primary)" />
            </linearGradient>
          </defs>
          <path d="M12 3h26a10 10 0 0 1 10 10v6a10 10 0 0 1-10 10H13L2 35V13A10 10 0 0 1 12 3Z" stroke="url(#assistant-mark-gradient)" strokeWidth="2" strokeLinejoin="round" />
          <circle cx="15" cy="15" r="2" fill="var(--error)" />
          <circle cx="25" cy="15" r="2" fill="var(--warning)" />
          <circle cx="35" cy="15" r="2" fill="var(--primary)" />
        </svg>
      </div>
      <h2>Tôi có thể giúp gì?</h2>
      <p>
        Hỏi cách dùng một feature hoặc hỏi về màn hình hiện tại. Hành động có
        ảnh hưởng dữ liệu hoặc chi phí luôn cần bạn xác nhận.
      </p>
      <div className="assistant-suggestions">
        {suggestions.map((suggestion) => (
          <button className="outline-button" key={suggestion} type="button" onClick={() => onSend(suggestion)}>
            {suggestion}
          </button>
        ))}
      </div>
    </div>
  );
}

function ToolApproval({ approval, onDecision }) {
  const proposal = approval.proposal || {};
  const warnings = Array.isArray(proposal.warnings) ? proposal.warnings : [];
  const heuristicRules = Object.entries(proposal.heuristic_rules || {});
  const batchItems = Array.isArray(proposal.batch_items) ? proposal.batch_items : [];
  const pending = approval.status === 'proposed';
  const stateLabel = {
    running: 'Đang chạy…',
    succeeded: 'Đã bắt đầu',
    failed: 'Không thực hiện được',
    skipped: 'Đã bỏ qua',
  }[approval.status];

  return (
    <section className={`assistant-approval is-${approval.status}`}>
      <div className="assistant-approval-kicker">Cần xác nhận</div>
      <strong>{proposal.title || approval.toolName}</strong>
      {proposal.description && <p>{proposal.description}</p>}
      {proposal.impact && (
        <div className="assistant-approval-impact">{proposal.impact}</div>
      )}
      {heuristicRules.length > 0 && (
        <div className="assistant-approval-rules">
          <strong>Luật heuristic</strong>
          {heuristicRules.map(([name, rule]) => {
            const reference = String(rule.reference || '');
            const preview = reference.length > 160
              ? `${reference.slice(0, 160)}…`
              : reference;
            return (
              <div key={name}>
                <code>{name}</code> → <code>{rule.operation}</code>
                {preview ? ` · reference: “${preview}”` : ''}
              </div>
            );
          })}
        </div>
      )}
      {warnings.length > 0 && (
        <ul className="assistant-approval-warnings">
          {warnings.map((warning) => <li key={warning}>{warning}</li>)}
        </ul>
      )}
      {batchItems.length > 0 && (
        <div className="assistant-approval-batch">
          <strong>Evaluation Sets sẽ tạo</strong>
          {batchItems.map((item) => (
            <div key={item.name}>
              <b>{item.name}</b> · {item.evaluator_count} evaluator
              {item.evaluators?.length ? `: ${item.evaluators.join(', ')}` : ''}
              {item.extra_evaluator_count ? ` và ${item.extra_evaluator_count} evaluator khác` : ''}
            </div>
          ))}
        </div>
      )}
      {pending ? (
        <div className="assistant-approval-actions">
          <button
            type="button"
            className="secondary-button btn-sm assistant-approval-skip"
            disabled={approval.deciding}
            onClick={() => onDecision(approval.id, 'skip')}
          >
            Bỏ qua
          </button>
          <button
            type="button"
            className="primary-button btn-sm assistant-approval-run"
            disabled={approval.deciding || !approval.canApprove}
            onClick={() => onDecision(approval.id, 'approve')}
            title={!approval.canApprove ? `Cần quyền ${approval.minimumRole || 'Editor'}` : ''}
          >
            {approval.deciding
              ? 'Đang xử lý…'
              : approval.canApprove
                ? (proposal.confirm_label || 'Chạy')
                : `Cần quyền ${approval.minimumRole || 'Editor'}`}
          </button>
        </div>
      ) : (
        <div className="assistant-approval-result">{stateLabel || approval.status}</div>
      )}
    </section>
  );
}

function SessionHistory({ sessions, activeId, onLoad, onDelete }) {
  return (
    <div className="assistant-history">
      <div className="assistant-history-title">Lịch sử trò chuyện</div>
      {sessions.length === 0 ? (
        <p className="assistant-empty">Chưa có cuộc trò chuyện nào.</p>
      ) : (
        <div className="assistant-session-list">
          {sessions.map((session) => (
            <div className={`assistant-session ${session.id === activeId ? 'active' : ''}`} key={session.id}>
              <button type="button" className="assistant-session-open" onClick={() => onLoad(session.id)}>
                <span>{session.title}</span>
                <small>{new Date(session.updated_at).toLocaleString('vi-VN')}</small>
              </button>
              <button
                type="button"
                className="assistant-icon-button assistant-session-delete"
                onClick={() => onDelete(session.id)}
                aria-label={`Xóa ${session.title}`}
              >
                <TrashIcon size={14} />
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export default function AssistantPanel() {
  const assistant = useAssistant();
  const [draft, setDraft] = useState('');
  const [frame, setFrame] = useState(initialFrame);
  const [interaction, setInteraction] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState('');
  const bottomRef = useRef(null);
  const importInputRef = useRef(null);
  const draftRef = useRef(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [assistant?.messages, assistant?.status]);

  // Ô nhập bị `disabled` lúc streaming nên trình duyệt tự nhả focus ra khỏi nó;
  // khi mở khoá lại (streaming -> false), focus không tự quay lại — phải chủ
  // động lấy lại thì mới gõ tiếp ngay được, không cần bấm chuột vào ô lần nữa.
  useEffect(() => {
    if (!assistant?.streaming) {
      draftRef.current?.focus();
    }
  }, [assistant?.streaming]);

  // Cao bằng nút Gửi lúc rỗng (1 dòng) — chỉ tự phình khi chữ dài phải xuống dòng,
  // không phình sẵn 2 dòng dù đang trống như trước. `height: auto` trước khi đo lại
  // scrollHeight, không thì xoá bớt chữ sẽ không co lại (scrollHeight chỉ tăng dần).
  useEffect(() => {
    const el = draftRef.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${el.scrollHeight}px`;
  }, [draft]);

  useEffect(() => {
    try {
      localStorage.setItem(FRAME_STORAGE_KEY, JSON.stringify(frame));
    } catch {
      // Storage có thể bị chặn ở chế độ riêng tư; panel vẫn hoạt động trong phiên.
    }
  }, [frame]);

  useEffect(() => {
    const keepInsideViewport = () => setFrame((current) => clampFrame(current, viewport()));
    window.addEventListener('resize', keepInsideViewport);
    return () => window.removeEventListener('resize', keepInsideViewport);
  }, []);

  useEffect(() => {
    if (!interaction) return undefined;
    const onMove = (event) => {
      const dx = event.clientX - interaction.pointerX;
      const dy = event.clientY - interaction.pointerY;
      setFrame(
        interaction.type === 'move'
          ? moveFrame(interaction.frame, dx, dy, viewport())
          : resizeFrame(interaction.frame, dx, dy, viewport(), interaction.edges)
      );
    };
    const onEnd = () => setInteraction(null);
    window.addEventListener('pointermove', onMove);
    window.addEventListener('pointerup', onEnd);
    window.addEventListener('pointercancel', onEnd);
    return () => {
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerup', onEnd);
      window.removeEventListener('pointercancel', onEnd);
    };
  }, [interaction]);

  if (!assistant?.available || !assistant.open) return null;

  const submit = (event) => {
    event?.preventDefault();
    const text = draft;
    setDraft('');
    assistant.sendMessage(text);
  };

  const uploadDatasetFile = async (event) => {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file) return;
    if (file.size > 12_000_000) {
      setUploadError('File lớn hơn giới hạn 12 MB.');
      return;
    }
    setUploading(true);
    setUploadError('');
    try {
      const parsed = parseTabularFile(file.name, await file.text());
      await assistant.stageDatasetImport({
        source_file: file.name,
        columns: parsed.columns,
        rows: parsed.rows,
        rejects: parsed.rejects,
      });
    } catch (err) {
      setUploadError(err.message || 'Không thể đọc file import.');
    } finally {
      setUploading(false);
    }
  };

  return (
    <aside
      id="eval-platform-assistant-panel"
      className={`assistant-panel${interaction ? ' is-interacting' : ''}`}
      aria-label="Evalain — Evaluation AI Navigator"
      style={{
        left: frame.x,
        top: frame.y,
        width: frame.width,
        height: frame.height,
      }}
    >
      <header
        className="assistant-header"
        title="Kéo để di chuyển cửa sổ chat"
        onPointerDown={(event) => {
          if (
            event.button !== 0 ||
            event.target.closest('button, input, textarea, a') ||
            window.matchMedia('(max-width: 640px)').matches
          ) return;
          event.preventDefault();
          setInteraction({
            type: 'move',
            pointerX: event.clientX,
            pointerY: event.clientY,
            frame,
          });
        }}
      >
        <div>
          <strong>Assistant</strong>
          <span>{assistant.appContext.page?.replaceAll('_', ' ') || 'Eval Platform'}</span>
        </div>
        <div className="assistant-header-actions">
          <button
            type="button"
            className="assistant-icon-button"
            onClick={assistant.newChat}
            aria-label="Cuộc trò chuyện mới"
            title="Cuộc trò chuyện mới"
          >
            <PlusIcon size={17} />
          </button>
          <button
            type="button"
            className={`assistant-icon-button ${assistant.showHistory ? 'active' : ''}`}
            onClick={() => assistant.setShowHistory(!assistant.showHistory)}
            aria-label="Lịch sử trò chuyện"
            title="Lịch sử trò chuyện"
          >
            <HistoryIcon />
          </button>
          <button
            type="button"
            className="assistant-icon-button assistant-close"
            onClick={() => assistant.setOpen(false)}
            aria-label="Đóng Evalain"
          >
            <CloseIcon />
          </button>
        </div>
      </header>

      <div className="assistant-body" role="log" aria-live="polite">
        {assistant.showHistory ? (
          <SessionHistory
            sessions={assistant.sessions}
            activeId={assistant.sessionId}
            onLoad={assistant.loadSession}
            onDelete={assistant.deleteSession}
          />
        ) : assistant.messages.length === 0 ? (
          <Welcome page={assistant.appContext.page} onSend={assistant.sendMessage} />
        ) : (
          <div className="assistant-messages">
            {assistant.messages.map((message) => (
              <article
                key={message.id}
                className={`assistant-message assistant-message-${message.role}`}
              >
                <div className="assistant-message-role">
                  {message.role === 'user' ? 'Bạn' : 'Evalain'}
                </div>
                {message.role === 'assistant' && message.activities?.length > 0 && (
                  <div className="assistant-tool-activities">
                    {message.activities.map((activity) => (
                      <div
                        className={`assistant-tool-activity is-${activity.status}`}
                        key={activity.id}
                      >
                        <span className="assistant-tool-state" aria-hidden="true">
                          {activity.status === 'completed'
                            ? '✓'
                            : activity.status === 'failed'
                              ? '!'
                              : ''}
                        </span>
                        <span>{activity.label}</span>
                      </div>
                    ))}
                  </div>
                )}
                <div className="assistant-message-content">
                  {message.content ? (
                    message.role === 'assistant'
                      ? <MessageContent content={message.content} />
                      : message.content
                  ) : (message.status === 'streaming' ? '…' : '')}
                </div>
                {message.role === 'assistant' && message.approvals?.map((approval) => (
                  <ToolApproval
                    key={approval.id}
                    approval={approval}
                    onDecision={assistant.decideTool}
                  />
                ))}
              </article>
            ))}
            {assistant.streaming && assistant.status && (
              <div className="assistant-status">
                <span className="assistant-status-dot" />
                {assistant.status}
              </div>
            )}
          </div>
        )}
        {assistant.error && <div className="assistant-error">{assistant.error}</div>}
        <div ref={bottomRef} />
      </div>

      <form className="assistant-composer" onSubmit={submit}>
        {assistant.datasetImport && (
          <div className="assistant-attachment">
            <div>
              <strong>{assistant.datasetImport.source_file}</strong>
              <span>
                {assistant.datasetImport.row_count.toLocaleString('vi-VN')} rows
                {' · '}{assistant.datasetImport.columns.length} cột
                {assistant.datasetImport.reject_count
                  ? ` · ${assistant.datasetImport.reject_count} dòng lỗi`
                  : ''}
              </span>
            </div>
            <button
              type="button"
              onClick={assistant.clearDatasetImport}
              aria-label="Bỏ file đang đính kèm"
              title="Bỏ file đang đính kèm"
            >
              <CloseIcon />
            </button>
          </div>
        )}
        <input
          ref={importInputRef}
          className="sr-only"
          type="file"
          accept=".csv,.json,.jsonl,text/csv,application/json"
          onChange={uploadDatasetFile}
        />
        <textarea
          ref={draftRef}
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === 'Enter' && !event.shiftKey) {
              event.preventDefault();
              submit();
            }
          }}
          placeholder="Hỏi Evalain…"
          rows={1}
          disabled={assistant.streaming || uploading}
          aria-label="Tin nhắn cho Evalain"
        />
        {assistant.streaming ? (
          <button type="button" className="secondary-button btn-sm assistant-stop" onClick={assistant.stop}>
            Dừng
          </button>
        ) : (
          <button
            type="submit"
            className="primary-button btn-sm assistant-send"
            disabled={!draft.trim() || uploading}
            aria-label="Gửi tin nhắn"
          >
            <SendIcon />
          </button>
        )}
        <div className="assistant-composer-tools">
          <button
            type="button"
            className="secondary-button btn-sm assistant-upload"
            disabled={assistant.streaming || uploading}
            onClick={() => importInputRef.current?.click()}
            title="Đính kèm CSV, JSON hoặc JSONL"
          >
            {uploading ? 'Đang tải…' : 'Tải file'}
          </button>
          <AssistantModelSelect
            changing={assistant.changingModel}
            disabled={assistant.streaming}
            loading={assistant.modelsLoading}
            options={
              assistant.selectedModelCode
                && !assistant.modelOptions.some((model) => model.code === assistant.selectedModelCode)
                ? [
                    ...assistant.modelOptions,
                    { code: assistant.selectedModelCode, name: assistant.selectedModelCode, provider: 'Không còn khả dụng', enabled: false },
                  ]
                : assistant.modelOptions
            }
            value={assistant.selectedModelCode}
            onChange={assistant.changeModel}
          />
        </div>
        {uploadError && <div className="assistant-error">{uploadError}</div>}
      </form>

      {['n', 'e', 's', 'w', 'ne', 'se', 'sw', 'nw'].map((edges) => (
        <div
          key={edges}
          className={`assistant-resize-handle assistant-resize-${edges}`}
          role="separator"
          aria-label={`Kéo cạnh ${edges} để đổi kích thước cửa sổ chat`}
          title="Kéo để đổi kích thước"
          onPointerDown={(event) => {
            if (
              event.button !== 0 ||
              window.matchMedia('(max-width: 640px)').matches
            ) return;
            event.preventDefault();
            event.stopPropagation();
            setInteraction({
              type: 'resize',
              edges,
              pointerX: event.clientX,
              pointerY: event.clientY,
              frame,
            });
          }}
        />
      ))}
    </aside>
  );
}
