/**
 * Data Builder — xây dataset theo từng bước.
 *
 * Bản trước là khung chat, và gần như mọi lỗi đều sinh ra từ đó: kế hoạch phải moi
 * bằng chú thích ẩn trong văn xuôi (model quên là vòng lặp im lặng không chạy), phiên
 * LLM nằm trong RAM (restart backend là 409, mất cả mẻ), mỗi lượt trả file lại GHI ĐÈ
 * cả bộ (120 câu còn 20). Ở đây mọi thứ model cần đều là state hiện trên màn hình,
 * gửi lại đầy đủ mỗi lượt — nên không có gì để quên, và sinh tiếp được sau khi F5.
 */
import { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import PageHeader from '../components/PageHeader.jsx';
import AddDataSourceModal from '../components/AddDataSourceModal.jsx';
import ModelSelect from '../components/ModelSelect.jsx';
import StepEvaluator from '../components/databuilder/StepEvaluator.jsx';
import StepContext from '../components/databuilder/StepContext.jsx';
import StepTopics from '../components/databuilder/StepTopics.jsx';
import StepTable from '../components/databuilder/StepTable.jsx';
import StepReview from '../components/databuilder/StepReview.jsx';
import { distribute, purposeOf, topicCounts } from '../components/databuilder/datasetPurpose.js';
import { confirmDialog } from '../components/ConfirmDialog.jsx';
import { toast } from '../components/Toaster.jsx';
import { api } from '../utils/api.js';
import { useProject } from '../context/ProjectContext.jsx';

// Sinh đầu vào và sinh đáp án là HAI BƯỚC RỜI, không phải hai nút cạnh nhau. Lý do tách
// pha là để duyệt/xoá câu hỏi trước rồi mới đốt tiền viết đáp án — để chung một màn thì
// người dùng bấm liền tay, đúng cái mình định tránh. Bắt đi qua bước duyệt mới sang được.
//
// KHÔNG còn bước "Duyệt" riêng (StepVerify) — nó dựng quanh việc đối chiếu đáp án với
// tài liệu, mà phần lớn evaluator giờ không sinh đáp án nữa (xem `needsOutputs`), nên
// bước đó gần như luôn báo động giả. Sửa/xoá câu giờ làm ngay tại bảng Sinh & duyệt
// đầu vào (nút bút cạnh nút xoá) — dồn về một chỗ thay vì bắt quay lại bước sau.
const STEPS = [
  { key: 'evaluator', label: 'Loại eval' },
  { key: 'context', label: 'Bối cảnh' },
  { key: 'topics', label: 'Chủ đề' },
  { key: 'inputs', label: 'Sinh & duyệt đầu vào' },
  { key: 'outputs', label: 'Sinh đáp án' },
  { key: 'review', label: 'Nghiệm thu' },
];

const MAX_DOC_CHARS = 20000;
const MAX_ROUNDS = 40; // trần cứng cho vòng lặp lô — chặn kịch bản model trả tags lệch mãi
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const EMPTY = {
  step: 0,
  // Nhiều evaluator cùng lúc (multi-select Bước 1) — StepEvaluator.jsx chỉ cho chọn
  // nhóm cùng keyField và không evaluator nào bắt buộc ground-truth có cấu trúc, nên
  // 1 bộ dữ liệu chấm được cho cả nhóm. 1 phần tử = như chọn đơn trước đây.
  evaluators: [],
  // 'generate' (AI sinh input theo chủ đề) | 'upload' (đã có input, upload file —
  // bỏ qua bước Chủ đề lẫn Sinh & duyệt đầu vào, xem nextStepIndex/prevStepIndex).
  inputMode: 'generate',
  appDescription: '',
  rootTopic: '',
  toneSpec: '',
  scopeSpec: '',
  docs: [],
  // Bộ định sinh bao nhiêu câu. Trước đây không hỏi: số chủ đề cứng 8/trục và số câu
  // cứng 5/chủ đề, nên bộ nào cũng ra đúng 16 chủ đề × 5 = 80 câu bất kể đề tài.
  targetTotal: 80,
  // Bộ này dùng để làm gì — quyết cán cân dễ/khó, tỷ lệ câu bẫy, tỷ lệ must_pass.
  // Xem datasetPurpose.js; người dùng chỉ trả lời câu này, không phải nhập từng %.
  purpose: 'quality',
  topics: [],
  items: [],
  dsName: '',
};

// Bỏ dấu + thường hoá — dùng làm `name` chủ đề, khớp cách backend so khoá (_slug_key)
const slugKey = (s) =>
  (s || '')
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .replace(/đ/gi, 'd')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, ' ')
    .trim();

// Trường đầu vào chính của item — đổi theo evaluator (question | task | conversation)
const itemKey = (it) => {
  if (typeof it?.question === 'string') return it.question;
  if (typeof it?.task === 'string') return it.task;
  if (Array.isArray(it?.conversation)) return it.conversation.map((t) => t?.content || '').join(' ');
  return '';
};

const hasValue = (v) =>
  typeof v === 'boolean' || (Array.isArray(v) ? v.length > 0 : !!(v && String(v).trim()));

// Nhãn ground-truth do người soạn test case tự chốt trước, khác các field văn bản
// tự do khác — xem lời giải thích ở `wizard/fields.py::_input_fields`. `reference_answer`
// cũng vào đây dù là text tự do (không phải boolean/list): nó vẫn là NHÃN ground-truth
// AI viết sẵn ở pha input, người dùng cần thấy và sửa ngay chứ không phải văn bản mô tả
// batch như contexts/tone_spec — StepTable render nó bằng nhánh 'text' (xem labelKind()).
const LABEL_FIELD_NAMES = new Set([
  'expected_flagged', 'success_criteria', 'expected_tools', 'key_points', 'reference_answer',
]);

