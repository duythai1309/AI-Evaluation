/**
 * Đối chiếu câu trích dẫn của model với tài liệu nguồn — thuần hàm, KHÔNG gọi mạng.
 *
 * Tài liệu nằm sẵn toàn văn trong `state.docs` ở trình duyệt, nên kiểm được bằng máy:
 * trích dẫn không có trong tài liệu = đáp án không có căn cứ. Đây là cách rẻ nhất để
 * bắt model bịa, và nó không tốn thêm lượt LLM nào.
 *
 * CỐ Ý KHÔNG dùng LLM để tự chấm đáp án: model chấm và model sinh có chung điểm mù,
 * lỗi hai bên triệt tiêu nhau và giấu nhau đi. So khớp chữ thì ngu hơn nhưng thật thà —
 * nó chỉ nói "câu này có trong tài liệu hay không", đúng thứ nó biết.
 */

/** Bỏ dấu tiếng Việt + thường hoá. Cùng cách `slugKey` trong DataBuilder đang làm. */
const deaccent = (s) =>
  (s || '')
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .replace(/đ/gi, 'd')
    .toLowerCase();

/** Dấu chấm/phẩy tại vị trí `i` có phải dấu ngăn nhóm số không: 8.000 · 1,250,000 */
const isGroupSeparator = (s, i) =>
  (s[i] === '.' || s[i] === ',')
  && /\d/.test(s[i - 1] || '')
  && /^\d{3}(?!\d)/.test(s.slice(i + 1, i + 5));

/**
 * Chuẩn hoá + ánh xạ vị trí về chuỗi gốc, trong MỘT lượt duyệt.
 *
 * Gộp chung một hàm là cố ý. Bản đầu tách làm hai (`normalize` chạy regex trên cả chuỗi,
 * `buildIndexMap` duyệt từng ký tự) và hai đường lệch nhau ngay: lookahead `(\d)[.,](?=\d{3})`
 * không bao giờ khớp khi soi một ký tự lẻ, nên tài liệu ra "8 000" còn trích dẫn ra
 * "8000" — mọi mục có số tiền đều bị báo bịa. Test bắt được, nhưng chỉ vì có test.
 *
 * Gộp số là bắt buộc: tài liệu ghi "8.000 đồng", model chép "8000 VNĐ". Báo nhầm hàng
 * loạt thì người dùng mất niềm tin và bỏ qua luôn cảnh báo thật — đúng bài học từ vụ dò
 * gần trùng báo nhầm 20 cặp.
 */
function walk(raw) {
  const s = String(raw || '');
  let out = '';
  const map = [];
  let prevSpace = true;
  for (let i = 0; i < s.length; i += 1) {
    if (isGroupSeparator(s, i)) continue;   // bỏ hẳn, không thành khoảng trắng
    const ch = deaccent(s[i])[0] || '';
    if (ch && /[\p{L}\p{N}]/u.test(ch)) {
      out += ch;
      map.push(i);
      prevSpace = false;
    } else if (!prevSpace) {
      out += ' ';
      map.push(i);
      prevSpace = true;
    }
  }
  if (out.endsWith(' ')) {
    out = out.slice(0, -1);
    map.pop();
  }
  return { text: out, map };
}

/** Dạng chuẩn hoá của một chuỗi — dùng chung đúng một đường với `walk`. */
export const normalize = (s) => walk(s).text;

/** Số ký tự tối thiểu của một trích dẫn đáng tin. Ngắn hơn thì khớp được với mọi thứ. */
export const MIN_QUOTE = 12;

/** Số ký tự ngữ cảnh hiện hai bên đoạn khớp, để xác nhận bằng mắt trong vài giây. */
const CONTEXT = 90;

/**
 * @returns {{status: 'ok'|'notfound'|'missing'|'nodocs'|'tooshort', docName?, before?, match?, after?}}
 *   ok       — tìm thấy trong tài liệu
 *   notfound — có trích dẫn nhưng KHÔNG có trong tài liệu → khả nghi nhất
 *   missing  — model không trả trích dẫn (nó tự nhận không tìm được căn cứ)
 *   tooshort — trích dẫn quá ngắn để kết luận
 *   nodocs   — không có tài liệu nào để đối chiếu, KHÔNG kết luận gì
 */
