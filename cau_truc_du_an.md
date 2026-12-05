# Cấu trúc dự án sơ thảo: Cube-Bot MK1 (SIM-01)

## 1. Hiện trạng `code.html`

Một file duy nhất chứa toàn bộ:

- Giao diện: viewport 3D và khung chat (Tailwind CDN)
- Mô hình robot 3D (Three.js r128, OrbitControls)
- Màn hình OLED vẽ bằng Canvas với 5 biểu cảm: `idle`, `speaking`, `happy`, `thinking`, `surprised`
- Gọi Gemini trực tiếp từ trình duyệt, có bộ trả lời giả lập dự phòng
- Lịch sử hội thoại chỉ nằm trong RAM, tải lại trang là mất

## 2. Kiến trúc đề xuất

```
Trình duyệt (3D + Chat)  ──HTTP──>  Backend FastAPI  ──>  AI Provider
                                          │
                                          └──>  Cơ sở dữ liệu
```

- **Frontend:** Vite, JavaScript (ES Modules), Three.js, Tailwind
- **Backend:** Python, FastAPI
- **AI:** nhiều nhà cung cấp, đổi được model, giữ API key ở backend

## 3. Cây thư mục

```
cube-bot/
├── frontend/
│   ├── index.html                     # Chỉ chứa khung và điểm gắn
│   ├── package.json
│   ├── vite.config.js
│   ├── tailwind.config.js
│   ├── styles/
│   │   └── global.css                 # Reset, màu, font, Tailwind
│   ├── components/                    # Giao diện: HTML + CSS + JS
│   │   ├── viewport-header/
│   │   ├── expression-bar/
│   │   ├── chat-header/
│   │   ├── message-list/
│   │   ├── typing-indicator/
│   │   ├── quick-prompts/
│   │   ├── chat-input/
│   │   │   ├── chat-input.html
│   │   │   ├── chat-input.css
│   │   │   └── chat-input.js
│   │   └── model-selector/            # Mỗi thư mục có đủ 3 file
│   └── js/
│       ├── main.js                    # Khởi tạo, vòng lặp animate
│       ├── state/
│       │   └── robotState.js          # Trạng thái dùng chung
│       │
│       ├── environment/               # Không gian 3D
│       │   ├── scene.js               # Scene, renderer, resize
│       │   ├── camera.js              # Camera, controls, đặt lại góc nhìn
│       │   ├── lighting.js
│       │   └── cuttingMat.js          # Mặt bàn lưới
│       │
│       ├── robot/                     # Hình khối robot
│       │   ├── buildRobot.js          # Ghép các bộ phận
│       │   ├── geometry.js            # createBeveledBox
│       │   ├── materials.js           # Vật liệu, vân nhựa PLA
│       │   └── parts/
│       │       ├── base.js            # Đế cao su
│       │       ├── body.js            # Khối thân
│       │       ├── screenFrame.js     # Viền và mặt màn hình
│       │       ├── headphone.js       # Quai, cầu trên
│       │       ├── earKnob.js         # Chụp tai, núm xanh
│       │       └── cable.js           # Dây nguồn
│       │
│       ├── face/                      # Giao diện khuôn mặt
│       │   ├── faceDisplay.js         # Canvas, nền, scanline
│       │   ├── faceController.js      # Đổi biểu cảm, hẹn giờ nói
│       │   ├── drawUtils.js           # drawRoundedRect
│       │   ├── animations/
│       │   │   ├── blink.js           # Chớp mắt
│       │   │   └── eyeLook.js         # Đảo mắt
│       │   └── expressions/
│       │       ├── index.js           # Danh sách biểu cảm
│       │       ├── idle.js
│       │       ├── speaking.js
│       │       ├── happy.js
│       │       ├── thinking.js
│       │       └── surprised.js
│       │
│       ├── interaction/
│       │   └── knobClick.js           # Raycaster
│       ├── chat/
│       │   └── chatController.js      # Điều phối gửi, nhận
│       └── api/
│           ├── chatApi.js
│           └── modelApi.js
│
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── core/
│   │   │   └── config.py           # Đọc biến môi trường
│   │   ├── api/
│   │   │   ├── chat.py
│   │   │   ├── conversations.py
│   │   │   ├── models.py           # Danh sách, đổi model
│   │   │   └── training.py
│   │   ├── services/
│   │   │   ├── providers/          # Mỗi nhà cung cấp một file
│   │   │   │   ├── base.py         # Interface chung
│   │   │   │   ├── factory.py      # Chọn provider theo model
│   │   │   │   ├── gemini.py       # Schema, retry
│   │   │   │   ├── openai.py
│   │   │   │   └── ollama.py       # Model chạy trên máy
│   │   │   ├── model_service.py    # Lưu model của phiên chat
│   │   │   ├── prompts.py          # System prompt dùng chung
│   │   │   ├── fallback_brain.py   # localSimulatorBrain
│   │   │   └── chat_service.py
│   │   ├── schemas/                # Kiểu dữ liệu request/response
│   │   ├── models/                 # Model ORM
│   │   └── db/                     # Kết nối, migration
│   ├── tests/
│   ├── requirements.txt
│   └── .env.example
│
├── docs/
├── .gitignore
└── README.md
```

