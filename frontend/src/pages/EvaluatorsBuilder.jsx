import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import PageHeader from '../components/PageHeader.jsx';
import AddDataSourceModal from '../components/AddDataSourceModal.jsx';
import QuickBrief from '../components/QuickBrief.jsx';
import ModelSelect from '../components/ModelSelect.jsx';
import { Icon } from '../components/Icons.jsx';
import { api } from '../utils/api.js';
import { useProject } from '../context/ProjectContext.jsx';

// Icon thanh trượt (tuỳ chỉnh) + kẹp giấy (đính kèm) — theo lucide
const SlidersIcon = () => (
  <Icon size={15}>
    <line x1="21" x2="14" y1="4" y2="4" />
    <line x1="10" x2="3" y1="4" y2="4" />
    <line x1="21" x2="12" y1="12" y2="12" />
    <line x1="8" x2="3" y1="12" y2="12" />
    <line x1="21" x2="16" y1="20" y2="20" />
    <line x1="12" x2="3" y1="20" y2="20" />
    <line x1="14" x2="14" y1="2" y2="6" />
    <line x1="8" x2="8" y1="10" y2="14" />
    <line x1="16" x2="16" y1="18" y2="22" />
  </Icon>
);
const PaperclipIcon = () => (
  <Icon size={15}>
    <path d="m21.44 11.05-9.19 9.19a6 6 0 0 1-8.49-8.49l8.57-8.57A4 4 0 1 1 18 8.84l-8.59 8.57a2 2 0 0 1-2.83-2.83l8.49-8.48" />
  </Icon>
);

const FILE_TABS = [
  { key: 'md', label: '.md', required: true },
  { key: 'rubrics', label: '.rubrics.json', required: true },
  { key: 'reference', label: '.reference.json', required: false },
];

const WELCOME = {
  role: 'assistant',
  text:
    'Chào bạn 👋 Mình là Evaluators Builder. Mô tả evaluator bạn muốn xây (đánh giá điều gì, tiêu chí, ' +
    'ngưỡng đạt, ví dụ mẫu…) — mình sẽ hỏi thêm nếu thiếu rồi build đủ 3 file: .md, .rubrics.json, ' +
    '.reference.json ở panel bên phải.',
};

