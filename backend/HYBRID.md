# Tích hợp pipeline tóm tắt tiếng Anh và tiếng Việt

`POST /api/articles/summarize` và `POST /api/articles/saved/summary` dùng
bundle `models/HybriNews_AI_EN` hoặc `models/HybriNews_AI_VI` trực tiếp trong
process FastAPI. Backend xác minh SHA256 của các tệp trong bundle khi nạp model.

## Chạy backend trên CPU

```powershell
cd F:\HybriNews\backend
python -m venv .venv-hybrid
.\.venv-hybrid\Scripts\python.exe -m pip install --index-url https://download.pytorch.org/whl/cpu "torch>=2.6"
.\.venv-hybrid\Scripts\python.exe -m pip install -r requirements-hybrid.txt
$env:HYBRINEWS_DEVICE = "cpu"
$env:OMP_NUM_THREADS = "4"
.\.venv-hybrid\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
```

Mặc định `HYBRINEWS_DEVICE=auto` chọn CUDA khi PyTorch thấy GPU hỗ trợ BF16 gốc
và chọn CPU FP32 trên các máy còn lại. Có thể đặt `HYBRINEWS_DEVICE` thành
`cpu` hoặc `cuda` để chọn thiết bị cụ thể. Chế độ CUDA cần bản PyTorch CUDA
phù hợp.
Chỉ chạy một worker, không reload khi phục vụ model. Request đầu tiên của từng
ngôn ngữ nạp và kiểm tra bundle tương ứng. Các request sau tái sử dụng engine.
Request cùng ngôn ngữ trong lúc engine bận nhận 503.

## Tóm tắt tiếng Anh

Mở http://127.0.0.1:8000/docs và gửi POST `/api/articles/summarize`:

```json
{
  "content": "The full English article body without HTML...",
  "language": "en"
}
```

Gửi nội dung bài tiếng Anh, ví dụ từ BBC hoặc The Guardian. Bỏ `language` để
dùng mặc định `en`. Pipeline dùng `content` để tóm tắt và giới
hạn nội dung ở 60.000 ký tự cùng giới hạn số câu của bundle.
Bỏ `max_new_tokens` hoặc đặt đúng 142. Giá trị khác trả 422.

Với bài tiếng Anh đã lưu, gọi `POST /api/articles/saved/summary` với query
`url`. Body `{"language": "en"}` là tùy chọn. Backend lấy nội dung bài và lưu
bản tóm tắt dưới khóa `en`.

Response có `summary` (bằng `final_summary`), `language`, `verification_status`,
`model_version`, `evidence`, `claims`, `edits`, `timing_s_per_article`.
`VERIFIED` cho biết bản tóm tắt đạt kiểm chứng theo bài nguồn.
`USABLE_WITH_CAUTION` trả bản tóm tắt kèm lưu ý trong trường `notice`.
Nếu bản nháp có nhận định thiếu căn cứ, pipeline giữ các câu và mệnh đề độc lập
được bài gốc hỗ trợ, đồng thời khôi phục câu nguồn nêu ý chính nếu bản tóm tắt
bỏ sót. Các câu có dẫn chứng liên quan và được FactGuard đánh giá rủi ro thấp
có thể được giữ với trạng thái `unverified` trong `claims`. Nếu chưa có câu đạt
kiểm chứng, pipeline thử sinh lại từ đoạn chính và đối chiếu với toàn bài. Khi
cần trả đoạn trích nguyên văn, API dùng trạng thái `FALLBACK`.

Phiên bản `v2` ưu tiên câu mở đầu chứa thông tin chính khi chọn evidence cho bài dài.
Nếu bản tóm tắt đã xác minh bỏ sót ý đó, pipeline có thể đưa thông tin từ câu
nguồn lên đầu và rút bớt chi tiết cuối để vừa giới hạn token. Hai vế độc lập
có thể được tách thành hai câu để FactGuard kiểm chứng từng kết quả riêng.
Toàn bộ bản sửa phải qua FactGuard trước khi hiển thị. Trường `edits` ghi nhận lần sửa bằng
`recover_source_lead`.

Phiên bản `v3` có thể bổ sung ngày xảy ra sự kiện khi ngày trong nguồn bổ nghĩa
cho cùng hành động và khớp ngữ cảnh của câu tóm tắt. Khi nguồn xác nhận một
người tử vong và khớp họ duy nhất với tên đầy đủ đã nêu, pipeline có thể đưa
tên vào câu về kết quả chính. FactGuard xác minh bản sửa trước khi hiển thị.
Trường `edits` lưu câu nguồn và ghi `restore_event_date` hoặc `restore_victim_name`
cho từng sửa đổi.

