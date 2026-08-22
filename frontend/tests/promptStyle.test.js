/**
 * Đo giọng câu hỏi — bốn chỉ số ở bước Nghiệm thu.
 *
 * Các con số kỳ vọng dưới đây KHÔNG bịa: chúng lấy từ bộ 41 câu thật đã lưu trong
 * project (golden-dataset-tu-data-builder), đo bằng chính module này. Neo vào dữ liệu
 * thật để nếu ai đó chỉnh phép đo cho "đẹp số" thì test đỏ ngay.
 */
import assert from 'node:assert/strict';
import test from 'node:test';

import {
  authorTells, bureauSubjects, echoRatio, politeHits, repeatedTerm, styleReport, wordCount,
} from '../src/components/databuilder/promptStyle.js';

/**
 * 8 câu NGUYÊN VĂN của một lô thật (chủ đề "Thủ tục cấp bản sao trích lục hộ tịch"),
 * sinh ra TRƯỚC khi có INPUT_VOICE_RULE. Đây là bộ đối chứng: ai nhìn cũng thấy máy
 * viết, nhưng `tells` và `polite` đều báo 0% — nên nó là bằng chứng sống rằng hai chỉ
 * số cũ đo thiếu, và là mốc để so sau khi sửa prompt.
 */
const LO_TRUOC_KHI_SUA = [
  'Thủ tục cấp bản sao trích lục hộ tịch có mấy hình thức nộp hồ sơ?',
  'Người yêu cầu cấp bản sao trích lục hộ tịch có cần nộp phí không?',
  'Cần phải có giấy tờ gì để nộp hồ sơ cấp bản sao trích lục hộ tịch?',
  'Có cần phải có chứng thực cho tất cả các giấy tờ trong hồ sơ cấp bản sao trích lục hộ tịch không?',
  'Điều gì sẽ xảy ra nếu hồ sơ nộp không đầy đủ?',
  'Có thể nộp hồ sơ trực tuyến mà không cần cung cấp bất kỳ giấy tờ nào không?',
  'Cơ quan nào có thẩm quyền giải quyết yêu cầu cấp bản sao trích lục hộ tịch?',
  'Người đăng ký cấp bản sao trích lục hộ tịch cần phải cung cấp thông tin gì khi nộp hồ sơ trực tuyến?',
].map((question) => ({ question }));

/** 12 câu lấy nguyên văn từ bộ 41 câu đã lưu. */
const THUC_TE = [
  'Thủ tục đăng ký kinh doanh cần những giấy tờ gì?',
  'Thời gian xử lý hồ sơ đăng ký tuyển dụng là bao lâu?',
  'Có thể nộp hồ sơ đăng ký doanh nghiệp qua hình thức nào?',
  'Thủ tục xin cấp giấy phép xây dựng có những bước nào?',
  'Ai là người có thẩm quyền cấp giấy chứng nhận quyền sử dụng đất?',
  'Cách thức nộp hồ sơ cấp phép khai thác tài nguyên là gì?',
  'Điều kiện để được cấp giấy phép kinh doanh là gì?',
  'Hồ sơ đăng ký cấp giấy chứng nhận quyền sử dụng đất bao gồm những gì?',
  'Thời gian giải quyết hồ sơ cấp phép xây dựng là bao lâu?',
  'Lệ phí cấp giấy phép kinh doanh là bao nhiêu?',
  'Thủ tục cấp lại giấy phép kinh doanh cần những gì?',
  'Thời hạn của giấy phép khai thác tài nguyên là bao lâu?',
].map((question) => ({ question }));

test('tách LỘ TÁC GIẢ khỏi GIỌNG LỊCH SỰ — hai thứ có mục tiêu ngược nhau', () => {
  // Câu thật từ bộ du lịch. "với con số cụ thể" là tác giả dặn app trả lời ở dạng nào —
  // việc của rubric, không phải của người hỏi. Thứ này phải về 0.
  assert.deepEqual(
    authorTells('Hãy cho biết thành phố nào có nhiều khách nhất với con số cụ thể.'),
    ['voi con so cu the'],
  );
  // Còn "hãy cho biết" chỉ là kiểu cách. Hiếm thì được, không tính là lỗi.
  assert.deepEqual(politeHits('Hãy cho biết số lượng khách quốc tế năm 2023?'), ['hay cho biet']);
  assert.deepEqual(authorTells('Hãy cho biết số lượng khách quốc tế năm 2023?'), []);

  // Người thật CÓ nói "xin hỏi" — quét sạch là đẩy sang một kiểu không-thật khác.
  assert.deepEqual(authorTells('xin hỏi làm bản sao khai sinh ở đâu ạ'), []);
  assert.ok(politeHits('xin hỏi làm bản sao khai sinh ở đâu ạ').length);

  // Người dùng không biết có tài liệu nào để mà "theo" — đây mới là thứ phải bằng 0.
  assert.deepEqual(authorTells('Theo tài liệu, lệ phí là bao nhiêu?'), ['theo tai lieu']);
  assert.deepEqual(authorTells('Hãy liệt kê các bước thực hiện.'), ['hay liet ke']);

  // Câu cộc lốc thì sạch cả hai.
  assert.deepEqual(authorTells('phí bao nhiêu'), []);
  assert.deepEqual(politeHits('phí bao nhiêu'), []);
});

