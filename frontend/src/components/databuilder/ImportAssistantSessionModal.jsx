/**
 * Modal "Nhập từ phiên Evalain" — dùng cho cả evaluator agentic (goal-completion,
 * routing-accuracy...) lẫn evaluator judge/heuristic/classifier (accuracy...). Khác
 * "Sinh output" (gọi connector sống cho agent bên thứ ba): Evalain là app CỦA CHÍNH
 * platform nên dữ liệu đã có sẵn từ lần người dùng thật chat với nó — đây là ĐỌC LẠI
 * 1 phiên đã xong, không gọi sống cuộc hội thoại mới.
 *
 * `evaluators` (đang chọn ở Data Builder) quyết định hình dạng từng item backend trả
 * về: agentic -> {task, output=trajectory, expected_tools}; còn lại -> {question,
 * output=câu trả lời cuối}. Xem `assistant_import.import_session_as_items`.
 *
 * 1 phiên trả về NHIỀU item (1 item / lượt hỏi–đáp, kể cả tool call ở giữa) — không
 * gộp cả phiên thành 1 item, vì phiên thật thường lẫn nhiều chủ đề khác nhau qua các
 * lượt; cắt theo lượt thì câu hỏi/câu trả lời của mỗi item luôn tự khớp nhau.
 */
import { useEffect, useState } from 'react';
import { api } from '../../utils/api.js';

export default function ImportAssistantSessionModal({ evaluators, onClose, onImport }) {
  const [sessions, setSessions] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [importingId, setImportingId] = useState(null);

  useEffect(() => {
    api.dataBuilderAssistantSessions()
      .then(setSessions)
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  async function pick(session) {
    setImportingId(session.id);
    setError(null);
    try {
      const items = await api.dataBuilderImportAssistantSession(session.id, evaluators);
      if (!items.length) {
        setError('Phiên này chưa có lượt hỏi–đáp nào xong (mới hỏi, chưa có phản hồi).');
        return;
      }
      onImport(items);
      onClose();
    } catch (e) {
      setError(e.message);
    } finally {
      setImportingId(null);
    }
  }

  return (
    <div className="modal-backdrop" role="presentation" onClick={(e) => e.target === e.currentTarget && onClose()}>
      <section aria-modal="true" className="prototype-modal" role="dialog" style={{ maxWidth: 560 }}>
        <div className="modal-header" style={{ display: 'flex', justifyContent: 'space-between' }}>
          <div>
            <h2 style={{ fontSize: 16 }}>Nhập từ phiên Evalain</h2>
            <p>Lấy 1 cuộc hội thoại thật đã có với Evalain — mỗi lượt hỏi–đáp thành 1 mục dataset, câu hỏi/nhiệm vụ + câu trả lời thật, không phải model tự bịa.</p>
          </div>
          <button aria-label="Đóng" className="icon-button" type="button" onClick={onClose}>✕</button>
        </div>

        <div className="modal-body" style={{ maxHeight: 420, overflowY: 'auto' }}>
          {loading && <p className="muted">Đang tải danh sách phiên…</p>}
          {!loading && !sessions.length && (
            <p className="muted">Bạn chưa có phiên chat nào với Evalain trong project này.</p>
          )}
          {sessions.map((s) => (
            <button
              className="catalog-item"
              disabled={importingId === s.id}
              key={s.id}
              style={{ width: '100%', textAlign: 'left', cursor: 'pointer' }}
              type="button"
              onClick={() => pick(s)}
            >
              <span className="catalog-item-copy">
                <span className="catalog-item-name">{s.title || 'Cuộc trò chuyện chưa đặt tên'}</span>
                <span className="muted">
                  {new Date(s.updated_at).toLocaleString('vi-VN')}
                  {importingId === s.id ? ' · đang nhập…' : ''}
                </span>
              </span>
            </button>
          ))}
          {error && <p role="alert" style={{ color: 'var(--error)', fontSize: 13 }}>{error}</p>}
        </div>

        <div className="modal-footer">
          <button className="secondary-button" type="button" onClick={onClose}>Đóng</button>
        </div>
      </section>
    </div>
  );
}
