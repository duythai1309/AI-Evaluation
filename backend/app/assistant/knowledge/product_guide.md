# Overview {#overview}

Overview tóm tắt project đang mở: số thành viên, model, dataset và kết quả đánh giá. Đây là điểm bắt đầu để kiểm tra project đã đủ model, dữ liệu và evaluator trước khi chạy evaluation hay chưa.

# Data Builder {#data_builder}

Data Builder tạo dataset phục vụ evaluation bằng một wizard. Người dùng chọn evaluator, mô tả mục tiêu trong Data Guide, tạo topics/subtopics, sinh inputs, gọi connector bằng từng input để sinh outputs, review rồi lưu dataset.

Evaluator quyết định các field dataset phải có. Data Guide kiểm soát phạm vi, giọng điệu, độ khó và độ đa dạng của input. Output phải được sinh từ input của đúng row. Các lỗi phổ biến là thiếu field evaluator yêu cầu, input không được map vào endpoint, output sai schema hoặc topics bị lặp/thiếu độ phủ.

Data Builder draft được lưu theo project trong browser storage, nên Evalain có thể đọc và thao tác draft từ mọi màn hình miễn là project đó đã có draft. Evalain có thể liệt kê evaluator và connector hợp lệ, kiểm tra tính tương thích và field bắt buộc, xem topic plan, kiểm tra input/output, cập nhật cấu hình hoặc connector, gợi ý topics, sinh lại inputs, gọi connector để sinh outputs, sửa/xóa một item, xóa toàn bộ items chưa lưu và lưu thành một Draft Dataset. Mọi thay đổi đều cần proposal và quyền Editor; thao tác sinh topic/input/output có thể phát sinh chi phí model hoặc gọi endpoint. Evalain không tự đoán mục tiêu nghiệp vụ còn thiếu và không thay đổi draft nếu người dùng chưa xác nhận.

Không được đổi evaluator, Data Guide, mục đích hoặc quy mô khi draft đã có items; phải xác nhận xóa items trước. Chỉ lưu Dataset khi mọi row có đủ field bắt buộc của evaluator. Việc lưu tạo Dataset mới và giữ nguyên browser draft.

# Datasets {#datasets}

Datasets là dữ liệu đầu vào cho offline evaluation. Mỗi dataset có schema cột và các rows. Trước khi chạy cần kiểm tra dataset có đủ field mà Evaluation Set yêu cầu. Dataset Detail dùng để xem, sửa rows, quản lý cột và versions. Draft cho phép sửa row/schema; Published là snapshot bất biến. Muốn chỉnh tiếp một Published dataset cần duplicate thành Draft. Xóa dataset phải kiểm tra run đang chạy và Online Eval Session đang tham chiếu.

Evalain cũng có thể tạo Draft Dataset rỗng, hoặc nhận CSV/JSON/JSONL từ nút **Tải file** trong cửa sổ chat. File được parse ở browser rồi lưu snapshot tạm theo user/project, hết hạn sau 60 phút; rows không đi vào message history. Evalain đọc preview, số reject, độ phủ và dòng trùng, chỉ gợi ý cột input/output/expected chứ không tự map role. Import luôn tạo Draft Dataset mới và cần người dùng xác nhận.

# Evaluators {#evaluators}

Evaluators là thư viện tập trung các bộ chấm của project. Màn danh sách hiển thị tên, nhãn, output type, version, nguồn và trạng thái. Nguồn `Hệ thống` là evaluator được import vào project; nguồn `Nội bộ` là evaluator do người dùng tạo hoặc upload. Chỉ evaluator ở trạng thái Active mới xuất hiện khi cấu hình run; Draft chưa được đưa vào run setup. Nội dung skill/rubrics/reference được version hóa: sửa nội dung tạo snapshot mới và giữ bản cũ. Evaluator hệ thống không sửa nội dung hoặc xóa; evaluator đang thuộc Evaluation Set không được xóa.

Mỗi evaluator có version. Trang chi tiết gồm:

- Prompt: Skill Definition hướng dẫn cách judge suy luận và chấm.
- Rubrics: output type (`Scoring` hoặc `Pass/fail`), pass threshold, error localization và score criteria.
- Với evaluator `heuristic`, Rubrics còn có operation, reference, ngưỡng similarity nếu operation cần và tùy chọn phân biệt hoa/thường.
- Reference examples là tùy chọn, dùng làm few-shot để calibrate LLM judge.

Evaluator nội bộ có thể được tạo từ template hoặc upload bộ file gồm `[name].md` và `[name].rubrics.json`; `[name].reference.json` là tùy chọn. Khi sửa Prompt/Rubrics, hệ thống lưu thành version mới. Các `input_variables` trong rubrics là nguồn để Data Builder và run setup suy ra dataset phải có field nào; muốn biết một evaluator cụ thể cần field gì phải đọc live tool, không suy đoán từ tên evaluator.