test('đếm độ dài theo âm tiết, bỏ dấu câu', () => {
  assert.equal(wordCount('phí bao nhiêu'), 3);
  // Thủ·tục·đăng·ký·kinh·doanh·cần·những·giấy·tờ·gì = 11; dấu "?" không tính.
  assert.equal(wordCount('Thủ tục đăng ký kinh doanh cần những giấy tờ gì?'), 11);
  assert.equal(wordCount(''), 0);
});

test('bộ máy-sinh: biên độ độ dài co cụm, không câu ngắn cũng không câu dài', () => {
  const r = styleReport(THUC_TE, 'question');
  assert.equal(r.total, 12);
  assert.equal(r.length.shortPct, 0, 'bộ thật không có câu nào <=8 âm tiết');
  assert.equal(r.length.longPct, 0, 'bộ thật không có câu nào >=20 âm tiết');
  assert.ok(r.length.median >= 9 && r.length.median <= 16, `trung vị ${r.length.median}`);
});

test('bộ máy-sinh: khung câu bị đóng khuôn', () => {
  const r = styleReport(THUC_TE, 'question');
  assert.ok(r.frames.topPct >= 50, `3 kiểu kết câu chiếm ${r.frames.topPct}%, phải >= 50`);
  assert.ok(r.frames.top.some((f) => f.text === 'bao lau'), r.frames.top.map((f) => f.text).join(','));
});

test('bộ giọng người thì các số phải khác hẳn — phép đo có phân biệt được không', () => {
  const nguoi = [
    'phí bao nhiêu',
    'làm bản sao khai sinh ở đâu vậy',
    'em nộp online 3 hôm rồi chưa thấy gì, giờ sao ạ',
    'cần mang theo giấy gì',
    'mất mấy ngày',
    'con em sinh ở TP.HCM giờ nhà ngoài Hà Nội thì nộp chỗ nào được không ạ, em hỏi mấy nơi rồi mà mỗi nơi nói một kiểu',
  ].map((question) => ({ question }));
  const r = styleReport(nguoi, 'question');
  assert.ok(r.length.shortPct > 0, 'phải có câu ngắn');
  assert.ok(r.length.longPct > 0, 'phải có câu dài');
  assert.equal(r.tells.pct, 0, 'giọng người thì không lộ tác giả');
  assert.ok(r.frames.topPct < 60, `khung câu phải tản hơn, đang ${r.frames.topPct}%`);
});

test('giọng lịch sự KHÔNG bị tính là lỗi — chỉ báo tỷ lệ', () => {
  // 1/4 câu lịch sự: đúng thứ ta muốn thấy, không phải thứ cần dập.
  const bo = [
    'phí bao nhiêu',
    'xin hỏi làm bản sao khai sinh ở đâu ạ',
    'cần mang giấy gì',
    'mất mấy ngày',
  ].map((question) => ({ question }));
  const r = styleReport(bo, 'question');
  assert.equal(r.tells.pct, 0, 'không câu nào lộ tác giả');
  assert.equal(r.polite.count, 1);
  assert.equal(r.polite.pct, 25);
});

test('đọc vẹt tài liệu: câu chép thuật ngữ trong doc thì chồng cao', () => {
  const quote = 'Hồ sơ đăng ký cấp giấy chứng nhận quyền sử dụng đất bao gồm đơn đề nghị';
  const vet = echoRatio('Hồ sơ đăng ký cấp giấy chứng nhận quyền sử dụng đất gồm những gì?', quote);
  const nguoi = echoRatio('làm sổ đỏ cần mang gì', quote);
  assert.ok(vet > 0.6, `câu chép doc phải chồng cao, đang ${vet}`);
  assert.ok(nguoi < 0.2, `câu giọng người phải chồng thấp, đang ${nguoi}`);
  assert.ok(vet > nguoi);
});

