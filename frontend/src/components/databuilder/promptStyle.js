/**
 * Đo xem câu hỏi trong bộ nghe giống người gõ hay giống máy viết — thuần hàm, KHÔNG LLM.
 *
 * Vì sao phải ĐO chứ không chỉ dặn trong prompt: cả luồng Data Builder đã dính đúng một
 * bệnh nhiều lần — cơ chế kiểm nói "đạt" cho thứ nó chưa từng kiểm. Nhét thêm vài dòng
 * "viết tự nhiên" vào prompt rồi thôi thì không ai biết nó có ăn thua không, và lần sau
 * lại có người mở bộ dữ liệu ra hỏi "sao nghe AI quá".
 *
 * CỐ Ý KHÔNG chấm điểm tổng và KHÔNG đặt ngưỡng đạt/không đạt. Không có con số "đúng"
 * cho độ tự nhiên, và bịa ra một ngưỡng thì nó sẽ được tin như thật. Ba chỉ số này chỉ
 * mô tả bộ đang có hình dạng gì, để so TRƯỚC/SAU khi đổi prompt.
 */
import { normalize } from './verifyQuote.js';

/**
 * Cụm LỘ TÁC GIẢ — mục tiêu là 0, không phải "hiếm".
 *
 * Hai họ, cùng một lý do: không người dùng nào sinh ra được chúng.
 *   - "theo tài liệu" / "dựa trên tài liệu": người dùng KHÔNG BIẾT là có tài liệu nào
 *     để mà theo. Câu này chỉ có thể do người đang cầm tài liệu viết ra.
 *   - "hãy trình bày" / "hãy liệt kê": giọng đề thi, giọng ra lệnh cho model.
 *   - "với con số cụ thể": đang dặn app trả lời ở dạng nào — đó là việc của rubric,
 *     không phải của người hỏi.
 *
 * Viết dạng đã bỏ dấu để khớp cả khi model gõ thiếu dấu.
 */
export const AUTHOR_TELLS = [
  'theo tai lieu', 'dua tren tai lieu', 'can cu vao tai lieu', 'theo noi dung tai lieu',
  'trong tai lieu tren', 'voi con so cu the', 'neu ro va day du',
  'hay trinh bay', 'hay liet ke', 'hay neu', 'hay mo ta', 'hay giai thich',
  'hay xac dinh', 'hay phan tich',
];

/**
 * Cụm LỊCH SỰ — nên HIẾM, KHÔNG nên bằng 0.
 *
 * Người thật có dùng: người lớn tuổi, người quen viết đơn từ, người hỏi cơ quan nhà
 * nước. Quét sạch chúng là đẩy bộ dữ liệu sang một kiểu không-thật khác — bộ mà ai
 * cũng cộc lốc thì cũng xa lưu lượng thật y như bộ mà ai cũng trang trọng.
 *
 * Nên chỉ số này KHÔNG có mục tiêu 0. Nó chỉ báo tỷ lệ để mình nhìn mà cân.
 */
export const POLITE_MARKERS = [
  'xin hoi', 'xin cho biet', 'cho toi hoi', 'cho toi biet', 'cho em hoi',
  'vui long', 'lam on', 'hay cho biet', 'ban co the cho biet', 'kinh mong',
];

/**
 * Chủ ngữ HÀNH CHÍNH — thứ phải về 0.
 *
 * "Người yêu cầu cấp bản sao trích lục hộ tịch có cần nộp phí không?" là câu thật do
 * feature sinh ra. Không ai hỏi về CHÍNH MÌNH ở ngôi thứ ba: người cần giấy sẽ hỏi
 * "tôi có phải nộp phí không". Ngôi thứ ba kiểu này là giọng của người SOẠN văn bản,
 * và nó lọt qua cả `authorTells` lẫn `politeHits` nên trước đây không chỉ số nào thấy.
 *
 * Danh sách cố ý HẸP, chỉ các cụm gần như chắc chắn là chủ ngữ hành chính. "cá nhân",
 * "tổ chức" đứng một mình thì người thật vẫn dùng ("em làm cho tổ chức phi lợi nhuận"),
 * nên chỉ bắt khi chúng đi thành cặp.
 */
export const BUREAU_SUBJECTS = [
  'nguoi yeu cau', 'nguoi dang ky', 'nguoi nop ho so', 'nguoi su dung dat',
  'nguoi co yeu cau', 'nguoi thuc hien', 'cong dan', 'chu the',
  'ca nhan to chuc', 'to chuc ca nhan', 'ca nhan va to chuc', 'doi tuong thuc hien',
];

/** Chủ ngữ hành chính tìm thấy trong một câu. */
export function bureauSubjects(text) {
  const s = normalize(text);
  return BUREAU_SUBJECTS.filter((m) => s.includes(m));
}

