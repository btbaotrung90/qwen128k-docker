# Qwen 128K cho Vast.ai

Đóng gói llama.cpp bản PrismML có sẵn, CUDA runtime và hai file GGUF vào Docker.
Chạy build trên GitHub Actions; máy cá nhân không cần cài Docker.

Image đích: `cutetrung/qwen128k:prism-b12335-iq3xxs`.
Chỉ dùng đường dẫn này sau khi workflow **build và push thành công**.

## Chạy build

1. Docker Hub: tạo repository Public `cutetrung/qwen128k`.
2. Tạo Docker Hub Personal Access Token có quyền Read & Write.
3. Thêm token vào GitHub repository secret `DOCKERHUB_TOKEN`.
   Không đưa token vào source code, commit hoặc chat.
4. Mở **Actions → Build Qwen 128K and push to Docker Hub → Run workflow**.

Workflow chỉ cho chạy trên repository Public với runner Ubuntu tiêu chuẩn.
Không lưu model vào GitHub Artifacts, Packages hoặc Actions cache.
Job kiểm tra dung lượng đĩa trước khi tải khoảng 27 GB model.

## Vast.ai

- Launch mode: **Interactive shell server, SSH**.
- Port: **8888 TCP**; container disk: **64 GB**.
- On-start Script: nội dung `vast-onstart.txt`.
- Cấu hình đầy đủ: `vast-template-cutetrung.txt`.
- Chọn host có phí Download/Upload **0 $/TB** nếu có.

Máy thuê mới vẫn cần tải image nếu chưa có cache.
Khi container khởi động, model đã nằm trong image; không cài gói hoặc tải model nữa.
API key được tạo riêng ở `/var/lib/qwen/api.key`, không đóng vào image.
Log khi chạy bằng SSH mode: `/var/log/qwen/server.log`.

## Phạm vi kiểm tra

Launcher có unit tests; build kiểm tra SHA256 của binary và hai file model.
Cấu hình chạy là 131072 token, một slot, KV q8_0 và bảng n-gram trên CPU.
**Chưa xác nhận inference đủ 128K trên GPU thực.**
Không áp dụng projection control vector riêng của Strata; không khẳng định hành vi
“Uncensored” tương đương engine của tác giả model.

Nguồn và giấy phép: `SOURCES.txt`, `licenses/`.