test('không có source_quote thì KHÔNG bịa ra con số', () => {
  const r = styleReport(THUC_TE, 'question');
  assert.equal(r.echo.measured, 0);
  assert.equal(r.echo.of, 12);
  assert.equal(r.echo.median, undefined, 'thà không báo còn hơn báo số dựa trên 0 mục');
});

test('bộ rỗng trả null, không nổ', () => {
  assert.equal(styleReport([], 'question'), null);
  assert.equal(styleReport(null, 'question'), null);
});

test('CHỨNG MINH hai chỉ số cũ đo thiếu: lô máy-viết mà tells lẫn polite đều 0%', () => {
  const r = styleReport(LO_TRUOC_KHI_SUA, 'question');
  // Đây là lý do phải thêm `bureau` và `repeated`. Nếu ai sửa AUTHOR_TELLS cho nó bắt
  // được lô này thì test đỏ — và đúng ra là phải đỏ, vì đó là nới định nghĩa "lộ tác
  // giả" để che một khiếm khuyết khác chứ không phải sửa đúng chỗ.
  assert.equal(r.tells.pct, 0, 'lô này KHÔNG lộ tác giả — mà vẫn rất máy');
  assert.equal(r.polite.pct, 0);
  // Chỉ số duy nhất trong bộ cũ bắt được: không câu nào cụt.
  assert.equal(r.length.shortPct, 0, 'không câu nào <=8 âm tiết');
});

test('chủ ngữ hành chính — bắt được thứ ngôi thứ ba mà hai chỉ số cũ bỏ lọt', () => {
  assert.deepEqual(
    bureauSubjects('Người yêu cầu cấp bản sao trích lục hộ tịch có cần nộp phí không?'),
    ['nguoi yeu cau'],
  );
  assert.deepEqual(bureauSubjects('Người đăng ký cấp bản sao cần cung cấp gì?'), ['nguoi dang ky']);
  // Ngôi thứ nhất là thứ ta MUỐN — không được tính là lỗi.
  assert.deepEqual(bureauSubjects('tôi có phải nộp phí không'), []);
  assert.deepEqual(bureauSubjects('em cần mang giấy gì'), []);
  // "tổ chức" đứng một mình thì người thật vẫn dùng — chỉ bắt khi đi thành cặp.
  assert.deepEqual(bureauSubjects('em làm cho tổ chức phi lợi nhuận thì có được miễn phí không'), []);
  assert.deepEqual(bureauSubjects('cá nhân tổ chức nào được cấp'), ['ca nhan to chuc']);

  const r = styleReport(LO_TRUOC_KHI_SUA, 'question');
  assert.equal(r.bureau.count, 2, 'câu 2 và câu 8 mở bằng chủ ngữ hành chính');
  assert.equal(r.bureau.pct, 25);
});

test('lặp thuật ngữ — đo được ngay ở bước 4, không cần source_quote', () => {
  const r = styleReport(LO_TRUOC_KHI_SUA, 'question');
  // 6/8 câu chứa đủ cụm "bản sao trích lục hộ tịch" — đếm tay trên chính 8 câu trên.
  assert.equal(r.repeated.count, 6, `cụm lặp nhiều nhất: "${r.repeated.text}"`);
  assert.equal(r.repeated.pct, 75);
  assert.ok(
    r.repeated.text.includes('trich luc'),
    `phải chỉ đúng cụm thuật ngữ, đang là "${r.repeated.text}"`,
  );
  // Còn `echoRatio` thì mù ở pha này vì chưa có đáp án — đó chính là lý do cần chỉ số mới.
  assert.equal(r.echo.measured, 0);
});

test('lặp thuật ngữ: một câu lặp ba lần vẫn chỉ tính là một câu', () => {
  // Nếu đếm số LẦN xuất hiện thì câu dưới cho count 3 và báo động giả trên bộ 2 câu.
  const bo = ['sổ đỏ sổ đỏ sổ đỏ ở đâu', 'phí bao nhiêu'];
  assert.equal(repeatedTerm(bo), null, 'chỉ 1 câu chứa cụm thì không phải bệnh của cả bộ');
});

test('giọng người thì không lặp thuật ngữ, không chủ ngữ hành chính', () => {
  const nguoi = [
    'phí bao nhiêu',
    'làm trích lục ở đâu vậy',
    'em nộp online 3 hôm rồi chưa thấy gì, giờ sao ạ',
    'cần mang theo giấy gì',
  ].map((question) => ({ question }));
  const r = styleReport(nguoi, 'question');
  assert.equal(r.bureau.pct, 0);
  assert.equal(r.repeated, null, 'không cụm 4 âm tiết nào lặp qua nhiều câu');
});