/**
 * Cụm thuật ngữ dài bị lặp lại nhiều câu nhất trong cả bộ — dấu chép tên tài liệu.
 *
 * Đo trên bộ 8 câu thật: 6/8 câu chứa đủ "bản sao trích lục hộ tịch". Người thật gọi tắt
 * theo cách họ biết ("trích lục", "sổ đỏ"); nhắc đủ cụm chính thức ở gần như mọi câu chỉ
 * xảy ra khi người viết đang NHÌN vào tài liệu.
 *
 * Vì sao `echoRatio` không bắt được: nó cần `source_quote`, mà ở pha sinh input thì chưa
 * có đáp án nên chưa có trích dẫn — nó luôn báo "chưa đo được 0/N". Chỉ số này chỉ cần
 * bản thân các câu hỏi nên đo được ngay từ bước 4, đúng lúc còn xoá lại được không tốn gì.
 *
 * Đếm theo SỐ CÂU chứa cụm, không phải số lần xuất hiện: một câu lặp cụm ba lần vẫn chỉ
 * là một câu, còn cụm rải đều khắp bộ mới là bệnh.
 */
export function repeatedTerm(texts, size = 4) {
  const list = (texts || []).map((t) => normalize(t).split(' ').filter(Boolean));
  /** Bao nhiêu CÂU chứa cụm này (không phải bao nhiêu lần xuất hiện). */
  const docCount = (gram) => {
    const s = ` ${gram} `;
    return list.filter((w) => ` ${w.join(' ')} `.includes(s)).length;
  };

  const tally = new Map();
  list.forEach((w) => {
    // Set: cùng một cụm lặp trong MỘT câu chỉ tính một lần.
    new Set(w.slice(0, Math.max(0, w.length - size + 1)).map((_, i) => w.slice(i, i + size).join(' ')))
      .forEach((g) => tally.set(g, (tally.get(g) || 0) + 1));
  });

  let best = null;
  tally.forEach((count, text) => {
    if (count > 1 && (!best || count > best.count)) best = { text, count };
  });
  if (!best) return null;

  // NỚI cụm ra hai đầu chừng nào SỐ CÂU chứa nó không đổi. Không nới thì cửa sổ 4 âm
  // tiết cắt ngang thuật ngữ và trả về "cap ban sao trich" — đúng số nhưng đọc lên
  // chẳng ai hiểu là đang nói cụm nào, mà chỉ số này tồn tại để người ta ĐỌC rồi sửa.
  const words = best.text.split(' ');
  const src = list.find((w) => ` ${w.join(' ')} `.includes(` ${best.text} `)) || [];
  const at = src.findIndex((_, i) => src.slice(i, i + words.length).join(' ') === best.text);
  let [lo, hi] = [at, at + words.length];
  for (;;) {
    const left = lo > 0 && docCount(src.slice(lo - 1, hi).join(' ')) === best.count;
    const right = hi < src.length && docCount(src.slice(lo, hi + 1).join(' ')) === best.count;
    if (left) lo -= 1;
    else if (right) hi += 1;
    else break;
  }
  return { text: src.slice(lo, hi).join(' '), count: best.count };
}

/** Cụm lộ tác giả tìm thấy trong một câu — thứ phải bằng 0. */
export function authorTells(text) {
  const s = normalize(text);
  return AUTHOR_TELLS.filter((m) => s.includes(m));
}

/** Cụm lịch sự tìm thấy — thứ nên hiếm chứ không nên tuyệt chủng. */
export function politeHits(text) {
  const s = normalize(text);
  return POLITE_MARKERS.filter((m) => s.includes(m));
}

/** Số âm tiết — tiếng Việt đơn âm nên đếm theo khoảng trắng là xấp xỉ độ dài hợp lý. */
export function wordCount(text) {
  const s = normalize(text);
  return s ? s.split(' ').filter(Boolean).length : 0;
}

/**
 * Tỷ lệ câu hỏi "đọc vẹt" đoạn tài liệu chứa đáp án — 0 tới 1.
 *
 * Đo bằng BIGRAM âm tiết chứ không phải từng âm tiết lẻ: tiếng Việt đơn âm nên "hồ" hay
 * "sơ" đứng riêng chẳng phân biệt được gì, còn "hồ sơ" thì có. Đếm âm tiết lẻ sẽ cho ra
 * độ chồng cao giả tạo ở mọi cặp câu cùng chủ đề.
 *
 * Vì sao chỉ số này đáng theo dõi: câu hỏi chép lại đúng thuật ngữ trong tài liệu làm
 * khâu truy hồi dễ một cách giả tạo — từ khoá khớp thẳng. Người thật gọi tên theo cách
 * họ biết, và đó mới là chỗ RAG vỡ. Bộ toàn câu chồng từ cao sẽ chấm app cao hơn thực tế.
 */
