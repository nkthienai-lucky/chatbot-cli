# Chatbot GĐ1 — Chatbot CLI + Demo

> Project **giai đoạn 1** của [AI Engineer Roadmap](https://github.com/nkthienai-lucky/AI-Engineer-Roadmap):
> chatbot CLI streaming chạy được **2 backend** (Ollama local ↔ API thật) — đổi 1 dòng config,
> kèm demo web Gradio deploy lên Render.

## ✨ Tính năng (4 yêu cầu GĐ1)

1. **CLI chat streaming** — in từng token khi model sinh, giữ lịch sử hội thoại qua các lượt.
2. **2 backend, đổi 1 dòng config** — Ollama local hoặc bất kỳ API OpenAI-compatible nào (đã chạy thử: Ollama, xkiro, Vilao); không sửa code logic. Lưu ý: model `xiaomi/mimo-v2.6-pro` trên xkiro hiện cần gói trả phí (HTTP 403 nếu chỉ có credit khuyến mãi).
3. **System prompt tùy chỉnh** — qua biến môi trường `LLM_SYSTEM` hoặc flag `--system`.
4. **Demo web public** — Gradio ChatInterface, deploy lên Render có URL gửi cho bạn bè.

## 🚀 Chạy nhanh (5 phút)

```bash
git clone <repo-này> && cd chatbot-cli
python -m venv .venv
# Windows: .venv\Scripts\activate   |   Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env     # chỉnh config nếu cần
python chat.py
```

Yêu cầu: Python 3.10+ (đã test 3.13 và 3.14), và [Ollama](https://ollama.com/) đang chạy với model `qwen3.5:9b`
(`ollama pull qwen3.5:9b`) nếu dùng backend local.

## ⚙️ Cấu hình — "đổi 1 dòng config"

Tất cả nằm trong env vars (file `.env` — **không commit**, xem `.env.example`):

| Biến | Backend local (mặc định) | Backend API thật |
|---|---|---|
| `LLM_BASE_URL` | `http://localhost:11434/v1` | `https://api.xkiro.com/v1` |
| `LLM_API_KEY` | `ollama` (không cần key thật) | key của bạn |
| `LLM_MODEL` | `qwen3.5:9b` | `xiaomi/mimo-v2.6-pro` |
| `LLM_SYSTEM` | `Bạn là trợ lý hữu ích, trả lời bằng tiếng Việt.` | tùy chỉnh |

Giới hạn chi phí/an toàn (tuỳ chọn, áp dụng cho cả CLI và demo; để trống = mặc định):

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `LLM_MAX_TOKENS` | `4096` | Tối đa token mỗi câu trả lời (model suy luận như qwen3.5 có thể tính cả token "nghĩ" vào đây; tăng nếu câu trả lời bị rỗng) |
| `LLM_TIMEOUT` | `120` | Timeout request tới API (giây), không tự thử lại. Model local nạp lần đầu có thể mất hơn 1 phút |
| `LLM_MAX_INPUT_CHARS` | `4000` | Tin nhắn dài hơn bị từ chối; tin user trong lịch sử cũng bị cắt ở mức này |
| `LLM_MAX_ASSISTANT_CHARS` | `16000` | Mỗi câu trả lời cũ trong lịch sử bị cắt ở mức này (câu trả lời thường dài hơn câu hỏi) |
| `LLM_MAX_HISTORY_CHARS` | `64000` | Tổng độ dài lịch sử gửi kèm; vượt thì bỏ bớt lượt cũ nhất |
| `LLM_REASONING_EFFORT` | `none` với Ollama local, bỏ trống với backend khác | `none`/`minimal`/`low`/`medium`/`high`, hoặc `default` để không gửi; giá trị khác bị bỏ qua (có cảnh báo). Tắt phần "nghĩ" của model suy luận (qwen3.5) để không hết token mà không có câu trả lời |
| `LLM_MAX_HISTORY_TURNS` | `20` | Chỉ gửi N lượt hội thoại gần nhất |

Biến env để trống được coi như chưa đặt (dùng mặc định).

```bash
python chat.py                                  # backend trong .env
python chat.py --system "Bạn là cướp biển"      # đổi persona
python chat.py --system ""                      # không dùng system prompt
python chat.py --model qwen3.5:9b               # override model
```

## 🌐 Demo web (Gradio)

```bash
python app.py           # chạy local tại http://127.0.0.1:7860 (PORT sai → cảnh báo, dùng 7860)
```

Chống lạm dụng cho demo public (chỉ áp dụng cho `app.py`; lưu trong bộ nhớ, restart là reset; `0` = tắt):

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `DEMO_RATE_LIMIT_PER_MIN` | `10` | Số tin nhắn tối đa mỗi IP trong 60 giây trượt (IP lấy từ `CF-Connecting-IP`/`True-Client-IP` do Cloudflare của Render ghi; chỉ khi không có mới dùng hop đầu `X-Forwarded-For`, vốn giả mạo được) |
| `DEMO_DAILY_CAP` | `500` | Tổng số tin nhắn mỗi ngày của cả server, reset lúc 0h UTC |
| `DEMO_CONCURRENCY` | `4` | Số request xử lý song song — 1 câu trả lời chậm không chặn mọi người |

Khi bị giới hạn, demo hiện thông báo tiếng Việt thân thiện (không gọi model, và thông báo không bị gửi lại vào lịch sử hội thoại).

Deploy public (Render free — xem `render.yaml`):

1. Đẩy project lên GitHub (Render/Koyeb deploy qua kết nối Git — không upload trực tiếp được).
2. Trên [render.com](https://render.com) chọn **New → Blueprint** → kết nối repo. Render chỉ đọc `render.yaml`
   theo đường Blueprint này; tạo **Web Service** thủ công bằng form sẽ **bỏ qua** `render.yaml`
   (phải tự nhập build/start command và env).
3. Vào **Environment** của service, đặt `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`
   (secret **không** commit; server không chạy được Ollama local → trỏ tới API thật).
4. Deploy xong → lấy **URL public** gửi cho bạn bè.
5. Demo báo "không kết nối được tới mô hình" → xem **Logs** của service trên Render, tìm dòng `LLM call failed: <loại lỗi> | status=...` (không chứa API key) — ví dụ `status=403` là sai gói/số dư, `APITimeoutError` là backend không phản hồi. Đổi `LLM_BASE_URL`/`LLM_API_KEY`/`LLM_MODEL` trong Environment sẽ tự deploy lại.

> Lưu ý: spec GĐ1 gốc dùng Hugging Face Spaces, nhưng free tier không còn chạy Space Gradio
> (cần HF Pro) → dự án dùng Render free.

## 📸 Screenshot

> 🟢 **Demo live: https://chatbot-cli.onrender.com/** — mở là chat được ngay.
> (Server free sleep sau ~15 phút không dùng — lần mở đầu chờ ~50s.)

![Demo web Gradio trên Render](docs/screenshot.png)

```
$ python chat.py
[backend: http://localhost:11434/v1 | model: qwen3.5:9b]
Nhập câu hỏi (exit/quit để thoát).

Bạn: Tên tôi là Nam, nhớ nhé.
Bot: Vâng, tôi đã ghi nhớ tên của bạn là Nam rồi ạ. Rất vui được đồng hành cùng bạn!
Bạn: tên tôi là gì?
Bot: Tên của bạn là **Nam** ạ! Tôi đã nhớ rõ rồi đấy, Nam ơi! 😊
```

## ✅ Checklist nghiệm thu (DoD GĐ1)

- [x] `python chat.py` chạy được, stream mượt (flush từng token)
- [x] Đổi model/backend không sửa code logic (chỉ đổi env var)
- [x] System prompt tùy chỉnh (`LLM_SYSTEM` / `--system`)
- [x] Lịch sử hội thoại giữ đúng ("câu trước tôi hỏi gì?")
- [x] Demo URL hoạt động, gửi được cho bạn bè xem — **https://chatbot-cli.onrender.com/** (đã test API trả lời đúng qua URL public)
- [x] README có hướng dẫn chạy
- [x] Ảnh chụp UI demo (`docs/screenshot.png`, chụp từ demo live)
- [x] Không hard-code API key (key chỉ nằm trong `.env` gitignored / Environment của Render)

## 🧪 Test

```bash
pip install -r requirements-dev.txt
pytest -q
```

## 📁 Cấu trúc

```
chatbot-cli/
├── chat.py              # entrypoint CLI: chat loop, streaming, flag --system/--model
├── config.py            # config qua env vars (đổi backend = đổi env)
├── llm.py               # wrapper OpenAI-compatible, chuẩn hoá/cắt lịch sử hội thoại
├── app.py               # Gradio ChatInterface (deploy Render), concurrency limit
├── limits.py            # chống lạm dụng demo: rate limit theo IP + trần request/ngày
├── render.yaml          # Render Blueprint (New -> Blueprint)
├── tests/               # pytest: llm, app.respond, chat loop, config, limits
├── docs/screenshot.png  # ảnh chụp demo web
├── pytest.ini
├── requirements.txt     # openai, gradio>=6.0,<7, python-dotenv
├── requirements-dev.txt # -r requirements.txt + pytest
├── .env.example         # template cấu hình (không chứa key thật)
└── README.md
```