### Quy ước module frontend

- `components/`: phần người dùng thấy dạng HTML. Mỗi component tự nạp HTML (`?raw`) và CSS của mình, export `mount(element)`.
- `js/`: logic và 3D. `environment/`, `robot/`, `face/` vẽ bằng WebGL và Canvas nên không có HTML, CSS.
- Style dùng class Tailwind; file `.css` chỉ chứa phần Tailwind không làm gọn được.
- Component không gọi trực tiếp nhau, giao tiếp qua `chatController.js` hoặc `state/`.
- Mỗi bộ phận robot và mỗi biểu cảm vẫn là một file riêng.

### Để app nhẹ hơn

- Dùng Vite để gộp, nén và tách gói khi build.
- Build Tailwind thay cho bản CDN.
- Nạp phần ít dùng bằng `import()` khi cần.
- Chỉ vẽ lại màn hình mặt khi hình thay đổi hoặc giới hạn khoảng 30 FPS.
- Giới hạn `pixelRatio` và giảm độ phân giải bóng đổ trên máy yếu.

## 4. API sơ thảo

| Method | Đường dẫn | Chức năng |
|---|---|---|
| POST | `/api/chat` | Gửi tin nhắn, nhận `reply` và `postExpression` |
| GET | `/api/conversations` | Danh sách phiên chat |
| GET | `/api/conversations/{id}/messages` | Xem lại hội thoại |
| DELETE | `/api/conversations/{id}` | Xóa log |
| GET | `/api/models` | Danh sách model đang bật |
| PATCH | `/api/conversations/{id}/settings` | Đổi model của phiên chat |
| POST | `/api/messages/{id}/feedback` | Đánh giá câu trả lời |
| GET | `/api/training/export` | Xuất dữ liệu huấn luyện |

### Luồng đổi model

1. Frontend lấy danh sách từ `GET /api/models`.
2. Người dùng chọn model, frontend gọi `PATCH .../settings` với `model_id`.
3. Backend lưu vào `conversation_settings`.
4. Tin nhắn tiếp theo: `factory.py` chọn provider tương ứng.
5. Mọi provider trả về cùng dạng `{reply, postExpression}`.

## 5. Lộ trình

1. **Tách file:** chia `code.html` theo cây trên, giữ nguyên logic.
2. **Backend:** chuyển phần gọi Gemini sang FastAPI.
3. **Lưu trữ:** ghi hội thoại vào database.
4. **Huấn luyện:** thêm đánh giá, sửa câu trả lời, xuất dữ liệu.
5. **Phần cứng:** kết nối robot thật, màn hình và núm xoay.

## 6. Điểm cần xử lý trong code hiện tại

- `apiKey` đang rỗng. Nếu môi trường chạy không tự chèn key, mỗi tin nhắn chờ khoảng 7 giây thử lại rồi mới dùng câu giả lập.
- Không đặt API key thật vào frontend vì người dùng xem được.
- Khi gọi AI thất bại, tin nhắn người dùng vẫn nằm trong `conversationHistory` mà không có câu trả lời đi kèm.
- Các nút gợi ý nhanh không bị khóa khi đang chờ, có thể gửi chồng.
- Tên model Gemini đang viết cứng, nên đưa vào `.env` và kiểm tra còn được hỗ trợ không.

## 7. Prompt cho bước tách file

```
Nhiệm vụ: Tách code.html thành cấu trúc frontend/ như tài liệu này.

Ràng buộc:
- Giữ nguyên logic, giao diện, thông số 3D và nội dung tiếng Việt.
- Chỉ di chuyển code và thêm import/export cần thiết.
- Dùng Vite và ES Modules. Thay onclick/onsubmit bằng addEventListener
  trong từng component.
- Cài three@0.128.0 qua npm, import OrbitControls từ examples/jsm.
- Build Tailwind, giữ nguyên bảng màu và font.
- Chưa tạo backend, chưa sửa lỗi. Nếu thấy lỗi thì chỉ liệt kê.

Kiểm tra sau khi tách (chạy bằng npm run dev):
- 5 nút biểu cảm hoạt động
- Bấm núm xanh chuyển sang "Đang nói"
- Gửi tin nhắn, chip gợi ý, Xóa log, đặt lại góc nhìn hoạt động
- Console không có lỗi mới
```