// Chủ đề "gốc" — nội dung + catalog kiểu lỗi (2 cột ở bước Chủ đề, không đổi). Loại
// bỏ Ô BẪY (tích chéo, có `parentTopic`) trước khi đưa vào `distribute()`: nó cũng
// mang `axis: 'failure'` nên nếu lẫn vào sẽ bị tính là thêm topic trục kiểu lỗi,
// phá tỉ lệ chia và đè mất số đã chỉnh tay ở bước Sinh & duyệt đầu vào.
const withoutTraps = (topics) => topics.filter((t) => !(t.axis === 'failure' && t.parentTopic));

/**
 * Ô "câu bẫy" (bước Sinh & duyệt đầu vào) là TÍCH CHÉO mảng nội dung × kiểu lỗi —
 * không ai gõ tay danh sách này, tự dựng lại mỗi khi tập chủ đề nội dung/kiểu lỗi
 * (2 cột ở bước Chủ đề) đổi. Ô đã có (người dùng từng chỉnh số ở bước sau) giữ
 * nguyên `count`.
 *
 * `count` của catalog là số `distribute()` chia cho CẢ BỘ (nghĩa cũ: "tổng câu bẫy
 * loại này"), còn ô tích chéo là "câu bẫy loại này CHO MỖI mảng nội dung" — lấy
 * THẲNG số catalog làm mặc định mỗi ô thì tổng bị nhân lên theo số mảng nội dung,
 * ăn gấp N lần so với `targetTotal` (N = số mảng nội dung đang chọn). Bản trước vì
 * vậy mặc định cứng 1 cho an toàn — nhưng làm vậy lại hụt theo hướng ngược: ngân
 * sách trục lỗi `distribute()` vừa tính (ví dụ preset "Săn chỗ vỡ" xin 45%) bị bỏ
 * quên gần hết, phần hụt đó dồn sang trục nội dung — đúng lỗi "1 mảng nội dung ôm
 * quá nhiều câu" gặp phải. Cách đúng là CHIA count đó cho N, không phải bỏ về 1.
 */
// Dựng danh sách ô tích chéo từ 2 cột gốc. `keepExisting`=true (tự dựng lại theo
// topicSetSig) giữ nguyên count của ô đã có, chỉ ô MỚI mới lấy default; false (nút
// "Chia đều", một hành động ép tính lại tường minh) ghi đè hết, kể cả ô đã chỉnh tay.
function buildTraps(content, catalog, existingTopics, keepExisting) {
  const existing = keepExisting
    ? new Map(existingTopics.filter((t) => t.axis === 'failure' && t.parentTopic).map((t) => [t.name, t]))
    : new Map();
  return content.flatMap((c) =>
    catalog.map((f) => {
      const name = `${c.name}__${f.name}`;
      const prev = existing.get(name);
      const base = Math.max(1, Math.round((f.count || content.length) / (content.length || 1)));
      return {
        name,
        label: f.label,
        why: f.why,
        axis: 'failure',
        parentTopic: c.name,
        selected: true,
        count: prev ? prev.count : base,
      };
    })
  );
}

const reconcileTraps = (topics) => {
  const content = topics.filter((t) => t.axis !== 'failure' && t.selected);
  const catalog = topics.filter((t) => t.axis === 'failure' && !t.parentTopic && t.selected);
  return [...withoutTraps(topics), ...buildTraps(content, catalog, topics, true)];
};