// Lấy tên evaluator từ heading đầu của file md
const nameFromMd = (md) => md?.match(/^#\s+(.+)$/m)?.[1]?.trim() ?? 'Evaluator từ Evaluators Builder';

export default function EvaluatorsBuilder() {
  const navigate = useNavigate();
  const { slug } = useProject();
  const [messages, setMessages] = useState([WELCOME]);
  const [input, setInput] = useState('');
  const [chatId, setChatId] = useState(null);
  const [thinking, setThinking] = useState(false);
  const [building, setBuilding] = useState(false); // đang build 3 file sau Quick brief
  const [files, setFiles] = useState({ md: '', rubrics: '', reference: '' });
  const [fileTab, setFileTab] = useState('md');
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState(null);
  const [attachments, setAttachments] = useState([]); // [{name, content}] file đính kèm
  const [sourceModal, setSourceModal] = useState(false); // modal Add data source
  const [models, setModels] = useState([]); // model OpenAI enabled cho dropdown chọn model
  const [model, setModel] = useState(''); // code model được chọn ('' = auto)
  const scrollRef = useRef(null);
  const attachRef = useRef(null);

  // Nạp danh sách model chọn được (OpenAI / OpenRouter / OpenAI-compatible / Google, đang bật)
  useEffect(() => {
    api
      .models()
      .then((ms) =>
        setModels(
          ms.filter(
            (m) => m.enabled && ['OpenAI', 'OpenRouter', 'OpenAI-compatible', 'Google'].includes(m.provider)
          )
        )
      )
      .catch(() => {});
  }, []);

  // Xác nhận chọn data source từ modal → nạp nội dung các file được chọn
  async function confirmSources(names) {
    setSourceModal(false);
    try {
      const loaded = await Promise.all(
        names.map(async (name) => ({
          name,
          content: (await (await fetch(api.dataSourceFileUrl(name))).text()).slice(0, 20000),
        }))
      );
      // Gộp với các file đã đính kèm, loại trùng tên
      setAttachments((prev) => {
        const map = new Map(prev.map((a) => [a.name, a]));
        loaded.forEach((a) => map.set(a.name, a));
        return [...map.values()];
      });
    } catch (e) {
      setError(`Không đọc được data source: ${e.message}`);
    }
  }

  const removeAttachment = (name) =>
    setAttachments((prev) => prev.filter((a) => a.name !== name));

  // Auto scroll xuống tin nhắn mới nhất
  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: 'smooth' });
  }, [messages, thinking]);

  // Gửi 1 tin tới backend — dùng chung cho ô nhập và card Quick brief.
  // isBuild = true (trả lời Quick brief): khung chat thành màn hình chờ build file.
  async function deliver(outgoing, label, isBuild = false) {
    setError(null);
    setMessages((prev) => [...prev, { role: 'user', text: label }]);
    setThinking(true);
    if (isBuild) setBuilding(true);
    try {
      const res = await api.evaluatorsBuilderChat({
        chat_id: chatId,
        message: outgoing,
        model: model || undefined,
      });
      setChatId(res.chat_id);
      setMessages((prev) => [
        ...prev,
        { role: 'assistant', text: res.reply, questions: res.questions || null },
      ]);
      if (res.files && Object.keys(res.files).length) {
        setFiles((prev) => ({ ...prev, ...res.files }));
        const first = ['md', 'rubrics', 'reference'].find((k) => res.files[k]);
        if (first) setFileTab(first);
      }
      if (res.summary) {
        setMessages((prev) => [
          ...prev,
          { role: 'assistant', text: `📋 Tóm tắt bộ file vừa build:\n${res.summary}` },
        ]);
      }
      if (res.warnings?.length) {
        setMessages((prev) => [...prev, { role: 'assistant', text: `⚠ ${res.warnings.join(' · ')}` }]);
      }
    } catch (err) {
      setMessages((prev) => [...prev, { role: 'assistant', text: `❌ ${err.message}` }]);
    } finally {
      setThinking(false);
      setBuilding(false);
    }
  }

  // Người dùng bấm chọn xong Quick brief ở message thứ i → khoá card, gửi câu trả lời,
  // chuyển khung chat sang màn hình chờ build 3 file
  function answerBrief(i, text) {
    if (thinking) return;
    setMessages((prev) => prev.map((m, idx) => (idx === i ? { ...m, briefDone: true } : m)));
    deliver(text, text, true);
  }

  // Like/dislike câu trả lời thứ i — bấm lại cùng nút để bỏ đánh giá
  function rate(i, rating) {
    const current = messages[i]?.rating;
    const next = current === rating ? null : rating;
    setMessages((prev) => prev.map((m, idx) => (idx === i ? { ...m, rating: next } : m)));
    api
      .evaluatorsBuilderFeedback({
        chat_id: chatId,
        message_index: i,
        rating: next ?? 'none',
        content: messages[i]?.text?.slice(0, 2000) ?? null,
      })
      .catch(() => {}); // feedback lỗi mạng không cần chặn UI
  }

  async function send(e) {
    e?.preventDefault();
    const text = input.trim();
    if (!text || thinking) return;
    setInput('');
    // Ghép các data source đính kèm vào tin nhắn gửi đi
    let outgoing = text;
    for (const a of attachments) {
      outgoing += `\n\n[Data source đính kèm: ${a.name}]\n\`\`\`\n${a.content}\n\`\`\``;
    }
    const label = attachments.length
      ? `${text}\n${attachments.map((a) => `📎 ${a.name}`).join('  ')}`
      : text;
    setAttachments([]);
    await deliver(outgoing, label);
  }

  function download(key) {
    const names = { md: 'evaluator.md', rubrics: 'evaluator.rubrics.json', reference: 'evaluator.reference.json' };
    const url = URL.createObjectURL(new Blob([files[key]], { type: 'text/plain' }));
    const a = Object.assign(document.createElement('a'), { href: url, download: names[key] });
    a.click();
    URL.revokeObjectURL(url);
  }

  async function createEvaluator() {
    setCreating(true);
    setError(null);
    try {
      const ev = await api.createEvaluator({
        name: nameFromMd(files.md),
        description: 'Build từ Evaluators Builder',
        skill_md: files.md,
        rubrics: files.rubrics,
        reference: files.reference || null,
      });
      navigate(`/projects/${slug}/setup/metrics/${ev.code}`);
    } catch (err) {
      setError(err.message);
      setCreating(false);
    }
  }

  const canCreate = files.md.trim() && files.rubrics.trim() && !creating;

  return (
    <div className="page-shell p4-page ds-page-shell builder-page">
      <PageHeader
        breadcrumbs={[{ label: "Data" }]}
        title="Evaluators Builder"
        subtitle="Chat với AI để dựng bộ file evaluator"
        description="— mô tả nhu cầu, AI build 3 file .md / .rubrics.json / .reference.json."
      />
      <div className="builder-split">
        {/* ---------- Trái: chatbot ---------- */}
        <section className="workspace-panel builder-chat">
          {building && (
            <div className="build-overlay">
              <span className="build-spinner" />
              <p className="build-overlay-title">Đang xử lý câu trả lời của bạn…</p>
              <p className="muted" style={{ margin: 0, fontSize: 12.5 }}>
                AI hỏi thêm nếu còn thiếu thông tin, hoặc build evaluator.md ·
                evaluator.rubrics.json · evaluator.reference.json khi đã đủ.
              </p>
              <p className="muted" style={{ margin: 0, fontSize: 12 }}>
                Build xong sẽ có tóm tắt trong chat — vui lòng chờ, chưa gửi được tin nhắn mới.
              </p>
            </div>
          )}
          <div className="builder-chat-scroll" ref={scrollRef}>
            {messages.map((m, i) => (
              // eslint-disable-next-line react/no-array-index-key
              <div className={`chat-msg ${m.role}`} key={i}>
                <span className="chat-msg-role">{m.role === 'user' ? 'Bạn' : 'Evaluators Builder'}</span>
                <div className="chat-bubble">{m.text}</div>
                {m.questions && (
                  <QuickBrief
                    brief={m.questions}
                    disabled={thinking}
                    done={!!m.briefDone}
                    onSubmit={(text) => answerBrief(i, text)}
                  />
                )}
                {m.role === 'assistant' && i > 0 && (
                  <div className="msg-feedback">
                    <button
                      aria-label="Câu trả lời hữu ích"
                      className={m.rating === 'like' ? 'is-on-like' : ''}
                      title="Hữu ích"
                      type="button"
                      onClick={() => rate(i, 'like')}
                    >
                      👍
                    </button>
                    <button
                      aria-label="Câu trả lời chưa tốt"
                      className={m.rating === 'dislike' ? 'is-on-dislike' : ''}
                      title="Chưa tốt"
                      type="button"
                      onClick={() => rate(i, 'dislike')}
                    >
                      👎
                    </button>
                  </div>
                )}
              </div>
            ))}
            {thinking && (
              <div className="chat-msg assistant">
                <span className="chat-msg-role">Evaluators Builder</span>
                <div className="chat-bubble chat-thinking">✦ Đang suy nghĩ…</div>
              </div>
            )}
          </div>
          <form className="builder-chat-input" onSubmit={send}>
            <div className="builder-input-box">
              {attachments.length > 0 && (
                <div className="attach-chip-row">
                  {attachments.map((a) => (
                    <span className="attach-chip" key={a.name} title={a.name}>
                      📎 <span className="attach-chip-name">{a.name}</span>
                      <button aria-label={`Bỏ ${a.name}`} type="button" onClick={() => removeAttachment(a.name)}>
                        ×
                      </button>
                    </span>
                  ))}
                </div>
              )}
              <textarea
                disabled={thinking}
                placeholder={
                  thinking
                    ? 'Đang xử lý — chờ chút rồi nhắn tiếp nhé…'
                    : 'Mô tả evaluator bạn muốn build — ví dụ: đánh giá độ lịch sự câu trả lời CSKH…'
                }
                rows={2}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey) send(e);
                }}
              />
              <div className="builder-input-row">
                <div className="builder-input-tools">
                  <button
                    className="secondary-button btn-sm builder-add-source"
                    type="button"
                    onClick={() => setSourceModal(true)}
                  >
                    <SlidersIcon /> Add data source
                  </button>
                  <button
                    aria-label="Đính kèm file từ máy"
                    className="icon-button"
                    title="Đính kèm file từ máy (.md, .json, .txt, .csv)"
                    type="button"
                    onClick={() => attachRef.current?.click()}
                  >
                    <PaperclipIcon />
                  </button>
                  <input
                    accept=".md,.json,.txt,.csv"
                    hidden
                    ref={attachRef}
                    type="file"
                    onChange={async (e) => {
                      const f = e.target.files?.[0];
                      if (f) {
                        const content = (await f.text()).slice(0, 20000);
                        setAttachments((prev) => [...prev.filter((a) => a.name !== f.name), { name: f.name, content }]);
                      }
                      e.target.value = '';
                    }}
                  />
                </div>
                <div className="builder-input-right">
                  <ModelSelect
                    disabled={thinking}
                    models={models}
                    value={model}
                    onChange={setModel}
                  />
                  <button className="primary-button" disabled={!input.trim() || thinking} type="submit">
                    {thinking ? '…' : '↗ Send'}
                  </button>
                </div>
              </div>
            </div>
          </form>
        </section>

        {/* ---------- Phải: 3 file build ra ---------- */}
        <section className="workspace-panel builder-files">
          <div className="panel-toolbar ds-panel-toolbar">
            <div>
              <h2>File sẽ được build</h2>
              <p>3 file chuẩn của một evaluator — đủ .md + .rubrics.json là tạo được.</p>
            </div>
            <div className="member-panel-actions" style={{ gap: 8 }}>
              <button
                className="secondary-button"
                disabled={!files[fileTab]}
                type="button"
                onClick={() => download(fileTab)}
              >
                ⬇ Tải file
              </button>
              <button className="primary-button" disabled={!canCreate} type="button" onClick={createEvaluator}>
                {creating ? 'Đang tạo…' : '+ Tạo evaluator'}
              </button>
            </div>
          </div>
          <div className="modal-tabs modal-tabs-sub" style={{ padding: '0 20px' }}>
            {FILE_TABS.map((f) => (
              <button
                className={fileTab === f.key ? 'is-active' : ''}
                key={f.key}
                type="button"
                onClick={() => setFileTab(f.key)}
              >
                <span>{f.label}</span>{' '}
                {files[f.key] ? (
                  <span style={{ color: 'var(--success)' }}>●</span>
                ) : f.required ? (
                  <strong className="req-star">*</strong>
                ) : (
                  <span className="chip">OPTIONAL</span>
                )}
              </button>
            ))}
          </div>
          {error && <p role="alert" style={{ color: 'var(--error)', fontSize: 13, margin: '10px 20px 0' }}>{error}</p>}
          <div style={{ padding: '14px 20px 20px', flex: 1, display: 'flex' }}>
            {files[fileTab] ? (
              <textarea
                aria-label={`Nội dung file ${fileTab}`}
                className="ds-input mono builder-file-view"
                value={files[fileTab]}
                onChange={(e) => setFiles((prev) => ({ ...prev, [fileTab]: e.target.value }))}
              />
            ) : (
              <div className="builder-file-empty empty-intro">
                <span style={{ fontSize: 26 }}>📄</span>
                <p className="muted" style={{ margin: 0, fontSize: 13.5, textAlign: 'center' }}>
                  Chưa có nội dung — chat với Evaluators Builder ở bên trái,
                  <br />
                  file sẽ xuất hiện ở đây khi AI build xong.
                </p>
              </div>
            )}
          </div>
        </section>
      </div>

      {sourceModal && (
        <AddDataSourceModal
          initial={attachments.map((a) => a.name)}
          onClose={() => setSourceModal(false)}
          onConfirm={confirmSources}
        />
      )}
    </div>
  );
}
