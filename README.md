# Qwen 128K cho Vast.ai

> Tag cũ `prism-b12335-iq3xxs` lỗi `unknown pre-tokenizer type: qwen4`.
> Không dùng tag cũ để thuê máy mới. Bản sửa dùng llama.cpp chính thức `b13101`.
> Chưa xác nhận inference 128K trên GPU thực; kiểm tra tokenizer không thay thế
> kiểm tra nạp model và sinh câu trả lời trên máy thuê.

## Sửa instance đã có model

Trong Bitvise, thoát màn hình xem log bằng Ctrl+C rồi chạy:

```bash
curl -fL --retry 3 -o /tmp/fix-qwen4-engine.sh https://raw.githubusercontent.com/btbaotrung90/qwen128k-docker/a035b0acedc3e6487de5f75ea4d516b6e961d47f/fix-qwen4-engine.sh
bash /tmp/fix-qwen4-engine.sh
tail -n 60 -f /var/log/qwen/server.log
```

Chỉ tải khoảng 231 MB bộ chạy CUDA 12.8, giữ nguyên GGUF và API key.
Script kiểm tra SHA256, tokenizer thật và CUDA0 trước khi thay bộ chạy.
Đợi log xác nhận server sẵn sàng; lỗi mới cần được xử lý theo log.

## Image cho lần thuê sau

Tag đích: `cutetrung/qwen128k:llama-b13101-iq3xxs`.
Chỉ dùng sau khi [workflow build và push](https://github.com/btbaotrung90/qwen128k-docker/actions/workflows/docker-hub.yml) thành công
và tag xuất hiện trên [Docker Hub](https://hub.docker.com/r/cutetrung/qwen128k/tags).

Dockerfile tái sử dụng các lớp model đã có qua digest cố định, thay engine bằng
binary có sẵn. Không biên dịch llama.cpp/CUDA. Workflow chạy trên GitHub Actions;
không cần cài Docker trên PC. Không lưu model vào GitHub Artifacts hoặc Actions cache.

- Launch mode: **Interactive shell server, SSH**.
- Port: **8888 TCP**; container disk: **64 GB**.
- On-start Script: nội dung `vast-onstart.txt`.
- Cấu hình template: `vast-template-cutetrung.txt`.

Máy thuê mới vẫn cần tải image khoảng 29 GB nếu chưa có cache; phí mạng tùy host.
Khi container khởi động, phần mềm và model đã có sẵn.
API key được tạo riêng ở `/var/lib/qwen/api.key`, không đóng vào image.
Log: `/var/log/qwen/server.log`.

## Phạm vi kiểm tra

Đã tái hiện lỗi bằng binary Prism cũ và chạy thành công binary b13101 trên cùng
vocabulary. Build kiểm tra SHA256 binary, hai file GGUF và tokenizer của model
đầy đủ trước khi push. Launcher có unit tests.

Cấu hình yêu cầu 131072 token, một slot, KV q8_0 và bảng n-gram trên CPU.
**GPU inference và khả năng chạy đủ 128K vẫn cần kiểm tra trên máy thuê.**
Không áp dụng projection control vector riêng của Strata; không khẳng định hành vi
“Uncensored” tương đương engine của tác giả model.

Nguồn và giấy phép: `SOURCES.txt`, `licenses/`.