export function echoRatio(question, quote) {
  const bigrams = (s) => {
    const w = normalize(s).split(' ').filter(Boolean);
    return w.slice(0, -1).map((x, i) => `${x} ${w[i + 1]}`);
  };
  const q = bigrams(question);
  if (!q.length) return null;
  const inQuote = new Set(bigrams(quote));
  if (!inQuote.size) return null;
  return q.filter((g) => inQuote.has(g)).length / q.length;
}

/**
 * Hai âm tiết cuối câu — xấp xỉ "khung câu" một cách rẻ tiền.
 *
 * Đo trên bộ 41 câu thật: 18/41 (44%) kết bằng đúng 4 cụm ("bao lâu", "những gì",
 * "là gì", "thế nào"). Đây là tín hiệu máy-viết mạnh thứ hai sau độ dài, và nó nuôi
 * luôn chuyện trùng ý — khung giống nhau thì các câu THẬT SỰ giống nhau hơn, chứ không
 * chỉ giống trên máy dò gần trùng.
 */
const frameOf = (text) => normalize(text).split(' ').filter(Boolean).slice(-2).join(' ');

const median = (xs) => {
  if (!xs.length) return 0;
  const s = [...xs].sort((a, b) => a - b);
  const m = Math.floor(s.length / 2);
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
};

const pct = (n, d) => (d ? Math.round((n / d) * 100) : 0);

/**
 * Ba con số mô tả giọng của cả bộ.
 *
 * `echo` chỉ tính trên các mục CÓ source_quote — mục không có thì không kết luận gì,
 * và `measured` nói rõ đã đo được bao nhiêu mục. Báo một con số trung bình mà giấu việc
 * nó chỉ dựa trên 3/41 mục là kiểu nói dối bằng số liệu.
 */
export function styleReport(items, keyField = 'question') {
  const list = (items || []).filter(Boolean);
  const texts = list.map((it) => String(it?.[keyField] ?? '')).filter((s) => s.trim());
  if (!texts.length) return null;

  const tells = texts
    .map((t) => ({ text: t, hits: authorTells(t) }))
    .filter((r) => r.hits.length);
  const polite = texts.filter((t) => politeHits(t).length);
  const bureau = texts
    .map((t) => ({ text: t, hits: bureauSubjects(t) }))
    .filter((r) => r.hits.length);
  const repeated = repeatedTerm(texts);

  const lens = texts.map(wordCount);

  const ratios = list
    .map((it) => echoRatio(String(it?.[keyField] ?? ''), String(it?.source_quote ?? '')))
    .filter((r) => r !== null);

  const tally = new Map();
  texts.forEach((t) => {
    const f = frameOf(t);
    if (f) tally.set(f, (tally.get(f) || 0) + 1);
  });
  const top = [...tally.entries()]
    .sort((a, b) => b[1] - a[1])
    .slice(0, 3)
    .map(([text, count]) => ({ text, count }));

  return {
    total: texts.length,
    frames: {
      distinct: tally.size,
      top,
      topPct: pct(top.reduce((s, f) => s + f.count, 0), texts.length),
    },
    // Hai chỉ số RIÊNG vì mục tiêu của chúng ngược nhau: `tells` phải về 0, `polite`
    // chỉ cần hiếm. Gộp làm một con số thì không cách nào biết đang hỏng kiểu nào.
    tells: {
      count: tells.length,
      pct: pct(tells.length, texts.length),
      samples: tells.slice(0, 3).map((r) => ({ text: r.text, hits: r.hits })),
    },
    polite: {
      count: polite.length,
      pct: pct(polite.length, texts.length),
    },
    // Hai chỉ số bổ sung sau khi đo lô thật: cả `tells` lẫn `polite` đều báo 0% cho một
    // bộ ai nhìn cũng thấy là máy viết. Thứ thật sự tố cáo nằm ở đây.
    bureau: {
      count: bureau.length,
      pct: pct(bureau.length, texts.length),
      samples: bureau.slice(0, 3).map((r) => ({ text: r.text, hits: r.hits })),
    },
    repeated: repeated
      ? { ...repeated, pct: pct(repeated.count, texts.length), of: texts.length }
      : null,
    length: {
      median: median(lens),
      shortPct: pct(lens.filter((n) => n <= 8).length, lens.length),
      longPct: pct(lens.filter((n) => n >= 20).length, lens.length),
    },
    echo: ratios.length
      ? {
          measured: ratios.length,
          of: texts.length,
          median: Math.round(median(ratios) * 100),
          highPct: pct(ratios.filter((r) => r >= 0.5).length, ratios.length),
        }
      : { measured: 0, of: texts.length },
  };
}