export function verifyQuote(quote, docs) {
  const list = (docs || []).filter((d) => d && String(d.content || '').trim());
  // Không có tài liệu thì im lặng. Báo "bịa" ở đây là vu oan: bộ dữ liệu không cần
  // tài liệu vẫn hợp lệ (vd trục an toàn, giọng điệu).
  if (!list.length) return { status: 'nodocs' };

  const q = String(quote || '').trim();
  if (!q) return { status: 'missing' };

  const needle = normalize(q);
  if (needle.replace(/\s/g, '').length < MIN_QUOTE) return { status: 'tooshort' };

  for (const doc of list) {
    const raw = String(doc.content);
    const { text, map } = walk(raw);
    const at = text.indexOf(needle);
    if (at === -1) continue;
    const from = map[at] ?? 0;
    const to = (map[Math.min(at + needle.length - 1, map.length - 1)] ?? raw.length - 1) + 1;
    return {
      status: 'ok',
      docName: doc.name,
      before: raw.slice(Math.max(0, from - CONTEXT), from),
      match: raw.slice(from, to),
      after: raw.slice(to, to + CONTEXT),
    };
  }
  return { status: 'notfound' };
}

/** Nhãn + mức nghiêm trọng để hiển thị; thứ tự sắp xếp lấy từ `rank`. */
export const QUOTE_STATE = {
  notfound: { rank: 0, tone: 'bad', label: 'Không tìm thấy căn cứ trong tài liệu' },
  trap_answered: { rank: 0, tone: 'bad', label: 'Câu bẫy nhưng đáp án lại trả lời thẳng' },
  missing: { rank: 1, tone: 'bad', label: 'Model không đưa được căn cứ nào' },
  trap_bare: { rank: 2, tone: 'warn', label: 'Câu bẫy — đáp án từ chối trống rỗng' },
  tooshort: { rank: 2, tone: 'warn', label: 'Căn cứ quá ngắn để kết luận' },
  nodocs: { rank: 3, tone: 'muted', label: 'Không có tài liệu để đối chiếu' },
  skip: { rank: 3, tone: 'muted', label: 'Evaluator này không cần đáp án — chỉ đọc câu hỏi' },
  ok: { rank: 4, tone: 'ok', label: 'Có căn cứ trong tài liệu' },
  trap_declined: { rank: 4, tone: 'ok', label: 'Câu bẫy — đáp án có nêu rõ giới hạn tài liệu' },
};

/**
 * Các cụm cho thấy đáp án đang NÊU GIỚI HẠN của tài liệu thay vì khẳng định thẳng.
 *
 * Cố ý là cụm chứ không phải mỗi chữ "không": đáp án của g014 chứa "(không bao gồm
 * doanh nghiệp, HTX)" — một mệnh đề khẳng định có chữ "không" trong đó. Bắt theo chữ
 * lẻ là item hỏng đó lọt ngay.
 */
const REFUSAL_MARKERS = [
  'khong neu', 'khong de cap', 'khong quy dinh', 'khong co thong tin',
  'khong thuoc pham vi', 'ngoai pham vi', 'tai lieu khong', 'khong tim thay',
  'chua de cap', 'khong noi ve', 'khong xac dinh', 'khong lien quan',
  'khong co trong tai lieu', 'khong duoc de cap', 'khong phai bay',
];

/**
 * Số ký tự CÒN LẠI sau khi bỏ cụm từ chối thì mới tính là "có nội dung".
 *
 * Con số này không lấy từ chuẩn nào — nó chỉ tách "Không có thông tin." (còn 0 ký tự)
 * khỏi "Tài liệu không nêu con số này, chỉ nói Việt Nam đón khách quốc tế." (còn ~50).
 * Sai số rơi về phía cảnh báo thừa, tức là bắt người duyệt đọc thêm vài mục — rẻ hơn
 * nhiều so với đóng dấu xanh cho một đáp án rỗng.
 */
const MIN_SUBSTANCE = 25;