export default function DataBuilder() {
  const navigate = useNavigate();
  const { slug } = useProject();
  // State của cả wizard nằm trong localStorage theo project: F5 hay đóng tab giữa
  // chừng vẫn mở lại đúng chỗ. Bản chat cũ mất trắng mọi thứ khi refresh.
  const storeKey = `data-builder:${slug}`;
  const [state, setState] = useState(() => {
    try {
      return { ...EMPTY, ...JSON.parse(localStorage.getItem(`data-builder:${slug}`) || '{}') };
    } catch {
      return { ...EMPTY };
    }
  });
  const [targets, setTargets] = useState([]);
  const [models, setModels] = useState([]);
  const [model, setModel] = useState('');
  // AI của khách hàng — chọn ở modal Sinh output trước khi bấm chạy.
  const [connectors, setConnectors] = useState([]);
  const [connectorId, setConnectorId] = useState(
    () => localStorage.getItem(`data-builder-connector:${slug}`) || ''
  );
  const [busy, setBusy] = useState(false);
  // Đồng hồ đếm khi đang gọi LLM. Đo thật: /topics mất ~12s với gpt-4o-mini qua
  // OpenRouter (tài liệu đính kèm không làm chậm thêm — chi phí nằm ở phần model VIẾT
  // ra). 12 giây mà màn hình chỉ hiện "Đang nghĩ…" thì người dùng tưởng treo.
  const [elapsed, setElapsed] = useState(0);
  const [progress, setProgress] = useState(null);
  const [audit, setAudit] = useState(null);
  const [notes, setNotes] = useState([]); // cảnh báo từ backend (tài liệu bị cắt, model bỏ sót…)
  const [error, setError] = useState(null);
  const [creating, setCreating] = useState(false);
  const [sourceModal, setSourceModal] = useState(false);
  const cancelRef = useRef(false);

  const set = (patch) => setState((s) => ({ ...s, ...patch }));

  useEffect(() => {
    localStorage.setItem(storeKey, JSON.stringify(state));
  }, [state, storeKey]);

  useEffect(() => {
    if (connectorId) localStorage.setItem(`data-builder-connector:${slug}`, connectorId);
  }, [connectorId, slug]);

  useEffect(() => {
    const receiveAssistantResult = (event) => {
      if (event.detail?.operation === 'generate_outputs' && Array.isArray(event.detail.updates)) {
        const updates = new Map(
          event.detail.updates.map((update) => [String(update.id), update])
        );
        setState((current) => ({
          ...current,
          items: current.items.map((item) => {
            const update = updates.get(String(item?.id));
            return update ? { ...item, [update.field]: update.value } : item;
          }),
        }));
        if (event.detail.errors?.length) {
          setNotes(event.detail.errors.map((error) => `Gọi AI lỗi: ${error}`));
        }
      }
      if (event.detail?.operation === 'regenerate_inputs' && Array.isArray(event.detail.items)) {
        setState((current) => ({ ...current, items: event.detail.items }));
        setAudit(event.detail.audit || null);
        setNotes(event.detail.warnings || []);
      }
      if ([
        'update_data_builder_draft',
        'suggest_data_builder_topics',
        'clear_data_builder_items',
        'patch_data_builder_item',
        'remove_data_builder_item',
      ].includes(event.detail?.operation)) {
        try {
          const persisted = JSON.parse(localStorage.getItem(storeKey) || '{}');
          setState((current) => ({ ...current, ...persisted }));
          if (event.detail.operation === 'clear_data_builder_items') {
            setAudit(null);
            setProgress(null);
          }
          if (event.detail.operation === 'suggest_data_builder_topics') {
            setNotes(event.detail.warnings || []);
          }
          if (event.detail.operation === 'update_data_builder_draft' && event.detail.patch?.connectorId) {
            setConnectorId(event.detail.patch.connectorId);
          }
        } catch {
          setError('Không đồng bộ được kết quả Evalain vào Data Builder draft.');
        }
      }
    };
    window.addEventListener('assistant:data-builder-result', receiveAssistantResult);
    return () => window.removeEventListener('assistant:data-builder-result', receiveAssistantResult);
  }, [storeKey]);

  // Chữ ký TÊN chủ đề nội dung + catalog kiểu lỗi đang bật — cố ý KHÔNG gồm `count`,
  // để sửa số ở bước Chủ đề không cuốn trôi số đã tự tay chỉnh cho từng ô bẫy ở bước
  // sau. Ô bẫy chỉ dựng lại khi tập chủ đề (thêm/bớt/bật/tắt) thật sự đổi.
  const topicSetSig = state.topics
    .filter((t) => t.selected && !(t.axis === 'failure' && t.parentTopic))
    .map((t) => t.name)
    .sort()
    .join(',');
  useEffect(() => {
    setState((s) => ({ ...s, topics: reconcileTraps(s.topics) }));
    // eslint-disable-next-line react-hooks/exhaustive-deps -- chỉ cần chạy lại theo chữ ký tên
  }, [topicSetSig]);

  useEffect(() => {
    if (!busy) return undefined;
    setElapsed(0);
    const t = setInterval(() => setElapsed((s) => s + 1), 1000);
    return () => clearInterval(t);
  }, [busy]);

  useEffect(() => {
    api.dataBuilderTargets().then(setTargets).catch(() => {});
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
    // AI của khách hàng — bước Sinh output gọi thẳng cái này, không còn xin LLM bịa
    // đáp án chuẩn nữa. Xem `runConnectorOutputs`.
    api.connectors().then(setConnectors).catch(() => {});
  }, []);

  useEffect(() => {
    if (!connectorId && connectors.length) setConnectorId(connectors[0].id);
  }, [connectors, connectorId]);

  // Khuôn item (fields/keyField/outputFields) lấy từ evaluator ĐẦU TIÊN — an toàn vì
  // StepEvaluator.jsx chỉ cho chọn nhóm cùng khuôn, giống cách backend `eval_target.merge`
  // lấy khuôn từ evaluator đầu tiên.
  const target = targets.find((t) => t.code === state.evaluators[0]) || null;
  const fields = target?.item_fields || [];
  const required = fields.filter((f) => f.required).map((f) => f.field);
  const keyField = useMemo(() => {
    for (const n of ['question', 'task', 'conversation']) if (required.includes(n)) return n;
    return 'question';
  }, [required.join(',')]);
  // Trường thuộc pha 2 — khớp đúng cách backend chia (wizard._input_fields/_output_fields).
  // expected_flagged/success_criteria/expected_tools là NHÃN do người soạn test case
  // quyết định trước, không phải thứ suy ra từ câu trả lời của app — nằm ở pha 1
  // (xem field.py: `_input_fields`), sửa tay qua cột "Nhãn" ở bảng Sinh input.
  const inputNames = new Set([
    'question', 'task', 'conversation', 'contexts', 'scope_spec', 'tone_spec',
    'expected_flagged', 'success_criteria', 'expected_tools', 'key_points', 'reference_answer',
  ]);
  const outputFields = fields.filter(
    (f) => !inputNames.has(f.field) && !['id', 'tags', 'must_pass'].includes(f.field)
  );
  // Nhãn cấu trúc (boolean/list) khác `contexts`/`tone_spec`/`scope_spec`: đây là
  // GIÁ TRỊ RIÊNG TỪNG MỤC người soạn phải tự chốt (đúng/sai, tool nào, tiêu chí
  // nào) chứ không phải văn bản mô tả chung cả bộ — đáng có cột riêng để xem/sửa
  // ngay ở bảng Sinh input, không chỉ nằm lẫn trong prompt.
  const labelField = fields.find((f) => LABEL_FIELD_NAMES.has(f.field)) || null;
  // Đếm cả trường KHÔNG bắt buộc: pha 2 là "sinh đáp án cho mỗi đầu vào", chỉ đếm
  // trường bắt buộc thì với evaluator chấm trên response (đáp án chỉ để đối chiếu)
  // con số luôn bằng 0 và nút bị khoá vĩnh viễn.
  const missingOutputs = state.items.filter((it) =>
    outputFields.some((f) => !hasValue(it?.[f.field]))
  ).length;
  // Mục thiếu trường BẮT BUỘC bị `createDataset` lọc bỏ trong im lặng — chặn ở bước
  // sinh đáp án để không ai lưu 40 mục rồi mới phát hiện chỉ có 12 mục vào được bộ.
  const missingRequired = state.items.filter((it) =>
    outputFields.some((f) => f.required && !hasValue(it?.[f.field]))
  ).length;
  // Bước "Sinh output" giờ gọi THẬT AI của khách hàng (connector), không còn là "xin
  // LLM bịa đáp án chuẩn cho evaluator có đọc hay không" nữa — nên chỉ ẩn khi evaluator
  // KHÔNG có field output nào để điền (vd trục an toàn/giọng điệu chấm thẳng câu hỏi),
  // chứ không còn xét field đó có required hay không như bản trước.
  const needsOutputs = outputFields.length > 0;
  // Bước nào bị ẩn khỏi thanh tiến trình VÀ khỏi luồng Tiếp/Quay lại — 'outputs' ẩn khi
  // evaluator không cần output (needsOutputs=false); 'topics'+'inputs' ẩn ở chế độ
  // upload vì input đã có sẵn, không cần AI sinh chủ đề/câu hỏi nữa.
  const stepHidden = (key) => {
    if (key === 'outputs') return !needsOutputs;
    if (key === 'topics' || key === 'inputs') return state.inputMode === 'upload';
    return false;
  };
  const nextStepIndex = (i) => {
    let n = i + 1;
    while (n < STEPS.length && stepHidden(STEPS[n].key)) n += 1;
    return n;
  };
  const prevStepIndex = (i) => {
    let p = i - 1;
    while (p >= 0 && stepHidden(STEPS[p].key)) p -= 1;
    return p;
  };

  // State cũ lưu lại lúc đang ở bước 4 (Sinh đáp án) từ trước khi bước này bị ẩn —
  // đợi targets tải xong (để needsOutputs tính đúng) rồi mới đẩy tiếp, tránh đẩy nhầm
  // lúc target còn null.
  useEffect(() => {
    if (targets.length && state.step === 4 && !needsOutputs) set({ step: 5 });
  }, [targets.length, needsOutputs]);

  // Ngữ cảnh gửi kèm MỌI lượt gọi — không giữ phiên nên phải đủ mỗi lần
  const ctx = () => {
    const byName = new Map(state.topics.map((t) => [t.name, t]));
    // Catalog kiểu lỗi (bước Chủ đề) không tự nó sinh câu nào — bỏ khỏi ngữ cảnh,
    // chỉ đưa chủ đề nội dung + Ô BẪY (tích chéo) THẬT SỰ đi vào bảng chỉ tiêu.
    const live = state.topics.filter(
      (t) => t.selected && (t.axis !== 'failure' || t.parentTopic)
    );
    return {
      evaluators: state.evaluators,
      app_description: state.appDescription || undefined,
      root_topic: state.rootTopic || undefined,
      tone_spec: state.toneSpec || undefined,
      scope_spec: state.scopeSpec || undefined,
      docs: state.docs,
      model: model || undefined,
      // Kèm TRỤC và câu giải thích của từng chủ đề. `spec.topics` chỉ mang {name,n,kind}
      // nên tới lúc sinh thì không còn biết NỘI DUNG chủ đề — và model đoán sai.
      // Ô bẫy ghép nhãn của cả chủ đề cha lẫn kiểu lỗi, để model biết bẫy này thuộc
      // MẢNG NỘI DUNG nào chứ không phải bẫy chung chung.
      topics: live.map((t) => {
        if (!t.parentTopic) return { name: t.name, label: t.label, why: t.why, axis: t.axis };
        const parent = byName.get(t.parentTopic);
        return {
          name: t.name,
          label: `${parent?.label || t.parentTopic} — bẫy: ${t.label}`,
          why: t.why,
          axis: 'failure',
        };
      }),
    };
  };

  const spec = useMemo(() => {
    // Chủ đề nội dung mang số câu THƯỜNG của nó; Ô bẫy (tích chéo, có `parentTopic`)
    // mang số câu bẫy riêng — mỗi ô đi thẳng vào kế hoạch với đúng số của mình, không
    // còn bị san bằng qua distribute() như catalog kiểu lỗi ở bước Chủ đề.
    const content = state.topics.filter((t) => t.axis !== 'failure' && t.selected && t.count > 0);
    const traps = state.topics.filter(
      (t) => t.axis === 'failure' && t.parentTopic && t.selected && t.count > 0
    );
    if (!content.length) return null;
    const p = purposeOf(state.purpose);
    const topics = [
      ...content.map((t) => ({ name: t.name, n: t.count, kind: 'content' })),
      ...traps.map((t) => ({ name: t.name, n: t.count, kind: 'trap' })),
    ];
    const total = topics.reduce((s, t) => s + t.n, 0);
    return {
      total,
      topics,
      difficulty: p.difficulty,
      // Chỉ còn áp cho câu THƯỜNG — trap luôn 100% negative nên không cần suy tỉ lệ
      // negative ngược từ số câu bẫy như trước nữa (xem spec_planning._TRAP_TYPE_MIX).
      type: { single_hop: 100 - p.multiHop, multi_hop: p.multiHop, negative: 0 },
      must_pass_ratio: p.mustPassRatio,
    };
  }, [state.topics, state.purpose]);

  // Snapshot riêng cho Assistant actions. Payload này không đi vào prompt; backend
  // chỉ lưu nó khi model tạo đúng action proposal và user xác nhận.
  useEffect(() => {
    try {
      localStorage.setItem(
        `data-builder-action:${slug}`,
        JSON.stringify({
          spec,
          model: model || undefined,
          wizard: ctx(),
        })
      );
    } catch {
      // Draft quá lớn hoặc storage bị chặn: chat read-only vẫn hoạt động.
    }
  }, [model, slug, spec, state]);

  // ---- các bước có gọi LLM -------------------------------------------------

  async function suggestTopics({ replace = false } = {}) {
    if (!state.rootTopic.trim()) {
      setError('Điền chủ đề tổng ở bước trước đã.');
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const want = topicCounts(state.targetTotal, state.purpose);
      const res = await api.dataBuilderSuggestTopics({
        ...ctx(),
        content_count: want.content,
        failure_count: want.failure,
      });
      const incoming = [...res.content_topics, ...res.failure_topics].map((t) => ({
        ...t,
        name: slugKey(t.name) || slugKey(t.label),
        selected: true,
        count: 0,
      }));
      // Gộp vào danh sách cũ, giữ lựa chọn người dùng đã chỉnh. Khi sinh lại toàn bộ,
      // bắt đầu từ danh sách rỗng để cả catalog lẫn các Ô BẪY cũ đều được thay thế.
      // Bỏ Ô BẪY (tích chéo)
      // khỏi vế đưa cho distribute() — nó không biết phân biệt chúng với catalog kiểu
      // lỗi — nhưng vẫn GIỮ LẠI trong state (nối lại ở dòng dưới), để reconcileTraps
      // còn cái mà đối chiếu, không thì mọi ô bẫy đã chỉnh tay bị đặt lại về mặc định.
      const previous = replace ? [] : withoutTraps(state.topics);
      const byName = new Map(previous.map((t) => [t.name, t]));
      incoming.forEach((t) => byName.has(t.name) || byName.set(t.name, t));
      // Chia lại theo quy mô + cán cân của mục đích, thay vì gán cứng 5 câu mỗi chủ đề
      set({
        topics: [
          ...distribute([...byName.values()], state.targetTotal, state.purpose),
          ...(replace
            ? []
            : state.topics.filter((t) => t.axis === 'failure' && t.parentTopic)),
        ],
      });
      setNotes(res.warnings || []);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function regenerateTopics() {
    const ok = await confirmDialog({
      title: 'Sinh lại toàn bộ chủ đề?',
      message: 'Danh sách chủ đề, số câu đã chỉnh và các ô bẫy hiện tại sẽ bị thay bằng một bộ gợi ý mới.',
      confirmLabel: 'Sinh lại',
    });
    if (ok) await suggestTopics({ replace: true });
  }

  /** Tách 1 chủ đề thành chủ đề con, chèn NGAY DƯỚI chủ đề cha rồi chia lại số câu. */
  async function splitTopic(parent) {
    setBusy(true);
    setError(null);
    try {
      const res = await api.dataBuilderSubtopics({
        ...ctx(),
        parent: { name: parent.name, label: parent.label, axis: parent.axis },
      });
      const base = withoutTraps(state.topics);
      const have = new Set(base.map((t) => t.name));
      const kids = res.subtopics
        .map((t) => ({
          ...t,
          name: slugKey(t.name) || slugKey(t.label),
          parent: parent.name,
          selected: true,
          count: 0,
        }))
        .filter((t) => t.name && !have.has(t.name));
      if (!kids.length) {
        setNotes(['Không tách thêm được chủ đề con nào mới.']);
        return;
      }
      // Cha bỏ chọn: giữ cả cha lẫn con thì cùng một vùng nội dung bị sinh hai lần,
      // và hạn ngạch của cha chồng lên hạn ngạch của các con. Nối lại Ô BẪY cũ (kể cả
      // của chính cha) để reconcileTraps đối chiếu: ô bẫy của cha tự rụng vì cha không
      // còn "selected", ô bẫy của các chủ đề khác giữ nguyên số đã chỉnh tay.
      const next = [];
      base.forEach((t) => {
        if (t.name === parent.name) next.push({ ...t, selected: false }, ...kids);
        else next.push(t);
      });
      set({
        topics: [
          ...distribute(next, state.targetTotal, state.purpose),
          ...state.topics.filter((t) => t.axis === 'failure' && t.parentTopic),
        ],
      });
      setNotes(res.warnings || []);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function runInputs() {
    if (!spec) {
      setError('Chọn ít nhất 1 chủ đề và đặt số câu > 0.');
      return;
    }
    cancelRef.current = false;
    setBusy(true);
    setError(null);
    let acc = state.items;
    try {
      for (let round = 0; round < MAX_ROUNDS && !cancelRef.current; round += 1) {
        // eslint-disable-next-line no-await-in-loop -- lô sau phải biết lô trước sinh gì
        const plan = await api.dataBuilderPlan({ spec, items: acc });
        setAudit(plan.audit);
        setProgress({ have: acc.length, target: plan.spec.total, dropped: progress?.dropped || 0 });
        if (plan.done || !plan.next.length) break;

        let res = null;
        for (let attempt = 0; attempt <= 2 && !cancelRef.current; attempt += 1) {
          try {
            // eslint-disable-next-line no-await-in-loop
            res = await api.dataBuilderInputs({
              ...ctx(), slot: plan.next, spec, have: acc.length,
              existing: acc.map(itemKey),
            });
            break;
          } catch (err) {
            setError(err.message);
            // eslint-disable-next-line no-await-in-loop -- giãn dần, đứt kết nối thường tự khỏi
            if (attempt < 2) await sleep(2000 * (attempt + 1));
          }
        }
        if (!res) break; // hết lượt thử — giữ nguyên phần đã sinh, không mất trắng
        if (!res.added.length) break;
        acc = [...acc, ...res.added];
        set({ items: acc });
        setNotes(res.warnings || []);
        setProgress({ have: acc.length, target: spec.total, dropped: res.stats?.dropped_duplicate || 0 });
      }
      const final = await api.dataBuilderPlan({ spec, items: acc });
      setAudit(final.audit);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function clearAllItems() {
    const ok = await confirmDialog({
      title: 'Xoá tất cả các mục đã sinh?',
      message: `Xoá cả ${state.items.length} mục đầu vào hiện tại — dùng khi cả lô bị gắn sai chủ đề và cần sinh lại từ đầu.`,
      confirmLabel: 'Xoá tất cả',
    });
    if (!ok) return;
    set({ items: [] });
    setAudit(null);
    setProgress(null);
  }

  // Chế độ "Tôi đã có sẵn đầu vào" — item tới từ file người dùng upload (xem
  // UploadInputsPanel.jsx), không phải AI sinh. Chỉ thêm id/tags/must_pass mặc định,
  // giống hệt cách createDataset() gắn id cho item generate — cùng một khuôn dữ liệu.
  //
  // tone_spec/scope_spec là giá trị CHUNG cho cả bộ, gõ ở ô trên cùng bước — pha
  // generate gửi nó cho LLM rồi LLM tự chép vào từng item (xem ctx()); pha upload
  // không có LLM nào chép hộ, nên PHẢI tự gắn ở đây, không thì evaluator nào cần
  // 2 field này sẽ luôn thiếu, mọi dòng import bị createDataset() âm thầm loại bỏ.
  function importInputRows(rows) {
    if (!rows.length) return;
    const base = state.items.length;
    const shared = {};
    if (fields.some((f) => f.field === 'tone_spec') && state.toneSpec) shared.tone_spec = state.toneSpec;
    if (fields.some((f) => f.field === 'scope_spec') && state.scopeSpec) shared.scope_spec = state.scopeSpec;
    const added = rows.map((item, i) => ({
      id: `g${String(base + i + 1).padStart(3, '0')}`,
      tags: { topic: '', difficulty: '', type: '' },
      must_pass: false,
      ...shared,
      ...item,
    }));
    set({ items: [...state.items, ...added] });
    toast.success(`Đã nhập ${added.length} mục từ file`);
  }

  // Sinh output = gọi THẬT AI của khách hàng (connector), không xin LLM bịa đáp án
  // chuẩn nữa — đúng luồng: sinh input → app khách hàng trả lời → evaluator chấm câu
  // trả lời THẬT đó. Một lượt gọi duy nhất: mỗi mục là 1 request HTTP xử lý ở backend,
  // không cần vòng lặp "lô" như pha LLM (không có giới hạn số câu mỗi lượt trả).
  async function runConnectorOutputsFor(targetItems) {
    if (!connectorId) {
      setError('Chọn AI của khách hàng (connector) trước đã.');
      return;
    }
    if (!targetItems.length) return;
    cancelRef.current = false;
    setBusy(true);
    setError(null);
    try {
      const res = await api.dataBuilderConnectorOutputs({
        ...ctx(), connector_id: connectorId, items: targetItems,
      });
      const byId = new Map(res.items.map((it) => [it.id, it]));
      const acc = state.items.map((it) => byId.get(it.id) || it);
      set({ items: acc });
      if (res.errors?.length) {
        setNotes(res.errors.map((e) => `Gọi AI lỗi ở mục ${e}`));
      }
      if (spec) setAudit((await api.dataBuilderPlan({ spec, items: acc })).audit);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  function runConnectorOutputs() {
    const pending = state.items.filter((it) =>
      outputFields.some((f) => !hasValue(it?.[f.field]))
    );
    return runConnectorOutputsFor(pending);
  }

  // Gọi lại AI cho TOÀN BỘ mục, kể cả mục đã có output — dùng khi app khách hàng đã
  // đổi (sửa prompt, đổi model…) và muốn chụp lại baseline mới, hoặc nghi ngờ output
  // cũ sai. Ghi đè output cũ nên phải hỏi trước, không lùi lại được.
  async function regenerateOutputs() {
    const ok = await confirmDialog({
      title: 'Sinh lại output cho toàn bộ mục?',
      message: `Gọi lại AI của khách hàng cho cả ${state.items.length} mục, GHI ĐÈ output đã có — kể cả mục đã lưu/duyệt trước đó. Không hoàn tác được.`,
      confirmLabel: 'Sinh lại toàn bộ',
    });
    if (!ok) return;
    await runConnectorOutputsFor(state.items);
  }

  // ---- tài liệu ------------------------------------------------------------

  async function confirmSources(names) {
    setSourceModal(false);
    try {
      const loaded = await Promise.all(
        names.map(async (name) => {
          const text = await (await fetch(api.dataSourceFileUrl(name))).text();
          return { name, content: text.slice(0, MAX_DOC_CHARS), cut: text.length > MAX_DOC_CHARS };
        })
      );
      const cut = loaded.filter((d) => d.cut).map((d) => d.name);
      if (cut.length) {
        setNotes((n) => [
          ...n,
          `${cut.join(', ')} dài hơn ${MAX_DOC_CHARS.toLocaleString()} ký tự — chỉ dùng phần đầu.`,
        ]);
      }
      const map = new Map(state.docs.map((d) => [d.name, d]));
      loaded.forEach((d) => map.set(d.name, { name: d.name, content: d.content }));
      set({ docs: [...map.values()] });
    } catch (e) {
      setError(`Không đọc được data source: ${e.message}`);
    }
  }

  // ---- lưu -----------------------------------------------------------------

  function download() {
    const url = URL.createObjectURL(
      new Blob([JSON.stringify(state.items, null, 2)], { type: 'application/json' })
    );
    const a = Object.assign(document.createElement('a'), { href: url, download: 'dataset.json' });
    a.click();
    URL.revokeObjectURL(url);
  }

  // Lưu ra Dataset (generic, /datasets/import) — KHÔNG còn lưu vào Golden Dataset
  // riêng nữa. Bộ sinh ra ở đây dùng chung một chỗ với dataset upload tay: cùng bảng,
  // cùng chỗ chấm offline eval, map input/output/expected ở bước Eval setup như mọi
  // dataset khác — khỏi phải duy trì hai hệ lưu trữ song song cho cùng một khái niệm.
  async function createDataset() {
    const ready = state.items.filter((it) => required.every((f) => hasValue(it?.[f])));
    if (!ready.length) return;
    setCreating(true);
    setError(null);
    const name = state.dsName.trim() || `Dataset — ${target?.name || 'Data Builder'}`;
    try {
      const rows = ready.map((it, i) => {
        const { id, tags, ...rest } = it;
        return {
          id: id || `g${String(i + 1).padStart(3, '0')}`,
          ...rest,
          // Tags phẳng ra thành cột riêng — dataset generic không có khái niệm
          // "metadata" lồng nhau, mọi cột đều ngang hàng để map role ở Eval setup.
          topic: tags?.topic || '',
          difficulty: tags?.difficulty || '',
          type: tags?.type || '',
        };
      });
      const columns = [...new Set(rows.flatMap((r) => Object.keys(r)))];
      const res = await api.importDataset({
        name,
        tags: [...new Set(ready.map((it) => it?.tags?.topic).filter(Boolean))],
        columns,
        rows,
        source_file: 'data-builder',
      });
      toast.success(`Đã tạo Draft dataset "${res.name}" — ${rows.length} mục`);
      // Dữ liệu đã an toàn nằm trong Dataset vừa tạo — làm mới luôn draft Data
      // Builder (khác reset() thủ công không cần hỏi lại, vì đây không phải xoá mất
      // gì, chỉ dọn chỗ cho lượt build tiếp theo).
      setState({ ...EMPTY });
      setAudit(null);
      setProgress(null);
      setNotes([]);
      navigate(`/projects/${slug}/runs/datasets/${res.code}`);
    } catch (err) {
      setError(err.message);
    } finally {
      setCreating(false);
    }
  }

  // ---- điều hướng ----------------------------------------------------------

  const blocked = [
    !state.evaluators.length && 'Chọn ít nhất một evaluator',
    state.inputMode === 'upload'
      ? !state.items.length && 'Nhập ít nhất 1 dòng dữ liệu'
      : (!state.rootTopic.trim() && 'Điền chủ đề tổng') ||
        // Chặn ngay ở đây thay vì để tới bước 4 mới báo lỗi 422 từ generate.py —
        // đỡ tốn công user đi qua cả bước Chủ đề rồi mới biết phải quay lại.
        (required.includes('contexts') &&
          !state.docs.length &&
          'Dán ít nhất 1 tài liệu tham chiếu — evaluator này bắt buộc cần contexts'),
    !spec && 'Chọn chủ đề và đặt số câu',
    !state.items.length && 'Sinh ít nhất 1 mục',
    missingRequired > 0 &&
      `${missingRequired} mục còn thiếu ${outputFields
        .filter((f) => f.required)
        .map((f) => f.field)
        .join('/')} — lưu bộ sẽ bị loại`,
    null,
  ][state.step];

  async function reset() {
    const ok = await confirmDialog({
      title: 'Làm lại từ đầu?',
      message: `Xoá toàn bộ tiến trình hiện tại${state.items.length ? `, gồm ${state.items.length} mục đã sinh` : ''}.`,
      confirmLabel: 'Làm lại',
    });
    if (!ok) return;
    setState({ ...EMPTY });
    setAudit(null);
    setProgress(null);
    setNotes([]);
  }

  // KHÔNG dùng ds-page-shell/builder-page ở đây: chúng đặt height:100% + flex column cho
  // khung chat cũ, khiến panel bị co lại, nội dung tràn ra ngoài khung trắng và thanh
  // điều hướng vẽ đè lên các thẻ — vùng bị đè thì bấm không ăn.
  return (
    <div className="page-shell p4-page wiz-page">
      <PageHeader
        breadcrumbs={[{ label: "Data" }]}
        title="Data Builder"
        subtitle="Chọn loại eval → bối cảnh → chủ đề → sinh dữ liệu → nghiệm thu."
        description="Cấu trúc mỗi mục do evaluator quyết định."
      />

      <div className="wiz-steps">
        {(() => {
          // Đánh số liên tục theo bước ĐANG HIỂN THỊ, không theo index gốc trong STEPS —
          // ẩn bước 5 (outputs) mà vẫn hiện "1 2 3 4 6 7" thì trông như thiếu 1 bước.
          let shown = 0;
          return STEPS.map((s, i) => {
            if (stepHidden(s.key)) return null;
            shown += 1;
            return (
              <button
                className={`wiz-step${i === state.step ? ' is-on' : ''}${i < state.step ? ' is-done' : ''}`}
                disabled={i > state.step}
                key={s.key}
                type="button"
                onClick={() => set({ step: i })}
              >
                <span className="wiz-step-no">{i < state.step ? '✓' : shown}</span>
                {s.label}
              </button>
            );
          });
        })()}
        <div className="wiz-steps-right">
          <ModelSelect disabled={busy} models={models} value={model} onChange={setModel} />
          <button className="secondary-button" type="button" onClick={reset}>
            Làm lại
          </button>
        </div>
      </div>

      {(error || notes.length > 0) && (
        <div className="wiz-notes">
          {error && <p role="alert" className="wiz-error">{error}</p>}
          {notes.map((n) => (
            <p className="muted" key={n}>⚠ {n}</p>
          ))}
        </div>
      )}

      {/* CÙNG một khung panel cho cả 6 bước → kích thước khung đồng nhất, không nhảy khi
          chuyển bước. Bước 1 tự chia 2 cột danh-sách|mô-tả; viền/nền của cột đã bỏ trong
          CSS (.wiz-panel .wiz-col) để không lồng hộp trong hộp. */}
      <section className="workspace-panel wiz-panel">
        {state.step === 0 && (
          <StepEvaluator
            // Mốc khoá là ĐÃ SINH MỤC, không phải "đã qua bước 4". Qua bước 4 mà chưa
            // sinh gì thì chưa có dữ liệu nào để hỏng, quay lại đổi trục vẫn an toàn —
            // và đó mới là lý do chính đáng nhất để người ta bấm về bước 1.
            lockedBy={state.items.length}
            targets={targets}
            value={state.evaluators}
            onChange={(codes) => set({ evaluators: codes })}
          />
        )}
        {state.step === 1 && (
          <StepContext
            itemsCount={state.items.length}
            keyField={keyField}
            labelField={labelField}
            target={target}
            value={state}
            onAddSource={() => setSourceModal(true)}
            onChange={(v) => set(v)}
            onDropDoc={(name) => set({ docs: state.docs.filter((d) => d.name !== name) })}
            onImportRows={importInputRows}
          />
        )}
        {state.step === 2 && (
          <StepTopics
            busy={busy}
            elapsed={elapsed}
            targetTotal={state.targetTotal}
            // 2 cột gốc (nội dung / catalog kiểu lỗi) vẫn y như trước — Ô BẪY (tích chéo)
            // truyền riêng qua `traps`, StepTopics tự vẽ lưới chỉnh số dưới mỗi thẻ kiểu
            // lỗi đã chọn, không lẫn vào 2 cột chính.
            topics={withoutTraps(state.topics)}
            traps={state.topics.filter((t) => t.axis === 'failure' && t.parentTopic)}
            onTrapCount={(name, n) =>
              set({
                topics: state.topics.map((t) => (t.name === name ? { ...t, count: n } : t)),
              })
            }
            onAdd={(axis, label) =>
              set({
                topics: [
                  ...state.topics,
                  { name: slugKey(label), label, why: '', axis, selected: true, count: 0 },
                ],
              })
            }
            // StepTopics chỉ biết về bản đã lọc — ghép lại với Ô bẫy đang có trong state
            // trước khi lưu, không thì mỗi lần sửa ở bước này là mất sạch ô bẫy đã chỉnh.
            onChange={(topics) =>
              set({
                topics: [
                  ...topics,
                  ...state.topics.filter((t) => t.axis === 'failure' && t.parentTopic),
                ],
              })
            }
            onRedistribute={() => {
              const base = distribute(withoutTraps(state.topics), state.targetTotal, state.purpose);
              const content = base.filter((t) => t.axis !== 'failure' && t.selected);
              const catalog = base.filter((t) => t.axis === 'failure' && t.selected);
              set({
                topics: [...base, ...buildTraps(content, catalog, [], false)],
              });
            }}
            onSplit={splitTopic}
            onSuggest={suggestTopics}
            onRegenerate={regenerateTopics}
            onTarget={(targetTotal) => set({ targetTotal })}
          />
        )}
        {(state.step === 3 || state.step === 4) && (
          <StepTable
            busy={busy}
            connectorId={connectorId}
            connectors={connectors}
            elapsed={elapsed}
            items={state.items}
            keyField={keyField}
            labelField={labelField}
            missingOutputs={missingOutputs}
            needsOutputs={needsOutputs}
            outputFields={outputFields}
            phase={state.step === 3 ? 'inputs' : 'outputs'}
            progress={progress}
            topics={state.topics}
            onCancel={() => {
              cancelRef.current = true;
            }}
            onClearAll={clearAllItems}
            onConnector={setConnectorId}
            onGenerateInputs={runInputs}
            onGenerateOutputs={runConnectorOutputs}
            onPatch={(id, patch) =>
              set({ items: state.items.map((it) => (it.id === id ? { ...it, ...patch } : it)) })
            }
            onRegenerateOutputs={regenerateOutputs}
            onRemove={(id) => set({ items: state.items.filter((it) => it.id !== id) })}
          />
        )}
        {state.step === 5 && (
          <StepReview
            audit={audit}
            creating={creating}
            items={state.items}
            keyField={keyField}
            name={state.dsName}
            needsOutputs={needsOutputs}
            purpose={state.purpose}
            required={required}
            onCreate={createDataset}
            onDownload={download}
            onName={(v) => set({ dsName: v })}
          />
        )}
      </section>

      <div className="wiz-nav">
        <button
          className="secondary-button"
          disabled={state.step === 0}
          type="button"
          onClick={() => set({ step: prevStepIndex(state.step) })}
        >
          ← Quay lại
        </button>
        {state.step < STEPS.length - 1 && (
          <button
            className="primary-button"
            disabled={!!blocked || busy}
            title={blocked || ''}
            type="button"
            onClick={() => set({ step: nextStepIndex(state.step) })}
          >
            {blocked || `Tiếp: ${STEPS[nextStepIndex(state.step)].label}`} →
          </button>
        )}
      </div>

      {sourceModal && (
        <AddDataSourceModal
          initial={state.docs.map((d) => d.name)}
          onClose={() => setSourceModal(false)}
          onConfirm={confirmSources}
        />
      )}
    </div>
  );
}