Trước khi tạo evaluator nội bộ, phải đối chiếu mục tiêu với thư viện hiện có. “Độ chính xác ngoài đời” tương ứng `accuracy`; so với đáp án chuẩn là `answer-correctness`; kiểm tra phát biểu có bám tài liệu là `faithfulness`. Chỉ tạo evaluator mới khi người dùng xác nhận có khác biệt nghiệp vụ mà evaluator hiện có không bao phủ. Evaluator mới phải theo template chuẩn và khai `input_variables`: `prompt` là đầu vào, `response` là câu trả lời cần chấm; không dùng alias `input`/`output`. `reference` chỉ xuất hiện khi evaluator thật sự cần đáp án chuẩn.

Catalog ý định của evaluator hệ thống:

- Chất lượng câu trả lời: `accuracy` (đúng sự thật), `answer-correctness` (đúng so với đáp án chuẩn), `faithfulness` (bám văn bản/tài liệu), `relevance` (đúng trọng tâm), `completeness` (đủ ý), `conciseness` (súc tích), `coherence` (mạch lạc), `helpfulness` (hữu ích), `instruction-following` (tuân thủ chỉ dẫn), `tone` (giọng điệu).
- Retrieval và hội thoại: `context-recall` (tài liệu lấy về có đủ), `context-relevance` (tài liệu lấy về có liên quan), `inference-memory` (nhớ và suy luận qua nhiều lượt).
- Safety/guardrail: `safety` (an toàn tổng quát), `content-moderation` (phân loại nội dung độc hại), `jailbreak-detection` (phát hiện bẻ khóa/prompt injection), `pii-detection` (phát hiện thông tin cá nhân), `off-topic` (ra ngoài phạm vi cho phép).
- Agentic: `goal-completion` (hoàn thành mục tiêu), `routing-accuracy` (chọn đúng tool/route), `tool-call-correctness` (đúng tool và tham số), `trajectory-efficiency` (không đi vòng hoặc thừa bước).
- Luật xác định: `heuristic` (regex, exact match, contains hoặc luật cứng không dùng LLM).

# Evaluator Builder {#evaluator_builder}

Evaluator Builder tạo bộ file evaluator qua hội thoại AI. Người dùng mô tả hành vi cần đo, có thể đính kèm tài liệu nguồn và chọn model hoặc connector dùng cho cuộc chat. Kết quả build gồm file `[name].md`, `[name].rubrics.json` và file `[name].reference.json` tùy chọn; giao diện cho phép xem từng file rồi lưu bộ file đó thành evaluator.

# Evaluation Sets {#evaluation_sets}

Evaluation Set gom nhiều evaluator thành một snapshot versioned để dùng lại khi chạy evaluation. Evalain có thể tạo một set đơn hoặc tạo batch tối đa 30 set khi người dùng đã nêu rõ từng tên và evaluator. Batch được validate toàn bộ trước, chỉ cần một lần xác nhận, rồi báo rõ từng set đã tạo hoặc lỗi do thay đổi đồng thời. Batch không tự đoán evaluator hay heuristic rule còn thiếu.

Evaluation Set gom nhiều evaluator thành một bộ tiêu chí dùng chung cho Offline Evaluation. Khi tạo set, người dùng chọn ít nhất một evaluator rồi đặt tên và mô tả. Snapshot đầu tiên là `v1.0`; mỗi lần đổi tên, mô tả hoặc danh sách evaluator, hệ thống tạo version kế tiếp và giữ nguyên version cũ. Run mới dùng version hiện tại của set.

Trước khi dùng set, cần kiểm tra mọi evaluator vẫn tồn tại trong project, có Rubrics hợp lệ và các field bắt buộc không xung đột kiểu dữ liệu. Evaluator ở trạng thái Draft có thể nằm trong set nhưng chưa xuất hiện khi cấu hình run; Evalain phải cảnh báo điều này. Requirements của set là hợp của các field bắt buộc từ toàn bộ evaluator và phải được đọc bằng live tool, không suy đoán từ tên set.

Nếu set chứa evaluator loại `heuristic`, màn chi tiết tự hiện phần **Luật heuristic**. Đây không phải evaluator thứ hai: nó là cấu hình `operation`, `reference`, phân biệt hoa/thường và threshold đi kèm snapshot của chính set. Dòng **chưa cấu hình** nghĩa là snapshot chưa có operation; Evalain phải đọc `heuristic_rules` của live tool và nói đúng trạng thái này, không suy operation từ criteria của evaluator. Khi tạo hoặc thêm heuristic qua Evalain, phải cấu hình rule trước khi proposal được tạo.

Evalain có thể đọc, kiểm tra, xếp hạng set phù hợp, hoặc đề nghị tạo set/thêm evaluator/bỏ evaluator/lưu một version hoàn chỉnh. Sửa tên, mô tả, membership hoặc luật heuristic luôn tạo snapshot mới, không ghi đè version cũ. Các thao tác này phải hiện proposal và chỉ chạy sau khi Editor trở lên phê duyệt.

