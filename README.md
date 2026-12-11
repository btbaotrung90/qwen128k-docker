# Qwen cho Vast.ai — cấu hình hiện tại 256K

`runtime.py` hiện đặt `--ctx-size 262144` và `--fit-ctx 262144` cho một slot.
Tên repo và launcher giữ nguyên. Đổi source không tự cập nhật container
đang chạy; cần cập nhật runtime và khởi động lại, hoặc build image mới.
Cấu hình Codex đề xuất riêng cho `ybx/qwen4-35b-a3b`: context 262144 và ngưỡng tự
tóm tắt 220000 token. Đây là cài đặt phía client; Docker không tự thay đổi Codex.

## Chỗ chỉnh model trong repo này

- **Nguồn tải model:** [model-config.json](model-config.json). Chỉ cần `alias`
  (tên model trong agent) và `files` (danh sách link tải GGUF từ Hugging Face).
  Không cần điền tên file, dung lượng hay SHA256.
- **Tham số chạy:** [runtime.py](runtime.py), hàm `server_command()`: context,
  cổng, GPU, cache và batch. Đã bỏ ba cờ control vector/projection người dùng thêm.
- **Tên image:** workflow tự tạo `cutetrung/qwen128k:vN`, với `N` là số lượt build
  của GitHub. Chạy lại cùng lượt tạo `vN-r2`, `vN-r3`... để không ghi đè bản trước.
  Không cần sửa tag bằng tay. Sau khi push và kiểm tra thành công, log in
  `IMAGE DE DAN VAO VAST: ...`; tab **Summary** có ô chứa nguyên dòng để copy.
  Repository đích nằm ở `IMAGE_REPOSITORY` trong
  [.github/workflows/docker-hub.yml](.github/workflows/docker-hub.yml).
- **Khởi động:** vẫn `/usr/local/bin/start-qwen`; không cần nhớ thêm lệnh chạy model.

Dockerfile bắt đầu từ CUDA runtime, tải bộ chạy có sẵn rồi gọi
`python3 /opt/qwen/download_model.py`. Script tự lấy dung lượng và SHA256 từ
Hugging Face, tải bằng aria2 có hiển thị tiến độ rồi kiểm tra file. Nếu link dùng
`main`, build chốt commit trước khi tải để metadata khớp nội dung. Thông tin kiểm
tra được lưu trong image; khởi động không cần gọi Hugging Face hoặc tải model.

Muốn đổi model: sửa `alias` và các link trong `files`. Dùng link tải trực tiếp
`https://huggingface.co/.../resolve/.../ten-model.gguf`. Model một file chỉ cần
một link. Model nhiều shard: liệt kê đủ link theo thứ tự 00001, 00002...;
link đầu là model chính. Kiểm tra lại các tham số trong
`runtime.py`: cấu hình 256K và tensor n-gram hiện tại được chọn cho Qwen đang dùng,
không bảo đảm phù hợp mọi model. Bản llama.cpp b13101 cũng phải hỗ trợ model mới.
Tên file tự lấy từ link. Riêng model Qwen hiện tại, đặt link model trước, link
n-gram sau: script tự lưu n-gram thành tên shard `00002` để llama.cpp tìm được.
Cấu hình hiện tại đã điền sẵn đủ hai link; giữ model này thì không cần sửa gì.

**Cập nhật source này chưa tự thay đổi image đã phát hành.** Sau khi sửa config,
chạy Actions → Build Qwen 256K and push to Docker Hub → Run workflow, chờ push
thành công rồi mới dùng image đó cho lần thuê sau.

Hướng dẫn ngắn: [MODEL-CONFIG.txt](MODEL-CONFIG.txt).

> Tag cũ `prism-b12335-iq3xxs` lỗi `unknown pre-tokenizer type: qwen4`.
> Không dùng tag cũ để thuê máy mới. Bản sửa dùng llama.cpp chính thức `b13101`.
> Người dùng đã xác nhận cấu hình 256K chạy ổn trên RTX 3090 24 GB, sử dụng
> 21798 MiB VRAM. Đây chưa phải phép đo với lịch sử đầy đủ 262144 token.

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

Image 256K đã xác minh: **`cutetrung/qwen128k:v5`**.
[Build và upload thành công](https://github.com/btbaotrung90/qwen128k-docker/actions/runs/48713244389).
Image có sẵn model AtomicChat IQ3_S và bộ chạy; tổng dung lượng nén khoảng 32,56 GB.

Tag của các lần build tiếp theo được ghi ở **Summary** của [workflow thành công](https://github.com/btbaotrung90/qwen128k-docker/actions/workflows/docker-hub.yml)
và trong [BUILD-RESULT.txt](BUILD-RESULT.txt) sau khi xác minh upload.
[Docker Hub](https://hub.docker.com/r/cutetrung/qwen128k/tags): Public, linux/amd64.

Dockerfile tải model theo `model-config.json`, dùng binary có sẵn và không
biên dịch llama.cpp/CUDA. Workflow chạy trên GitHub Actions;
không cần cài Docker trên PC. Không lưu model vào GitHub Artifacts hoặc Actions cache.

- Launch mode: **Interactive shell server, SSH**.
- Port: **8888 TCP**; container disk: **64 GB**.
- On-start Script: nội dung `vast-onstart.txt`.
- Cấu hình template: `vast-template-cutetrung.txt`.

Máy thuê mới vẫn cần tải image khoảng 32,56 GB nếu chưa có cache; phí mạng tùy host.
Khi container khởi động, phần mềm và model đã có sẵn.
API key được tạo riêng ở `/var/lib/qwen/api.key`, không đóng vào image.
Log: `/var/log/qwen/server.log`.

Web báo `Server Connection Error / Access denied`: trong Bitvise chạy
`cat /var/lib/qwen/api.key`, rồi trên web chọn **Enter API Key**, dán khóa và
chọn **Save & Retry**. Dùng cùng khóa khi cấu hình agent; không gửi khóa vào chat.

## Phạm vi kiểm tra

Đã tái hiện lỗi bằng binary Prism cũ và chạy thành công binary b13101 trên cùng
vocabulary. Build kiểm tra SHA256 binary, các GGUF được khai báo và tokenizer
của model đầy đủ trước khi push. Bản cấu hình mới có kiểm thử tải thật qua aria2
với file mẫu, kiểm tra SHA256 và bộ phân tích tham số của binary llama-server.

Cấu hình yêu cầu 262144 token, một slot, KV q8_0 và bảng n-gram trên CPU.
GPU layers tự fit theo VRAM, batch/ubatch 512/128; không ép expert MoE sang CPU.
Người dùng đã xác nhận cấu hình này hoạt động trên RTX 3090 24 GB.
**Hiệu năng với lịch sử đầy đủ 256K chưa được kiểm thử độc lập.**
Không áp dụng projection control vector riêng của Strata; không khẳng định hành vi
“Uncensored” tương đương engine của tác giả model.

Nguồn và giấy phép: `SOURCES.txt`, `licenses/`.