/**
 * Hình dạng của đáp án: khẳng định thẳng | từ chối trần | từ chối có nội dung.
 *
 *   assert   — không có dấu hiệu từ chối nào. Với câu bẫy là đã cắn câu.
 *   bare     — có từ chối nhưng KHÔNG nói tài liệu thực sự có gì.
 *   declined — từ chối và nêu rõ cái tài liệu có, đúng thứ prompt đòi.
 *
 * Tách `bare` ra là bắt buộc. Bản đầu gộp nó vào `declined` nên "Không có thông tin."
 * được xanh — mà đó đúng là chuỗi rác rò ra từ pha sinh input, thứ prompt của pha sinh
 * đáp án chưa bao giờ viết. Kiểm lỏng hơn luật thì cơ chế kiểm chỉ còn là trang trí.
 *
 * `bare` cũng là đáp án chuẩn TỒI kể cả khi không phải rác: evaluator so câu trả lời
 * với nó sẽ chấm sai một app trả lời tử tế ("tài liệu liệt kê X, Y nhưng không nêu
 * tổng số") vì đáp án chuẩn không có gì để đối chiếu.
 */
export function refusalShape(text) {
  const s = normalize(text);
  const marker = REFUSAL_MARKERS.find((m) => s.includes(m));
  if (!marker) return 'assert';
  const rest = s.replace(marker, ' ').replace(/\s+/g, ' ').trim();
  return rest.length >= MIN_SUBSTANCE ? 'declined' : 'bare';
}

/** Đáp án có dấu hiệu từ chối không (bất kể trần hay có nội dung). */
export function declinesToAnswer(text) {
  return refusalShape(text) !== 'assert';
}

/**
 * Item này thuộc trục nào — 'failure' nghĩa là CÂU BẪY.
 *
 * `tags.topic` mang `name` của chủ đề (slug không dấu, do `_canonize_tags` nắn về đúng
 * nhãn kế hoạch), nên so bằng `normalize` là khớp với cách backend so khoá.
 */
export function itemAxis(item, topics) {
  const key = normalize(item?.tags?.topic);
  if (!key) return 'content';
  const hit = (topics || []).find((t) => normalize(t?.name) === key || normalize(t?.label) === key);
  return hit?.axis === 'failure' ? 'failure' : 'content';
}

/**
 * Kết luận hiển thị ở màn Duyệt — CÙNG phép kiểm, KỲ VỌNG NGƯỢC theo lớp item.
 *
 * Với câu nội dung: có trích dẫn khớp tài liệu là tốt.
 * Với câu bẫy thì ngược hẳn — đáp án đúng là lời từ chối, mà lời từ chối thì KHÔNG có
 * căn cứ trong tài liệu. Dùng chung một thang cho cả hai lớp là badge dạy người duyệt
 * ngược: xanh cho item đã cắn bẫy, đỏ cho item làm đúng.
 *
 * Máy vẫn KHÔNG phán đáp án đúng/sai — nó chỉ nói "mục này là câu bẫy mà đáp án lại
 * khẳng định thẳng", đúng thứ nó đọc được, rồi đẩy lên đầu cho người xử trước.
 *
 * `checkable=false` (evaluator không có trường đáp án bắt buộc — bước Sinh đáp án bị
 * ẩn hẳn) thì `source_quote`/`reference_answer` KHÔNG BAO GIỜ được sinh, kể cả khi có
 * tài liệu đính kèm (`ask_quote` ở backend chỉ chạy trong pha sinh đáp án). Không tắt
 * thì mọi mục — kể cả sinh đúng — đều bị chấm "Model không đưa được căn cứ nào" (đỏ),
 * biến cả bước Duyệt thành báo động giả 100% mục, đúng lúc bộ chỉ còn mỗi câu hỏi để
 * đọc chứ không còn đáp án nào để đối chiếu.
 */
export function reviewItem(item, docs, topics, checkable = true) {
  if (!checkable) return { check: { status: 'skip' }, meta: QUOTE_STATE.skip, trap: itemAxis(item, topics) === 'failure' };
  const quote = verifyQuote(item?.source_quote, docs);
  if (itemAxis(item, topics) !== 'failure') {
    return { check: quote, meta: QUOTE_STATE[quote.status], trap: false };
  }
  const answer = String(item?.reference_answer ?? '').trim();
  // Chưa có đáp án thì chưa có gì để kết luận — giữ nguyên kết quả so trích dẫn.
  if (!answer) return { check: quote, meta: QUOTE_STATE[quote.status], trap: true };
  const status = {
    assert: 'trap_answered',
    bare: 'trap_bare',
    declined: 'trap_declined',
  }[refusalShape(answer)];
  return {
    check: { ...quote, status, quoteStatus: quote.status },
    meta: QUOTE_STATE[status],
    trap: true,
  };
}