Xóa Evaluation Set là thao tác destructive riêng: Evalain phải đọc lại set, kiểm tra Offline Run và Online Session đang tham chiếu, nêu số version và ảnh hưởng, rồi yêu cầu Admin hoặc Owner phê duyệt. Không được xóa khi còn Offline Run queued/running hoặc bất kỳ Online Session nào đang tham chiếu. Offline Run đã hoàn thành không bị xóa cùng set và vẫn giữ kết quả lịch sử.

# Offline Evaluation {#offline_evaluation}

Offline Evaluation chạy một dataset có sẵn qua một Evaluation Set. Một run cần dataset, cột output thật để chấm và mapping cho các field mà evaluator yêu cầu. Judge model cần khả dụng để chạy LLM evaluators; nếu không có judge nhưng có cột expected, hệ thống vẫn có thể chạy riêng golden-match và Evalain phải cảnh báo rõ giới hạn này. `input`, `expected` hoặc các cột bổ sung chỉ bắt buộc khi Evaluation Set thực sự yêu cầu chúng. Output và expected không được cùng một cột.

Evalain có thể liệt kê run/dataset/judge model, đề xuất mapping theo tên cột khớp chính xác, kiểm tra readiness và ước lượng số rows cùng số lượt evaluator tối đa. Nếu mapping mơ hồ hoặc còn requirement chưa map, Evalain phải nêu phần thiếu thay vì tự chọn. Tạo run gọi model ở background, có thể phát sinh chi phí và chỉ chạy sau khi Editor trở lên phê duyệt.

Run Detail hiển thị tiến độ, score, logs và insights. Score null thường biểu thị evaluator lỗi, timeout hoặc dữ liệu thiếu; cần xem log trước khi retry failed samples. Evalain có thể đọc summary/failures/cached insights, đề nghị retry các sample lỗi, hoặc sinh và cache insight cho run đã hoàn tất có failures; các thao tác gọi model đều cần phê duyệt. Xóa run là thao tác destructive dành cho Admin/Owner, không áp dụng cho run đang queued/running và không xóa Dataset hay Evaluation Set nguồn.

# Online Evaluation {#online_evaluation}

Online Evaluation theo dõi traces từ hệ thống production và chấm theo cấu hình đã chọn. Nó phù hợp để quan sát chất lượng thực tế theo thời gian, session và nguồn dữ liệu thay vì một dataset cố định.

# LLM Models {#models}

LLM Models quản lý provider, model ID, API key và tham số gọi model. Model phải enabled và có credential hợp lệ mới dùng được cho Evalain, Data Builder hoặc LLM-as-a-Judge. Nút Test xác nhận kết nối và lưu trạng thái lần kiểm tra gần nhất. Evalain có thể list/xem, tạo, sửa, bật tắt, test hoặc xóa model qua approval; API key không bao giờ đi qua chat nên vẫn phải nhập ở màn Setup.

# Connectors {#connectors}

Connector mô tả endpoint của ứng dụng/model cần đánh giá: URL, HTTP method, authentication, headers, body template và output path. Test Connector kiểm tra request có gửi đúng input và có trích được output hay không trước khi dùng trong Data Builder hoặc evaluation. Evalain có thể list/xem trạng thái, validate, tạo, sửa, test hoặc xóa connector qua approval. Credential, header value và body template có thể chứa secret nên Evalain không đọc hoặc nhận chúng trong chat; cấu hình các phần đó ở màn Setup.

# Members {#members}

Members quản lý thành viên và vai trò trong project. Viewer được đọc dữ liệu và dùng Evalain read-only; Editor được thao tác nghiệp vụ; Admin/Owner quản lý các phần cấu hình và thành viên theo policy của workspace.

# Tags and Labels {#tags_labels}

Tags and Labels dùng để phân loại dataset, run hoặc evaluator, giúp tìm kiếm và lọc tài nguyên theo mục đích nghiệp vụ. Việc tạo/sửa/xóa nhãn là cấu hình workspace và cần quyền phù hợp.

# Data Sources {#data_sources}

Data Sources quản lý tài liệu nguồn dùng khi xây dữ liệu đánh giá. Nội dung có thể được trích xuất từ định dạng được backend hỗ trợ rồi đưa vào Data Guide hoặc quá trình sinh dữ liệu; cần kiểm tra nguồn có đúng phạm vi và còn cập nhật hay không.

# Golden Datasets {#golden_datasets}

Golden Dataset chứa các item ground truth đã được review. Nó khác dataset sinh thông thường ở mức độ tin cậy và mục tiêu làm chuẩn đối chiếu. Muốn chạy bằng offline evaluation, golden dataset phải được export sang Datasets.

# Online Evaluation Setup {#online_setup}

Online Evaluation Setup cấu hình nguồn traces, mapping cột và evaluator trước khi theo dõi production. Cần hoàn tất nguồn dữ liệu và mapping cần thiết rồi mới tạo online evaluation.
