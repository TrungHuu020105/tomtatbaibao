# Tích hợp pipeline Hybrid EN trực tiếp

`POST /api/articles/summarize` và `POST /api/articles/saved/summary` dùng
bundle `models/HybriNews_AI_EN` trực tiếp trong process FastAPI. Backend xác
minh SHA256 của các tệp trong bundle khi nạp model.

## Chạy backend

```powershell
cd F:\HybriNews\backend
python -m venv .venv-hybrid
.\.venv-hybrid\Scripts\python.exe -m pip install -r requirements-hybrid.txt
$env:OMP_NUM_THREADS = "4"
.\.venv-hybrid\Scripts\python.exe -m uvicorn app.main:app --workers 1
```

Mặc định `HYBRINEWS_DEVICE=auto` chọn CUDA khi PyTorch thấy GPU hỗ trợ BF16 gốc
và chọn CPU FP32 trên các máy còn lại. Có thể đặt `HYBRINEWS_DEVICE` thành
`cpu` hoặc `cuda` để chọn thiết bị cụ thể. Chế độ CUDA cần bản PyTorch CUDA
phù hợp.
Chỉ chạy một worker, không reload khi phục vụ model. Request tiếng Anh đầu tiên
nạp và kiểm tra bundle; các request sau tái sử dụng engine. Request khác trong
lúc engine bận nhận 503. RSS vẫn dùng được khi chưa nạp model.

## Request

Mở http://127.0.0.1:8000/docs và gửi POST `/api/articles/summarize`:

```json
{
  "content": "The full English article body without HTML...",
  "language": "en"
}
```

Gửi nội dung bài tiếng Anh, ví dụ từ BBC hoặc The Guardian. `language` là
trường tùy chọn và chỉ nhận `en`. Pipeline dùng `content` để tóm tắt và giới
hạn nội dung ở 60.000 ký tự cùng giới hạn số câu của bundle.
Bỏ `max_new_tokens` hoặc đặt đúng 142. Giá trị khác trả 422.

Với bài tiếng Anh đã lưu, gọi `POST /api/articles/saved/summary` với query
`url`. Body `{"language": "en"}` là tùy chọn. Backend lấy nội dung bài và lưu
bản tóm tắt dưới khóa `en`.

Response có `summary` (bằng `final_summary`), `language`, `verification_status`,
`model_version`, `evidence`, `claims`, `edits`, `timing_s_per_article`.
`VERIFIED` cho biết bản tóm tắt đạt kiểm chứng theo bài nguồn.
`USABLE_WITH_CAUTION` trả bản tóm tắt kèm lưu ý trong trường `notice`.
`REVIEW_REQUIRED` trả bản tóm tắt rỗng.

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