Lỗi thiếu bundle/dependencies/GPU hoặc đang bận trả 503; nội dung bị từ chối
trả 422; lỗi inference trả 500. Chi tiết lỗi nạp ở log server.

## Kiểm thử

```powershell
.\.venv-hybrid\Scripts\python.exe -m pip install httpx
.\.venv-hybrid\Scripts\python.exe -m unittest discover -s tests -v
```

Các test dùng mock engine, kiểm tra routing, trạng thái, chặn kết quả không
đạt kiểm chứng và xử lý lỗi; không đánh giá chất lượng model thật.

Kiểm tra bundle trước ngày 2026-11-28: SHA256 khớp cả 64 file bundle; 13 test qua;
`pip check` không có xung đột trong `.venv-hybrid`. Một request API qua ASGI,
chạy model thật offline trên CPU với 4 thread, trả HTTP 200 / VERIFIED:
18,2 giây xử lý và 72,7 giây tổng lần đầu bao gồm nạp. Đây là kiểm tra kỹ thuật
trên một bài mẫu ngắn, không phải đánh giá chất lượng hoặc tải đồng thời.

## Tóm tắt tiếng Việt

Đặt bundle `HybriNews_AI_VI` đầy đủ trong `models/`. Dependencies của bundle
được cài qua `requirements-hybrid.txt`. Request tiếng Việt đầu tiên xác minh
SHA256 và nạp model vào FastAPI.

Giải nén `HybriNews_AI_VI.zip` vào `models/`. API dùng pipeline tiếng Việt trong
`ai_engine_vi/abstractive.py` cùng bộ model và tokenizer trong bundle.

Chọn mẫu **Tiếng Việt** trong Swagger hoặc gửi JSON sau đến
`POST /api/articles/summarize`:

```json
{
  "content": "Nội dung đầy đủ của bài báo tiếng Việt.",
  "language": "vn"
}
```

API cũng nhận `language: "vi"` và trả lại mã đã gửi. Với bài đã lưu, gửi
`{"language": "vn"}` đến `POST /api/articles/saved/summary?url=...`.
Backend lưu bản tóm tắt tiếng Việt dưới khóa `vi`.

Model tiếng Việt dùng 128 token đầu ra. Có thể bỏ `max_new_tokens`.
API vẫn chấp nhận giá trị 256 để tương thích với các client cũ.
Bản tóm tắt của bài dài có mục tiêu linh hoạt tối đa 96 token khi tìm ý bổ sung.

Pipeline dùng VH7 để chọn đoạn nguồn, ViT5 để sinh các bản tóm tắt và
FactGuard V5 AEV để đối chiếu từng nhận định với bài đầy đủ. Pipeline loại
ứng viên có câu trùng nguyên văn hoặc nhận định mâu thuẫn. Nếu bài dài mà bản
tóm tắt còn ngắn hoặc thiếu ý, ViT5 ưu tiên làm rõ nội dung chính ở đầu bài và
sinh thêm từ các đoạn chứa ý chưa được đề cập. Khi cần, pipeline thử thêm một
đoạn có phát ngôn kèm số liệu mới. ViT5 có thể bắt đầu từ chủ thể phát
ngôn và dữ kiện trong nguồn rồi sinh phần còn lại. Pipeline kiểm tra từng câu
được sinh theo đoạn nguồn tương ứng. Các lượt bổ sung giữ các nhận định đã
được nguồn hỗ trợ, gồm số liệu và thông tin quy kết phát ngôn. Bản tóm tắt sau
khi bổ sung được kiểm tra lại trong ngân sách 128 token.

API trả bản tóm tắt được chọn trong `summary` và `final_summary`, cùng
dẫn chứng, kết quả kiểm chứng và lưu ý. `USABLE_WITH_CAUTION` cho biết các
nhận định được bài gốc hỗ trợ, dù bản tóm tắt có thể còn thiếu ý.
`REVIEW_REQUIRED` kèm bản nháp khi kết quả đối chiếu còn cần người đọc kiểm tra.
Nếu không sinh được ứng viên hợp lệ, API trả lỗi sinh tóm tắt.
