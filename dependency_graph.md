# Dependency Graph & Workflow Map — Mika

> Phân tích chỉ đọc (không sửa/xoá bất kỳ file nào trong repo). Mọi nút và mũi tên đều lấy từ code thật (import, gọi hàm, FQN trong body, manifest, Gradle). Tên file/module giữ nguyên.
> Nguồn: `repo_clone/Mika` @ commit `2ed6eddf7` (v0.1.60).

---

## 0. Phạm vi & phương pháp

**Phạm vi đọc:**

| Nhóm | Số lượng | Cách đọc |
|---|---|---|
| File Kotlin/Java (`core/src`, `app/src`) | **3.184** (1.722 main; phần còn lại test/testFixtures/androidTest/chatgptCheck) | Quét tự động: `package` + `import` + tham chiếu FQN trong body — **0 lỗi parse, 0 wildcard import** |
| File Go (`companions/relay`) | 9 | Đọc tay (`main.go`, `gateway.go`, `web.go`, `store.go` + test) |
| Python/shell (`tools/`, `plugins/`, `eval/`, `companions/`) | ~66 | Đọc tay entry + docstring |
| JS (assets & console relay) | 12 | Liệt kê, đọc entry |
| Config | `settings.gradle.kts`, `build.gradle.kts` (root, `:core`, `:app`), `gradle.properties`, `libs.versions.toml`, `AndroidManifest.xml` | Đọc tay |
| Tài liệu thiết kế | `docs/dev/architecture.md` (837 dòng), `roadmap.md`, `capabilities.md` | Đọc tay, dùng đối chiếu (không dùng làm nguồn edge) |

**Phương pháp dựng graph:** edge = "package A import/tham chiếu FQN package B" (resolve về package khai báo dài nhất, nên hàm/property top-level không tạo package ma). Phân tích **Tarjan SCC** để tìm vòng. **BFS từ entry points** để tìm node không tới được. Threshold của sơ đồ: edge layer ≥ 45 tham chiếu, core ≥ 25, app ≥ 30 (edge yếu hơn bị ẩn để sơ đồ đọc được — đầy đủ trong bảng module).

**Hạn chế (nói rõ):** (1) edge dựa trên *import/FQN tĩnh* — gọi hàm gián tiếp qua interface không hiện; (2) wiring bằng Intent/manifest không phải edge compile, được xử lý riêng bằng cách lấy entry từ manifest; (3) 409 cặp package chỉ liên kết qua FQN (không qua `import`) — danh sách ở mục 6.

---

## 1. Entry points

### 1.1 Android — `app/src/main/AndroidManifest.xml` (43 thành phần, 100% khớp file)

| Loại | Thành phần (tên đầy đủ `com.wangzan101.mika.*`) |
|---|---|
| Application | `MikaApp` (composition root) |
| Activity | `ui.MainActivity`, `ui.terminal.TerminalActivity`, `ui.viewer.FileViewerActivity`, `miniapp.MiniAppActivity`, `miniapp.MiniAppImportActivity`, `takeover.TakeoverActivity`, `web.WebTakeoverActivity`, `self.SelfNotificationActivity`, `selfcheck.SelfCheckTargetActivity`, `assist.MikaAssistActivity` |
| Service | `task.TaskService`, `a11y.MikaAccessibilityService`, `wechat.WechatService`, `telegram.TelegramService`, `discord.DiscordService`, `slack.SlackService`, `mcp.McpService`, `sandbox.SandboxService`, `calls.MikaInCallService`, `calls.CallStandbyService`, `voicecall.VoiceCallService`, `proactive.NoticeListenerService`, `capsule.CapsuleTileService`, `assist.MikaRecognitionService`, `assist.MikaVoiceInteractionService`, `assist.MikaVoiceSessionService`, `settings.ChatGptSignInService` |
| Receiver | `task.TriggerAlarmReceiver` (trong `task/TriggerRuntime.kt:410`), `setup.BootRestoreReceiver`, `setup.PairingCodeReceiver`, `calls.OwnerReplyReceiver` (+ `calls.CallNotificationAction` trong `calls/CallService.kt:220`), `teach.TeachReceiver` |
| Provider | `shell.HelperHandoffProvider`, `about.UpdateFilesProvider`, `chat.AttachFilesProvider`, `web.WebFilesProvider`, `media.VideoPlaybackFilesProvider`, `miniapp.MiniAppFilesProvider`, `ui.ReportFilesProvider`, `rikka.shizuku.ShizukuProvider` (thư viện ngoài — `libs.shizuku.provider`, `app/build.gradle.kts:145`) |

### 1.2 Không phải Android

| Entry | File | Vai trò |
|---|---|---|
| Go gateway | `companions/relay/main.go` (`func main`, line 24) | Gateway HTTPS/WSS tự host: `/mcp`, `/api/v1`, console web (`relay/web/*.js`) |
| Python connector | `companions/mika-feishu/src/mika_feishu/__main__.py` | Kết nối Feishu, giao việc cho điện thoại qua task API |
| Python CLI/skill | `companions/mika/` (`pyproject.toml`, `scripts/mika_desk/*.js`) | CLI `mika` cho máy tính + Agent skill |
| Gradle (đặc biệt) | `core/build.gradle.kts:82-100` — source set `chatgptCheck` + task `chatgptSignInCheck` (JavaExec) | Chạy `core.model.chatgpt.check.ChatGptSignInCheckKt` trên máy tính |
| Gradle (build) | `settings.gradle.kts` (include `:core`, `:app`), `./gradlew updateReadme` (dùng `core.docs`) | Build & sinh index |
| Công cụ dev | `plugins/build.py`, `tools/*.py` (i18n, sandbox runtime, release, MCP catalog…) | Đóng plugin zip, build môi trường sandbox, phát hành |
| Eval | `app/src/androidTest/.../eval/EvalRunTest` + `eval/tasks/**/*.json` (143 đề) | Chạy đề trên máy thật qua đường `TaskService` thật |
| Test | `core/src/test`, `app/src/test`, `app/src/androidTest` (1.235+ file) | Unit-test + instrumentation |

---

## 2. Dependency Graph

### 2.1 Sơ đồ tầng (14 layer, edge ≥ 45 tham chiếu; trọng số = số tham chiếu import/FQN)

```mermaid
flowchart TD
  subgraph L0sg["AI / Model (core)"]
    L0["AI (core)"]
  end
  subgraph L9sg["An toàn (core)"]
    L9["Safety (core)"]
  end
  subgraph L1sg["App root (MikaApp)"]
    L1["App root"]
  end
  subgraph L2sg["Capability (core)"]
    L2["Capabilities (core)"]
  end
  subgraph L11sg["Dịch vụ/Feature (app)"]
    L11["Services/Feature (app)"]
  end
  subgraph L13sg["Giao diện (app)"]
    L13["UI/Feature (app)"]
  end
  subgraph L4sg["Hạ tầng (core)"]
    L4["Infra (core)"]
  end
  subgraph L5sg["Học (core)"]
    L5["Learning (core)"]
  end
  subgraph L7sg["MCP/Remote (core)"]
    L7["Remote/MCP (core)"]
  end
  subgraph L10sg["Màn hình & Observation (core)"]
    L10["Screen/Observation (core)"]
  end
  subgraph L6sg["Mạng (core)"]
    L6["Net (core)"]
  end
  subgraph L8sg["Runtime (core)"]
    L8["Runtime (core)"]
  end
  subgraph L12sg["Test (androidTest)"]
    L12["Test (androidTest)"]
  end
  subgraph L3sg["Tính năng (core)"]
    L3["Features (core)"]
  end
  L11 -->|2966| L13
  L13 -->|1939| L0
  L11 -->|1164| L3
  L2 -->|1136| L0
  L11 -->|1098| L8
  L13 -->|1096| L11
  L11 -->|821| L2
  L11 -->|813| L0
  L0 -->|704| L8
  L13 -->|680| L1
  L0 -->|602| L10
  L11 -->|540| L1
  L11 -->|505| L10
  L2 -->|456| L10
  L8 -->|424| L0
  L10 -->|413| L0
  L3 -->|390| L0
  L13 -->|386| L3
  L11 -->|372| L4
  L13 -->|367| L8
  L0 -->|349| L5
  L5 -->|333| L0
  L13 -->|301| L4
  L13 -->|270| L5
  L0 -->|261| L9
  L11 -->|258| L5
  L0 -->|256| L4
  L2 -->|235| L8
  L0 -->|214| L2
  L13 -->|197| L2
  L1 -->|150| L13
  L4 -->|147| L0
  L11 -->|137| L7
  L1 -->|131| L11
  L9 -->|126| L0
  L8 -->|122| L2
  L13 -->|122| L10
  L3 -->|108| L8
  L5 -->|100| L8
  L13 -->|95| L6
  L2 -->|94| L3
  L7 -->|94| L3
  L9 -->|94| L10
  L0 -->|90| L3
  L0 -->|77| L6
  L8 -->|76| L10
  L5 -->|68| L10
  L7 -->|58| L8
  L7 -->|57| L0
  L3 -->|52| L10
  L12 -->|49| L13
```

**Đọc sơ đồ:** mũi tên `A -->|n| B` nghĩa là "A phụ thuộc B, n tham chiếu". Hướng thống nhất: **app → core** (469 cặp), **core → app = 0 cặp compile** (xem mục 6.3).

### 2.2 Sơ đồ package bên `core` (edge ≥ 25)

```mermaid
flowchart TD
  C0["core.action"]
  C1["core.agent"]
  C2["core.assembly"]
  C3["core.cap.audio"]
  C4["core.cap.channel"]
  C5["core.cap.devicefiles"]
  C6["core.cap.image"]
  C7["core.cap.phone"]
  C8["core.cap.root"]
  C9["core.cap.sandbox"]
  C10["core.cap.transcribe"]
  C11["core.cap.video"]
  C12["core.cap.web"]
  C13["core.export"]
  C14["core.export.json"]
  C15["core.export.markdown"]
  C16["core.frontdesk"]
  C17["core.general"]
  C18["core.learn.knowledge"]
  C19["core.learn.memory"]
  C20["core.learn.replay"]
  C21["core.learn.skills"]
  C22["core.learn.teach"]
  C23["core.mcp"]
  C24["core.miniapp"]
  C25["core.model"]
  C26["core.model.chatgpt.check"]
  C27["core.model.decision"]
  C28["core.model.usage"]
  C29["core.net"]
  C30["core.proactive"]
  C31["core.prompt"]
  C32["core.remote"]
  C33["core.run"]
  C34["core.run.record"]
  C35["core.run.trace"]
  C36["core.safety.gate"]
  C37["core.safety.guard"]
  C38["core.safety.verify"]
  C39["core.screen.observation"]
  C40["core.screen.uistate"]
  C41["core.screen.uistate.tools"]
  C42["core.screen.user"]
  C43["core.screen.vision"]
  C44["core.search"]
  C45["core.self"]
  C46["core.testing"]
  C47["core.tool"]
  C48["core.trigger"]
  C49["core.workspace"]
  C1 -->|819| C25
  C17 -->|462| C47
  C7 -->|283| C47
  C1 -->|211| C47
  C7 -->|201| C40
  C12 -->|192| C47
  C1 -->|192| C46
  C41 -->|176| C47
  C30 -->|155| C25
  C12 -->|148| C40
  C1 -->|142| C34
  C47 -->|131| C25
  C28 -->|128| C25
  C40 -->|121| C47
  C47 -->|121| C40
  C41 -->|112| C40
  C1 -->|106| C33
  C1 -->|101| C40
  C1 -->|92| C18
  C1 -->|84| C2
  C0 -->|83| C40
  C0 -->|77| C36
  C23 -->|74| C32
  C0 -->|72| C25
  C0 -->|71| C47
  C38 -->|68| C25
  C17 -->|68| C39
  C24 -->|68| C25
  C9 -->|67| C47
  C47 -->|64| C12
  C1 -->|63| C39
  C16 -->|63| C1
  C45 -->|61| C47
  C23 -->|59| C24
  C47 -->|59| C2
  C36 -->|58| C40
  C1 -->|57| C0
  C1 -->|57| C31
  C27 -->|53| C25
  C16 -->|52| C25
  C17 -->|52| C31
  C0 -->|52| C34
  C47 -->|52| C43
  C9 -->|48| C49
  C24 -->|48| C47
  C21 -->|44| C18
  C24 -->|44| C33
  C1 -->|43| C19
  C1 -->|43| C20
  C1 -->|42| C37
  C46 -->|41| C25
  C20 -->|40| C47
  C0 -->|39| C37
  C32 -->|38| C23
  C11 -->|38| C47
  C2 -->|37| C47
  C0 -->|37| C33
  C47 -->|37| C36
  C19 -->|36| C25
  C7 -->|36| C31
  C11 -->|36| C25
  C6 -->|36| C47
  C6 -->|35| C25
  C47 -->|35| C39
  C3 -->|34| C47
  C10 -->|34| C47
  C43 -->|34| C25
  C33 -->|34| C25
  C47 -->|33| C33
  C17 -->|32| C19
  C5 -->|32| C49
  C4 -->|32| C47
  C15 -->|32| C13
  C23 -->|32| C33
  C17 -->|31| C30
  C22 -->|30| C21
  C22 -->|30| C25
  C17 -->|30| C48
  C3 -->|30| C25
  C42 -->|30| C40
  C17 -->|29| C33
  C47 -->|29| C1
  C0 -->|29| C1
  C34 -->|29| C46
  C44 -->|28| C29
  C24 -->|28| C31
  C12 -->|28| C31
  C1 -->|28| C9
  C1 -->|27| C12
  C8 -->|27| C47
  C47 -->|27| C9
  C1 -->|26| C42
  C1 -->|26| C38
  C18 -->|26| C21
  C40 -->|26| C43
  C47 -->|26| C18
  C34 -->|26| C25
  C35 -->|26| C25
  C26 -->|26| C25
  C20 -->|25| C25
  C14 -->|25| C13
  C33 -->|25| C1
```

### 2.3 Sơ đồ package bên `app` (edge ≥ 30)

```mermaid
flowchart TD
  A0["about"]
  A1["about.ui"]
  A2["browser"]
  A3["browser.ui"]
  A4["calls"]
  A5["calls.briefing"]
  A6["calls.ui"]
  A7["cap.phone.a11y"]
  A8["cap.phone.setup"]
  A9["cap.phone.shell"]
  A10["cap.sandbox"]
  A11["cap.web"]
  A12["capsule"]
  A13["capsule.region"]
  A14["capsule.ui"]
  A15["channel"]
  A16["chat"]
  A17["chat.ui"]
  A18["com.wangzan101.mika"]
  A19["device.ui"]
  A20["discord"]
  A21["files.ui"]
  A22["i18n"]
  A23["mcp.ui"]
  A24["media"]
  A25["memory.ui"]
  A26["miniapp"]
  A27["miniapp.ui"]
  A28["proactive"]
  A29["settings"]
  A30["settings.ui"]
  A31["settings.ui.models"]
  A32["skills.ui"]
  A33["slack"]
  A34["task"]
  A35["task.ui"]
  A36["telegram.ui"]
  A37["ui"]
  A38["ui.components"]
  A39["ui.theme"]
  A40["voice"]
  A41["voice.cascade"]
  A42["voice.model"]
  A43["voice.model.adapters"]
  A44["voice.ondevice"]
  A45["voice.ui"]
  A46["voicecall"]
  A47["voicecall.ui"]
  A48["wechat.ui"]
  A31 -->|450| A29
  A45 -->|412| A42
  A30 -->|398| A38
  A17 -->|306| A39
  A31 -->|296| A38
  A17 -->|248| A16
  A45 -->|247| A38
  A35 -->|194| A38
  A34 -->|189| A29
  A6 -->|180| A38
  A17 -->|166| A38
  A23 -->|158| A38
  A17 -->|147| A29
  A6 -->|137| A4
  A17 -->|136| A18
  A30 -->|129| A29
  A34 -->|125| A18
  A38 -->|125| A39
  A42 -->|122| A40
  A30 -->|116| A39
  A6 -->|114| A39
  A27 -->|114| A38
  A42 -->|107| A43
  A31 -->|106| A39
  A35 -->|104| A39
  A42 -->|104| A29
  A37 -->|101| A17
  A40 -->|95| A42
  A3 -->|92| A2
  A34 -->|92| A22
  A45 -->|91| A40
  A43 -->|89| A42
  A43 -->|88| A40
  A17 -->|86| A34
  A30 -->|86| A18
  A42 -->|84| A4
  A37 -->|81| A18
  A45 -->|80| A44
  A34 -->|79| A7
  A12 -->|78| A17
  A17 -->|77| A22
  A37 -->|76| A39
  A12 -->|76| A39
  A6 -->|73| A42
  A47 -->|71| A46
  A34 -->|70| A16
  A37 -->|70| A29
  A45 -->|70| A31
  A17 -->|69| A10
  A3 -->|68| A38
  A1 -->|68| A38
  A12 -->|65| A18
  A24 -->|65| A42
  A12 -->|64| A7
  A34 -->|63| A10
  A5 -->|62| A4
  A31 -->|61| A18
  A31 -->|61| A42
  A45 -->|58| A39
  A6 -->|58| A18
  A3 -->|58| A39
  A1 -->|58| A0
  A12 -->|58| A34
  A4 -->|58| A42
  A40 -->|57| A29
  A31 -->|56| A22
  A16 -->|56| A29
  A35 -->|55| A18
  A12 -->|55| A22
  A4 -->|54| A18
  A32 -->|54| A38
  A35 -->|52| A22
  A45 -->|50| A29
  A43 -->|50| A44
  A37 -->|48| A31
  A37 -->|48| A30
  A37 -->|46| A22
  A23 -->|46| A29
  A30 -->|46| A22
  A33 -->|44| A15
  A20 -->|44| A15
  A14 -->|44| A38
  A44 -->|43| A42
  A1 -->|42| A39
  A27 -->|42| A39
  A23 -->|42| A39
  A37 -->|41| A38
  A18 -->|41| A29
  A34 -->|41| A42
  A21 -->|40| A16
  A17 -->|40| A37
  A9 -->|40| A7
  A28 -->|40| A29
  A18 -->|39| A34
  A7 -->|38| A9
  A26 -->|38| A27
  A36 -->|38| A38
  A41 -->|36| A40
  A41 -->|36| A42
  A40 -->|34| A22
  A45 -->|34| A18
  A25 -->|34| A38
  A12 -->|34| A38
  A47 -->|32| A39
  A46 -->|32| A4
  A12 -->|32| A13
  A2 -->|31| A11
  A27 -->|31| A26
  A6 -->|30| A31
  A19 -->|30| A38
  A37 -->|30| A34
  A29 -->|30| A12
  A48 -->|30| A38
  A6 -->|30| A45
  A21 -->|30| A38
  A17 -->|30| A21
  A24 -->|30| A29
  A28 -->|30| A38
  A8 -->|30| A7
```

### 2.4 Đường quan trọng (critical path) — đã đối chiếu từng dòng code

```mermaid
flowchart LR
    subgraph INPUT["Điểm vào"]
        CHAT["chat/ui/DeskChatOps.kt<br/>(trang chat, capsule)"]
        CHAN["Kênh: WeChat/TG/Discord/Slack<br/>+ McpService"]
        TRIG["TriggerAlarmReceiver<br/>(lịch/điều kiện)"]
    end

    CHAT --> DR["frontdesk/DeskRegistry.kt<br/>:68 TaskService.start()"]
    CHAN --> TS2["task/TaskService.kt<br/>:539 startChannel / :547 startMcp"]
    TRIG --> TS3["task/TaskService.kt<br/>:510 startTrigger"]

    DR --> TS["task/TaskService.kt<br/>:79 TaskCenter&lt;TaskRun&gt;"]
    TS2 --> TS
    TS3 --> TS
    TS --> TC["task/TaskRegistry.kt:28<br/>TaskCenter (1 Run/hội thoại, FIFO)"]
    TC --> TR["task/TaskRun.kt:118<br/>execute() :774"]
    TR --> AA["task/RunAgentStage.kt:56<br/>assembleAgent()"]
    AA --> AL["core/agent/AgentLoop.kt<br/>run() :269"]
    AL --> MC["core/agent/ModelCaller.kt<br/>AgentLoop.kt:207 (4 giao thức model)"]
    AL --> TD["core/tool/ToolDispatcher.kt<br/>execute(:235, ActionPass)"]
    TD --> AE["core/action/ActionExecutor.kt<br/>:52 class / run() :77 / pass :69"]
    AE --> CAP["capability: core/cap/* + app/cap/*<br/>(phone · web · sandbox · calls)"]
    CAP --> OBS["core/screen/observation/Observation"]
    OBS --> EV["core/safety/verify/<br/>EvidenceLedger → AnswerSources"]
    AL --> OUT["core/run/Outbox.kt:28<br/>ghi trước, gửi sau"]
    OUT --> CS["chat/ConversationStore.kt<br/>(TaskRun.kt:804)"]
    CS --> UI["chat/ui — trả lời hiển thị"]
```

Bằng chứng đối chiếu (grep, có dòng):

- `MikaApp.kt:288` → `TaskService.ensureChannels(app)`; `DeskRegistry.kt:68` → `TaskService.start(app, words, child, …)`; `DeskRegistry.kt:183` → `TaskService.answer(…)`.
- `TaskService.kt:79` khởi tạo `TaskCenter<TaskRun>(…)`, `TaskService.kt:86` tạo `TaskRun(c, g, this, scope, freeSlot())`.
- `TaskRun.kt:774 suspend fun execute(priorTurns)` → `:820 assembleAgent(...)` → `:822 agent.run(pr.runSpec, inbox)`.
- `RunAgentStage.kt:97` → `AgentLoop(...)`; `RunToolStage.kt:124` → `AgentLoop(...)` cho sub-agent (`spawn_agent`).
- `AgentLoop.kt:207` → `ModelCaller(model, tools, router, …)`; `AgentLoop.kt:436` → `ActionExecutor(tools, guards, confirmations, …)` (tạo trong `LoopSession`).
- `ActionExecutor.kt:69` — `private val pass = ActionPass()` (**constructor `internal`**: chỉ class này tạo được → không thể lách cửa sổ thực thi).
- Đường MCP phụ: `core/mcp/McpServer.kt:49` tự tạo `ActionExecutor` riêng (máy tính gọi tool → cùng cửa sổ thực thi).

---

## 3. Workflow map (runtime: input → output)

```mermaid
sequenceDiagram
    participant U as Nguồn (chat/capsule/kênh/trigger/MCP)
    participant FD as FrontDesk (core.frontdesk)
    participant TS as TaskService + TaskCenter (app.task)
    participant TR as TaskRun (app.task)
    participant AL as AgentLoop (core.agent)
    participant MC as ModelCaller (core.model)
    participant TD as ToolDispatcher (core.tool)
    participant AE as ActionExecutor (core.action)
    participant CP as Capability (core.cap.* + app.cap.*)
    participant OB as Outbox → ConversationStore

    U->>FD: một câu nói (hoặc trigger/kênh/MCP giao việc)
    FD->>TS: TaskService.start(goal, conversationId)
    TS->>TS: 1 Run mỗi hội thoại · song song giữa các hội thoại (PhoneSeats)
    TS->>TR: TaskRun.execute(priorTurns) [TaskRun.kt:774]
    TR->>TR: assembleAgent (lắp capability theo RunSpec)
    TR->>AL: agent.run(spec, inbox) [:822]
    loop Vòng lặp AgentLoop (chỉ điều phối)
        AL->>MC: hỏi model (OpenAI-compat / Responses / Anthropic / Gemini)
        MC-->>AL: tool call hoặc câu trả lời (streaming)
        AL->>TD: dispatch(call, pass)
        TD->>AE: ActionPass (internal, không lách được)
        AE->>AE: guard → kiểm tra khóa màn → phán định không thể đảo/xin phép → thực thi → kiểm tra sau → ghi record
        AE->>CP: gọi capability (màn hình ảo / WebView / sandbox / call)
        CP-->>AE: Observation (đọc màn hình, kết quả)
        AE-->>TD: ToolExecution (+ EvidenceLedger)
        Note over AL: RunInbox: steer (đệm lời) / answer / confirm / cancel — hủy request đang chờ, nối lịch sử, không mất chữ đã hiện
        AL->>AL: ToolDispatcher.gather → AnswerSources (nguồn từ EvidenceLedger, không do model bịa)
    end
    AL-->>TR: TaskState (kết thúc: trả lời / end_not_done / guard dừng)
    TR->>OB: ghi vào Outbox trước (Pending→Attempting→Delivered/Uncertain)
    OB-->>U: trả lời vào ConversationStore + thông báo / gửi lại kênh
    TR->>TR: settleOutcome (OutcomeJudge: Done/Partial/NotPossible/Unknown) + học (LearnGate → trí nhớ/kỹ năng/route)
```

**Các nhánh input khác cùng đi vào một đường:**

1. **Chat / capsule / trang web hỏi** → `DeskChatOps.kt` → `DeskRegistry` (`core.frontdesk.DeskBrain`) → `TaskService.start`.
2. **Kênh (WeChat/Telegram/Discord/Slack)** → service kênh (`ChannelLinkRuntime`) → `channelTaskGateway` → `TaskService.startChannel` (dedup theo message id, `Outbox` trả về đúng kênh).
3. **Máy tính (CLI/MCP)** → `McpService` → `TaskService.startMcp` (luôn chế độ Ask, không bao giờ bước thanh toán) → cùng `ActionExecutor`.
4. **Lịch/điều kiện** → `TriggerAlarmReceiver` (`TriggerRuntime.kt:410`) → `TaskService.startTrigger` (đăng ký bàn giao `triggerHandoff` trước khi giao việc, chống mất giữa chừng).
5. **Sau tiến trình bị giết** → `RunRecovery` (một cửa sổ duy nhất) → đánh dấu `Interrupted`, báo đúng một lần theo sổ `Outbox`, không tiếp tục từ giữa.
6. **Dừng** → `Cancel` đi qua `RunInbox` (không xếp hàng sau steer) → `StopSummary` viết vài dòng "đã làm gì" rồi kết thúc.

---

## 4. Bảng module

Cột *imports*/*imported by* = số package đích/nguồn (đếm từ 2.005 cạnh tĩnh) + 3 tên tiêu biểu. `path` viết tắt, bỏ tiền tố `com.wangzan101.mika.`.

| # | path (bỏ `com.wangzan101.mika.`) | purpose | imports (số pkg · tiêu biểu) | imported by (số pkg · tiêu biểu) | status |
|---|---|---|---|---|---|
| 1 | `android.util` | Log giả cho JVM unit-test (test shadow) | — | — | test-only (shadow Log) |
| 2 | `com.wangzan101.mika` | MikaApp — Application class, composition root | 61 · `i18n`, `core.action`, `core.model` +58 | 80 · `core.proactive`, `core.device.shell`, `voice` +77 | main + test |
| 3 | `a11y` | Accessibility service của Mika (đọc/điều khiển màn hình) | 1 · `cap.phone.a11y` | 3 · `core.device.shell`, `cap.phone.a11y`, `settings` | main + test |
| 4 | `about` | Trang About, kiểm tra & cài cập nhật APK | 23 · `com.wangzan101.mika`, `download`, `core.net` +20 | 11 · `voice.ui`, `selfcheck`, `about.ui` +8 | main + test |
| 5 | `about.ui` | UI trang About | 12 · `com.wangzan101.mika`, `about`, `chat.ui` +9 | 3 · `chat.ui`, `ui`, `settings.ui` | main + test |
| 6 | `acceptance` | Test acceptance trên máy thật (androidTest) | 12 · `chat.ui`, `core.agent`, `core.frontdesk` +9 | — | androidTest-only |
| 7 | `assist` | Trợ lý số mặc định: long-press nút nguồn | 2 · `assistant`, `ui` | — | main |
| 8 | `assistant` | Panel trợ lý (gọi từ hệ thống) | 14 · `com.wangzan101.mika`, `assistant.ui`, `cap.phone.a11y` +11 | 2 · `assistant.ui`, `assist` | main |
| 9 | `assistant.ui` | UI panel trợ lý | 9 · `com.wangzan101.mika`, `assistant`, `cap.phone` +6 | 2 · `assistant`, `capsule.ui` | main |
| 10 | `backup` | Sao lưu/khôi phục (BackupEngine) | 10 · `voice.model`, `core.workspace`, `settings` +7 | 10 · `backup.ui`, `com.wangzan101.mika`, `calls` +7 | main + test |
| 11 | `backup.ui` | UI sao lưu | 10 · `com.wangzan101.mika`, `backup`, `ui.theme` +7 | 2 · `ui`, `settings.ui` | main + test |
| 12 | `browser` | Trình duyệt WebView cho người dùng | 11 · `com.wangzan101.mika`, `core.cap.web`, `i18n` +8 | 6 · `acceptance`, `browser.ui`, `ui` +3 | main + test |
| 13 | `browser.ui` | UI trình duyệt | 20 · `com.wangzan101.mika`, `browser`, `i18n` +17 | 5 · `ui`, `calls.ui`, `chat.ui` +2 | main + test |
| 14 | `calls` | AI nghe/gọi điện — service & runtime | 26 · `device`, `cap.phone.a11y`, `com.wangzan101.mika` +23 | 14 · `calls.ui`, `voicecall.ui`, `com.wangzan101.mika` +11 | main + test |
| 15 | `calls.briefing` | Tóm tắt & việc cần làm sau cuộc gọi | 4 · `com.wangzan101.mika`, `calls`, `i18n` +1 | 2 · `calls.ui`, `calls` | main + test |
| 16 | `calls.instructions` | Instruction cho AI trong lúc gọi | 2 · `backup`, `calls` | 2 · `calls.ui`, `calls` | main + test |
| 17 | `calls.persona` | Persona của AI nghe/gọi điện | 8 · `com.wangzan101.mika`, `calls`, `core.model` +5 | 2 · `calls`, `calls.ui` | main + test |
| 18 | `calls.templates` | Mẫu prompt cho AI calls | 2 · `backup`, `core.calls` | 2 · `calls`, `calls.ui` | main + test |
| 19 | `calls.ui` | UI trang AI calls | 22 · `calls.instructions`, `ui.theme`, `com.wangzan101.mika` +19 | 3 · `voice.ui`, `ui`, `settings.ui` | main + test |
| 20 | `cap` | Điểm lắp capability phía Android | 4 · `cap.phone.a11y`, `cap.web`, `core.cap.web` +1 | 4 · `cap.sandbox`, `cap.phone.setup`, `cap.phone.shell` +1 | main + test |
| 21 | `cap.audio` | Capability tổng hợp giọng (TTS, Android) | 1 · `core.model` | 2 · `com.wangzan101.mika`, `media` | main |
| 22 | `cap.image` | Capability sinh ảnh (Android) | 1 · `core.cap.image` | 2 · `com.wangzan101.mika`, `media` | main |
| 23 | `cap.phone` | Capability phone — lắp & port Android | 6 · `core.learn.knowledge`, `cap.phone.setup`, `cap.phone.shell` +3 | 18 · `selfcheck`, `cap.sandbox`, `cap.phone.a11y` +15 | main |
| 24 | `cap.phone.a11y` | Đọc cây điều khiển + thao tác trên màn hình ảo | 25 · `a11y`, `core.screen.uistate`, `ui` +22 | 29 · `acceptance`, `chat.ui`, `selfcheck` +26 | main + test |
| 25 | `cap.phone.display` | Màn hình ảo (AgentDisplay) & khung hình | 9 · `cap.phone`, `cap.phone.a11y`, `cap.phone.shell` +6 | 6 · `ui`, `eval`, `cap.phone.a11y` +3 | main + test |
| 26 | `cap.phone.setup` | Cài đặt wireless debugging / helper (wizard) | 19 · `cap.phone`, `cap.phone.a11y`, `core.device.shell` +16 | 13 · `cap.phone.shell`, `com.wangzan101.mika`, `chat.ui` +10 | main + test |
| 27 | `cap.phone.shell` | Helper shell process (danh tính shell) | 16 · `cap.phone.a11y`, `core.tool`, `shell` +13 | 12 · `task`, `cap.phone.a11y`, `cap.phone.display` +9 | main + test |
| 28 | `cap.phone.shell.adb` | ADB client nội tại của helper | 1 · `core.device.adb` | 2 · `about`, `cap.phone.setup` | main + test |
| 29 | `cap.phonedata` | Đọc/ghi dữ liệu điện thoại trực tiếp (Android) | 7 · `com.wangzan101.mika`, `cap.phone.a11y`, `core.screen.uistate` +4 | 1 · `com.wangzan101.mika` | main + test |
| 30 | `cap.root` | Capability root (Android) | 3 · `cap`, `core.cap.root`, `core.device.shell` | 1 · `task` | main + test |
| 31 | `cap.sandbox` | Sandbox Linux — Android impl | 21 · `core.cap.sandbox`, `core.workspace`, `com.wangzan101.mika` +18 | 27 · `chat.ui`, `terminal`, `task` +24 | main + test |
| 32 | `cap.web` | Trình duyệt WebView cho task (Android impl) | 26 · `com.wangzan101.mika`, `core.cap.web`, `cap.phone` +23 | 13 · `ui`, `eval`, `com.wangzan101.mika` +10 | main + test |
| 33 | `cap.web.cdp` | DevTools protocol client (Android) | 6 · `core.cap.web.cdp`, `cap.web`, `core.cap.web` +3 | 2 · `cap.web`, `com.wangzan101.mika` | main + test |
| 34 | `capsule` | Viên nang bấm nổi (floating capsule) | 29 · `com.wangzan101.mika`, `cap.phone.a11y`, `i18n` +26 | 14 · `ui`, `settings`, `settings.ui` +11 | main + test |
| 35 | `capsule.region` | Vùng/ranh giới của viên nang | 7 · `core.screen.uistate`, `com.wangzan101.mika`, `i18n` +4 | 1 · `capsule` | main + test |
| 36 | `capsule.ui` | UI viên nang | 11 · `com.wangzan101.mika`, `capsule`, `chat.ui` +8 | 3 · `settings.ui`, `capsule`, `miniapp` | main |
| 37 | `channel` | Lớp chung kênh: keep-alive, ChannelInbox, policy | 14 · `core.run`, `core.workspace`, `com.wangzan101.mika` +11 | 13 · `com.wangzan101.mika`, `wechat`, `wechat.ui` +10 | main + test |
| 38 | `channel.ui` | UI trang kênh | 4 · `com.wangzan101.mika`, `channel`, `ui.components` +1 | 4 · `wechat.ui`, `slack.ui`, `discord.ui` +1 | main |
| 39 | `chat` | Lưu trữ hội thoại (ConversationStore, codec) | 21 · `com.wangzan101.mika`, `core.agent`, `core.trigger` +18 | 27 · `files.ui`, `chat.ui`, `task` +24 | main + test |
| 40 | `chat.ui` | Trang chat — giao diện chính | 50 · `com.wangzan101.mika`, `core.model`, `settings` +47 | 24 · `voice.ui`, `acceptance`, `calls.ui` +21 | main + test |
| 41 | `core` | Test rules & docs consistency (test-only) | 2 · `core.assembly`, `core.frontdesk` | 1 · `core.agent` | test/testFixtures-only |
| 42 | `core.action` | ActionExecutor — cửa sổ thực thi duy nhất | 21 · `core.run.record`, `core.tool`, `core.safety.gate` +18 | 26 · `core.agent`, `core.calls`, `core.self` +23 | main + test |
| 43 | `core.agent` | AgentLoop, ModelCaller, ContextBuilder, StopRules | 33 · `core.model`, `core.net`, `core.screen.user` +30 | 68 · `core.model`, `core.model.usage`, `core.frontdesk` +65 | main + test |
| 44 | `core.assembly` | Lắp capability/tool theo RunSpec (RunAssembler) | 34 · `core.model`, `core.prompt`, `core.tool` +31 | 48 · `core.frontdesk`, `core`, `core.agent` +45 | main + test |
| 45 | `core.calls` | Công cụ phone_call_* (core) | 12 · `core.tool`, `core.action`, `core.capability` +9 | 8 · `core.assembly`, `core.remote`, `core.mcp` +5 | main + test |
| 46 | `core.cap.audio` | Interface capability audio | 8 · `core.model`, `core.action`, `core.prompt` +5 | 3 · `core.assembly`, `core.tool`, `media` | main + test |
| 47 | `core.cap.channel` | Interface capability kênh | 4 · `core.capability`, `core.prompt`, `core.tool` +1 | 3 · `core.assembly`, `core.tool`, `channel` | main + test |
| 48 | `core.cap.devicefiles` | Capability đọc file trên máy | 9 · `core.workspace`, `core.capability`, `core.prompt` +6 | 4 · `core.assembly`, `core.tool`, `files.ui` +1 | main + test |
| 49 | `core.cap.discord` | Client protocol Discord | 1 · `core.run` | 4 · `core.run`, `discord`, `discord.ui` +1 | main + test |
| 50 | `core.cap.image` | Interface capability sinh ảnh | 8 · `core.model`, `core.tool`, `core.capability` +5 | 6 · `core.assembly`, `core.action`, `core.tool` +3 | main + test |
| 51 | `core.cap.mcp` | MCP client (kết nối server MCP) | 13 · `core.action`, `core.capability`, `core.prompt` +10 | 7 · `core.assembly`, `core.mcp`, `mcp.ui` +4 | main + test |
| 52 | `core.cap.phone` | Công cụ phone_* (core) | 17 · `core.agent`, `core.model`, `core.prompt` +14 | 11 · `core.assembly`, `core.action`, `core.screen.uistate` +8 | main + test |
| 53 | `core.cap.phonedata` | Interface capability dữ liệu phone | 11 · `core.action`, `core.capability`, `core.prompt` +8 | 5 · `core.assembly`, `core.action`, `core.tool` +2 | main + test |
| 54 | `core.cap.root` | Capability root (core) | 12 · `core.action`, `core.prompt`, `core.screen.observation` +9 | 5 · `core.assembly`, `core.agent`, `core.tool` +2 | main + test |
| 55 | `core.cap.sandbox` | Công cụ run_command / workspace (core) | 12 · `core.workspace`, `core.capability`, `core.learn.knowledge` +9 | 23 · `core.assembly`, `core.agent`, `core.learn.knowledge` +20 | main + test |
| 56 | `core.cap.slack` | Client protocol Slack | 1 · `core.run` | 3 · `core.run`, `slack`, `slack.ui` | main + test |
| 57 | `core.cap.telegram` | Client protocol Telegram | 1 · `core.run` | 4 · `core.run`, `telegram`, `telegram.ui` +1 | main + test |
| 58 | `core.cap.transcribe` | Chuyển âm thành chữ (transcribe) | 8 · `core.model`, `core.prompt`, `core.screen.observation` +5 | 4 · `core.assembly`, `core.tool`, `media` +1 | main + test |
| 59 | `core.cap.video` | Capability sinh video | 8 · `core.tool`, `core.action`, `core.model` +5 | 3 · `core.assembly`, `core.tool`, `media` | main + test |
| 60 | `core.cap.web` | Công cụ web_* (core) | 17 · `core.learn.knowledge`, `core.net`, `core.prompt` +14 | 28 · `core.agent`, `core.assembly`, `core.cap.phone` +25 | main + test |
| 61 | `core.cap.web.cdp` | CDP protocol (core) | 2 · `core.cap.web`, `core.screen.uistate` | 4 · `core.cap.web`, `core.screen.uistate`, `cap.web` +1 | main + test |
| 62 | `core.cap.wechat` | Client protocol WeChat | 1 · `core.run` | 3 · `core.run`, `wechat`, `wechat.ui` | main + test |
| 63 | `core.capability` | Interface Capability / CapabilityProvider | 6 · `core.learn.knowledge`, `core.safety.guard`, `core.screen.observation` +3 | 20 · `core.agent`, `core.calls`, `core.assembly` +17 | main + test |
| 64 | `core.device` | DeviceProfile: nhận diện hãng & skin hệ thống | — | 13 · `core.selfcheck`, `core.remote`, `core.mcp` +10 | main + test |
| 65 | `core.device.access` | Quyền truy cập app của Mika | — | 12 · `core.agent`, `core.action`, `core.screen.uistate` +9 | main |
| 66 | `core.device.adb` | ADB protocol (TLS, ghép cặp, identity) | 1 · `core.workspace` | 5 · `core.model.oauth`, `core.device.shell`, `about` +2 | main + test |
| 67 | `core.device.shell` | Handshake, khôi phục helper shell | 4 · `core.device.adb`, `shell`, `a11y` +1 | 23 · `core.screen.uistate`, `about.ui`, `cap.phone.a11y` +20 | main + test |
| 68 | `core.docs` | Sinh chỉ mục README (updateReadme) | 1 · `core.learn.knowledge` | 1 · `settings` | test/testFixtures-only |
| 69 | `core.eval` | Hạ tầng eval: hooks, chấm điểm (core) | 8 · `core.run.record`, `core.safety.verify`, `core.screen.observation` +5 | 4 · `core.safety.verify`, `core.screen.uistate`, `core.run.record` +1 | main + test |
| 70 | `core.export` | Xuất hội thoại: Markdown/JSON/zip | 7 · `core.agent`, `core.miniapp`, `core.model` +4 | 4 · `core.export.markdown`, `core.export.json`, `export` +1 | main + test |
| 71 | `core.export.json` | Backend xuất JSON | 1 · `core.export` | 2 · `core.export`, `export` | main |
| 72 | `core.export.markdown` | Backend xuất Markdown | 1 · `core.export` | 2 · `core.export`, `export` | main + test |
| 73 | `core.frontdesk` | DeskBrain — logic FrontDesk thuần (core) | 7 · `core.agent`, `core.model`, `core.net` +4 | 11 · `core.model.usage`, `core.assembly`, `core` +8 | main + test |
| 74 | `core.general` | Tool chung: ask_user, end_not_done, schedule_task… | 24 · `core.prompt`, `core.screen.observation`, `core.screen.user` +21 | 7 · `core.agent`, `core.learn.memory`, `core.assembly` +4 | main + test |
| 75 | `core.learn.knowledge` | Học kiến thức app/web từ task | 13 · `core.safety.guard`, `core.learn.skills`, `core.learn.teach` +10 | 26 · `core.docs`, `core.agent`, `core.learn.replay` +23 | main + test |
| 76 | `core.learn.memory` | Trí nhớ: fact / preference / procedure | 14 · `core.model`, `core.run.record`, `core.screen.observation` +11 | 15 · `core.agent`, `core.learn.knowledge`, `core.learn.skills` +12 | main + test |
| 77 | `core.learn.replay` | Ghi & phát lại kinh nghiệm (route) | 18 · `core.miniapp`, `core.tool`, `core.run.record` +15 | 11 · `core.agent`, `core.action`, `core.screen.uistate` +8 | main + test |
| 78 | `core.learn.skills` | Kỹ năng cá nhân: soạn, import, thử, thu hồi | 15 · `core.learn.knowledge`, `core.learn.memory`, `core.miniapp` +12 | 17 · `core.agent`, `core.learn.knowledge`, `core.learn.teach` +14 | main + test |
| 79 | `core.learn.teach` | Dạy Mika bằng mẫu (teach) | 6 · `core.learn.knowledge`, `core.learn.memory`, `core.learn.skills` +3 | 4 · `core.learn.knowledge`, `teach`, `teach.ui` +1 | main + test |
| 80 | `core.mcp` | MCP server — máy tính điều khiển Mika | 15 · `core.calls`, `core.tool`, `core.device` +12 | 5 · `core.remote`, `task`, `com.wangzan101.mika` +2 | main + test |
| 81 | `core.miniapp` | Mini-app: manifest, store, công cụ miniapp_* | 14 · `core.model`, `core.model.decision`, `core.screen.observation` +11 | 21 · `core.agent`, `core.learn.replay`, `core.learn.skills` +18 | main + test |
| 82 | `core.model` | 4 adapter model + ModelCatalog + ModelName | 8 · `core.net`, `core.model.usage`, `core.run.trace` +5 | 85 · `core.model.chatgpt`, `core.model.oauth`, `core.model.usage` +82 | main + test |
| 83 | `core.model.chatgpt` | Đăng nhập bằng tài khoản ChatGPT (OAuth) | 3 · `core.model`, `core.model.oauth`, `core.net` | 3 · `core.model.chatgpt.check`, `settings`, `settings.ui.models` | main + test |
| 84 | `core.model.chatgpt.check` | Kiểm thử đăng nhập ChatGPT (source set chatgptCheck) | 2 · `core.model`, `core.model.chatgpt` | — | nguồn riêng chatgptCheck (Gradle) |
| 85 | `core.model.decision` | Router model (ModelRouter, chọn model nhẹ) | 4 · `core.model`, `core.model.usage`, `core.net` +1 | 7 · `core.learn.replay`, `core.miniapp`, `ui` +4 | main + test |
| 86 | `core.model.oauth` | OAuth PKCE dùng chung (loopback) | 3 · `core.model`, `core.net`, `core.device.adb` | 5 · `core.model.chatgpt`, `core.cap.mcp`, `settings` +2 | main + test |
| 87 | `core.model.usage` | Sổ token usage, pricing, cost estimate | 5 · `core.model`, `core.agent`, `core.frontdesk` +2 | 17 · `core.model`, `core.model.decision`, `core.agent` +14 | main + test |
| 88 | `core.net` | HTTP, proxy, rate limit, địa phương | 2 · `core.agent`, `core.model` | 33 · `core.model`, `core.model.chatgpt`, `core.model.oauth` +30 | main + test |
| 89 | `core.proactive` | Chủ động đọc notification (logic core) | 9 · `core.model`, `core.learn.memory`, `core.agent` +6 | 9 · `core.agent`, `core.learn.memory`, `core.assembly` +6 | main + test |
| 90 | `core.prompt` | Nạp prompt & persona | 6 · `core.model`, `core.assembly`, `core.learn.knowledge` +3 | 43 · `core.agent`, `core.calls`, `core.self` +40 | main + test |
| 91 | `core.remote` | Giao thức remote CLI/MCP (core) | 10 · `core.agent`, `core.miniapp`, `core.device` +7 | 10 · `core.mcp`, `core.general`, `task` +7 | main + test |
| 92 | `core.run` | RunSpec, RunInbox, Outbox, hợp đồng run | 17 · `core.action`, `core.miniapp`, `core.tool` +14 | 39 · `core.agent`, `core.learn.replay`, `core.assembly` +36 | main + test |
| 93 | `core.run.record` | RunEvent — nhật ký từng bước của run | 20 · `core.net`, `core.screen.observation`, `core.workspace` +17 | 40 · `core.model.usage`, `core.agent`, `core.selfcheck` +37 | main + test |
| 94 | `core.run.trace` | Trace OTLP chi tiết | 7 · `core.model`, `core.run.record`, `core.tool` +4 | 7 · `core.model`, `core.agent`, `core.run.record` +4 | main + test |
| 95 | `core.safety.gate` | Cổng xác nhận, phán định không thể đảo | 10 · `core.screen.uistate`, `core.action`, `core.net` +7 | 24 · `core.agent`, `core.calls`, `core.learn.replay` +21 | main + test |
| 96 | `core.safety.guard` | Guard chống kẹt/lặp, kiểm tra script (JsSource) | 3 · `core.prompt`, `core.model`, `core.tool` | 16 · `core.agent`, `core.learn.knowledge`, `core.capability` +13 | main + test |
| 97 | `core.safety.verify` | EvidenceLedger, AnswerSources, Verifier | 9 · `core.model`, `core.run.record`, `core.screen.observation` +6 | 8 · `core.agent`, `core.learn.skills`, `core.eval` +5 | main + test |
| 98 | `core.screen.map` | Screen map theo app (bản đồ màn hình) | 2 · `core.run.record`, `core.learn.replay` | 4 · `core.agent`, `core.learn.replay`, `knowledge` +1 | main + test |
| 99 | `core.screen.observation` | Observation — đơn vị quan sát duy nhất | 2 · `core.model`, `core.tool` | 25 · `core.model`, `core.agent`, `core.learn.skills` +22 | main + test |
| 100 | `core.screen.uistate` | Cây điều khiển, chờ ổn định, gõ chữ, UntilWait | 20 · `core.learn.replay`, `core.tool`, `core.action` +17 | 36 · `core.agent`, `core.learn.replay`, `core.assembly` +33 | main + test |
| 101 | `core.screen.uistate.tools` | Tool đọc màn hình (observe, find…) | 7 · `core.prompt`, `core.screen.uistate`, `core.tool` +4 | 2 · `core.cap.phone`, `core.cap.web` | main |
| 102 | `core.screen.user` | Màn hình do người dùng gửi lên | 4 · `core.screen.uistate`, `core.model`, `core.prompt` +1 | 13 · `core.agent`, `core.assembly`, `core.general` +10 | main + test |
| 103 | `core.screen.vision` | Mô tả ảnh cho model nhìn | 4 · `core.model`, `core.prompt`, `core.screen.uistate` +1 | 18 · `core.assembly`, `core.safety.verify`, `core.screen.uistate` +15 | main + test |
| 104 | `core.screen.visual` | Khung hình, xem lại màn hình | 2 · `core.prompt`, `core.tool` | 6 · `core.screen.uistate`, `core.screen.uistate.tools`, `core.tool` +3 | main + test |
| 105 | `core.search` | Nhà cung cấp tìm kiếm web | 2 · `core.net`, `core.model` | 6 · `core.assembly`, `core.general`, `core.tool` +3 | main + test |
| 106 | `core.self` | Tool thao tác Mika chính nó (self_*) | 6 · `core.action`, `core.prompt`, `core.tool` +3 | 6 · `core.assembly`, `core.general`, `core.tool` +3 | main + test |
| 107 | `core.selfcheck` | Tự kiểm tương thích (core) | 3 · `core.run.record`, `core.device`, `core.model` | 3 · `selfcheck`, `ui`, `selfcheck.ui` | main + test |
| 108 | `core.testing` | Helper chung cho test | 8 · `core.agent`, `core.model`, `core.assembly` +5 | 19 · `core.agent`, `core.calls`, `core.learn.replay` +16 | test/testFixtures-only |
| 109 | `core.tool` | ToolDispatcher, AgentTool, ToolRegistry, ActionPass | 41 · `core.model`, `core.prompt`, `core.safety.gate` +38 | 54 · `core.agent`, `core.calls`, `core.self` +51 | main + test |
| 110 | `core.trigger` | Định nghĩa lịch & điều kiện (TriggerDefinition) | 7 · `core.run`, `core.screen.observation`, `core.assembly` +4 | 11 · `core.calls`, `core.assembly`, `core.general` +8 | main + test |
| 111 | `core.workspace` | Workspace sandbox: đường dẫn, đọc/ghi file | — | 56 · `core.cap.sandbox`, `core.model.usage`, `core.self` +53 | main + test |
| 112 | `device` | Hồ sơ thiết bị Android (DeviceProfiles, app) | 6 · `cap.phone.shell`, `core.device`, `cap.phone.a11y` +3 | 13 · `com.wangzan101.mika`, `calls`, `pocket` +10 | main + test |
| 113 | `device.ui` | UI trang thiết bị | 8 · `com.wangzan101.mika`, `settings`, `settings.ui.models` +5 | 3 · `task.ui`, `settings.ui`, `mcp.ui` | main + test |
| 114 | `diag` | Chẩn đoán: log vòng xoay, crash, info sao chép | 2 · `com.wangzan101.mika`, `core.workspace` | 7 · `com.wangzan101.mika`, `record`, `about` +4 | main + test |
| 115 | `discord` | Runtime kênh Discord (app) | 10 · `com.wangzan101.mika`, `channel`, `core.cap.discord` +7 | 5 · `com.wangzan101.mika`, `discord.ui`, `settings.ui` +2 | main + test |
| 116 | `discord.ui` | UI Discord | 8 · `com.wangzan101.mika`, `channel`, `channel.ui` +5 | 1 · `settings.ui` | main |
| 117 | `download` | Trình tải có kiểm chứng (VerifiedDownload) | 2 · `about`, `voice.ondevice` | 3 · `voice.ui`, `voice.ondevice`, `about` | main + test |
| 118 | `eval` | Eval trên máy thật (androidTest) | 19 · `cap.phone.a11y`, `cap.phone.display`, `cap.web` +16 | — | androidTest-only |
| 119 | `export` | Xuất hội thoại phía app (share, HTML) | 17 · `com.wangzan101.mika`, `ui`, `chat` +14 | 1 · `chat.ui` | main + test |
| 120 | `export.html` | Backend xuất HTML | 1 · `core.export` | 1 · `export` | main + test |
| 121 | `files.ui` | Trang File | 19 · `com.wangzan101.mika`, `chat`, `chat.ui` +16 | 4 · `cap.sandbox`, `chat.ui`, `ui` +1 | main + test |
| 122 | `frontdesk` | FrontDesk Android: DeskRegistry, DeskNotifier | 17 · `com.wangzan101.mika`, `core.frontdesk`, `core.prompt` +14 | 10 · `com.wangzan101.mika`, `voice.cascade`, `calls` +7 | main + test |
| 123 | `i18n` | Ngôn ngữ giao diện (13 ngôn ngữ) | 1 · `com.wangzan101.mika` | 56 · `com.wangzan101.mika`, `voice`, `wechat.ui` +53 | main + test |
| 124 | `knowledge` | Lưu trữ & trang kiến thức app/web (app) | 6 · `core.learn.knowledge`, `core.workspace`, `core.screen.map` +3 | 3 · `com.wangzan101.mika`, `task`, `memory` | main + test |
| 125 | `mcp` | Kết nối máy tính: MCP runtime & trang | 18 · `core.cap.mcp`, `core.cap.sandbox`, `core.workspace` +15 | 7 · `task`, `ui`, `com.wangzan101.mika` +4 | main + test |
| 126 | `mcp.ui` | UI kết nối máy tính | 16 · `core.cap.mcp`, `settings`, `com.wangzan101.mika` +13 | 2 · `ui`, `settings.ui` | main + test |
| 127 | `media` | Port ảnh/audio/video & đọc to (app) | 20 · `cap.phone.a11y`, `core.screen.uistate`, `core.screen.vision` +17 | 7 · `com.wangzan101.mika`, `assistant`, `task` +4 | main + test |
| 128 | `memory` | Lưu trữ trí nhớ phía app | 12 · `core.learn.memory`, `core.workspace`, `settings` +9 | 12 · `acceptance`, `eval`, `com.wangzan101.mika` +9 | main + test |
| 129 | `memory.ui` | UI trang trí nhớ | 16 · `com.wangzan101.mika`, `core.learn.memory`, `settings.ui.models` +13 | 9 · `ui`, `settings.ui`, `calls.ui` +6 | main + test |
| 130 | `miniapp` | Runtime mini-app Android (MiniApps, Activity) | 24 · `core.miniapp`, `com.wangzan101.mika`, `capsule` +21 | 13 · `eval`, `com.wangzan101.mika`, `backup` +10 | main + test |
| 131 | `miniapp.ui` | UI mini-app | 8 · `com.wangzan101.mika`, `core.miniapp`, `i18n` +5 | 3 · `chat.ui`, `ui`, `miniapp` | main |
| 132 | `plugin` | Cài & quản lý plugin (zip) | 5 · `core.tool`, `com.wangzan101.mika`, `core.learn.skills` +2 | 3 · `com.wangzan101.mika`, `plugin.ui`, `task` | main + test |
| 133 | `plugin.ui` | UI plugin | 5 · `com.wangzan101.mika`, `i18n`, `plugin` +2 | 1 · `settings.ui` | main |
| 134 | `pocket` | Chế độ túi: chống chạm khi task đang chạy | 5 · `com.wangzan101.mika`, `cap.phone.a11y`, `device` +2 | 2 · `settings.ui`, `task` | main + test |
| 135 | `proactive` | Lắng nghe notification (app) | 21 · `com.wangzan101.mika`, `ui.theme`, `core.proactive` +18 | 8 · `core.proactive`, `com.wangzan101.mika`, `proactive.ui` +5 | main + test |
| 136 | `proactive.ui` | UI chủ động | 8 · `com.wangzan101.mika`, `cap.phone.a11y`, `core.model.usage` +5 | 2 · `proactive`, `settings.ui` | main + test |
| 137 | `record` | Lưu run record & timeline (app) | 6 · `com.wangzan101.mika`, `core.run.trace`, `core.run.record` +3 | 12 · `task.ui`, `ui`, `eval` +9 | main + test |
| 138 | `sandbox` | Sandbox service (app) | 1 · `cap.sandbox` | 2 · `com.wangzan101.mika`, `cap.sandbox` | main |
| 139 | `self` | Triển khai tool self phía Android | 12 · `com.wangzan101.mika`, `core.self`, `ui` +9 | 3 · `com.wangzan101.mika`, `task`, `ui` | main + test |
| 140 | `selfcheck` | Tự kiểm tương thích (app) | 17 · `about`, `cap.phone`, `cap.phone.a11y` +14 | 3 · `cap.phone.display`, `selfcheck.ui`, `cap.phone.shell` | main + test |
| 141 | `selfcheck.ui` | UI self-check | 11 · `com.wangzan101.mika`, `about`, `cap.phone.setup` +8 | 2 · `ui`, `settings.ui` | main |
| 142 | `settings` | Cài đặt, nhà cung cấp model, key mã hóa, FeatureFlags | 45 · `capsule`, `core.model`, `core.model.usage` +42 | 53 · `core.model`, `voice.ui`, `wechat.ui` +50 | main + test |
| 143 | `settings.ui` | UI cài đặt | 56 · `com.wangzan101.mika`, `core.device.shell`, `settings` +53 | 15 · `about.ui`, `ui`, `settings.ui.models` +12 | main + test |
| 144 | `settings.ui.models` | UI cấu hình model & provider | 18 · `com.wangzan101.mika`, `core.model`, `settings` +15 | 16 · `calls.ui`, `chat.ui`, `task.ui` +13 | main + test |
| 145 | `setup` | Wizard cài đặt phone control | 5 · `cap.phone.setup`, `task`, `diag` +2 | 1 · `cap.phone.setup` | main |
| 146 | `setup.ui` | UI wizard cài đặt | 5 · `com.wangzan101.mika`, `i18n`, `ui.components` +2 | 3 · `settings.ui.models`, `ui`, `settings.ui` | main + test |
| 147 | `shell` | Trình chạy helper shell phía app | 2 · `com.wangzan101.mika`, `cap.phone.shell` | 11 · `core.device.shell`, `task`, `cap.phone.a11y` +8 | main + test |
| 148 | `skills` | Lưu kỹ năng cá nhân (app) | 4 · `core.learn.knowledge`, `core.learn.skills`, `core.workspace` +1 | 6 · `memory.ui`, `task`, `skills.ui` +3 | main + test |
| 149 | `skills.ui` | UI kỹ năng | 10 · `com.wangzan101.mika`, `chat`, `core.learn.knowledge` +7 | 4 · `teach.ui`, `ui`, `memory` +1 | main |
| 150 | `slack` | Runtime kênh Slack (app) | 10 · `com.wangzan101.mika`, `channel`, `core.cap.slack` +7 | 4 · `com.wangzan101.mika`, `slack.ui`, `settings.ui` +1 | main + test |
| 151 | `slack.ui` | UI Slack | 8 · `com.wangzan101.mika`, `channel`, `channel.ui` +5 | 1 · `settings.ui` | main |
| 152 | `takeover` | Chuyển quyền nắm màn hình chính | 10 · `com.wangzan101.mika`, `cap.phone.a11y`, `cap.phone.shell` +7 | 8 · `files.ui`, `chat.ui`, `ui` +5 | main + test |
| 153 | `task` | TaskService, TaskCenter, TaskRun, TriggerRuntime | 81 · `com.wangzan101.mika`, `cap.phone.a11y`, `core.agent` +78 | 35 · `acceptance`, `files.ui`, `chat` +32 | main + test |
| 154 | `task.ui` | UI task, timeline, trang lịch | 29 · `com.wangzan101.mika`, `core.model`, `settings` +26 | 3 · `ui`, `chat.ui`, `settings.ui` | main + test |
| 155 | `teach` | Quy trình dạy Mika (app) | 15 · `task`, `core.learn.teach`, `core.workspace` +12 | 4 · `ui`, `com.wangzan101.mika`, `teach.ui` +1 | main + test |
| 156 | `teach.ui` | UI teach | 9 · `com.wangzan101.mika`, `chat.ui`, `core.learn.knowledge` +6 | 1 · `ui` | main |
| 157 | `telegram` | Runtime kênh Telegram (app) | 12 · `channel`, `core.agent`, `core.cap.telegram` +9 | 5 · `com.wangzan101.mika`, `telegram.ui`, `wechat` +2 | main + test |
| 158 | `telegram.ui` | UI Telegram | 8 · `com.wangzan101.mika`, `channel`, `channel.ui` +5 | 1 · `settings.ui` | main |
| 159 | `terminal` | Terminal Hub — shell cho người dùng | 6 · `com.wangzan101.mika`, `cap.sandbox`, `core.cap.sandbox` +3 | 2 · `com.wangzan101.mika`, `ui.terminal` | main + test |
| 160 | `ui` | MainActivity, Navigation, thành phần toàn cục | 64 · `com.wangzan101.mika`, `cap.phone.a11y`, `chat.ui` +61 | 32 · `wechat.ui`, `acceptance`, `calls.ui` +29 | main + test |
| 161 | `ui.components` | Component dùng chung | 6 · `ui.theme`, `com.wangzan101.mika`, `ui` +3 | 36 · `device.ui`, `ui`, `settings.ui` +33 | main + test |
| 162 | `ui.terminal` | Trang terminal | 8 · `com.wangzan101.mika`, `cap.sandbox`, `chat` +5 | 2 · `chat.ui`, `settings.ui` | main |
| 163 | `ui.theme` | Theme & màu | 3 · `settings`, `ui.components`, `task` | 41 · `voice.ui`, `wechat.ui`, `calls.ui` +38 | main + test |
| 164 | `ui.viewer` | Trình xem tệp | 5 · `com.wangzan101.mika`, `ui.theme`, `ui` +2 | 3 · `chat.ui`, `files.ui`, `miniapp` | main + test |
| 165 | `voice` | Danh mục & cài giọng nói | 8 · `voice.ondevice`, `core.model`, `i18n` +5 | 19 · `voice.ui`, `capsule`, `com.wangzan101.mika` +16 | main + test |
| 166 | `voice.cascade` | Nhận diện giọng cascade | 11 · `voice`, `calls`, `core.frontdesk` +8 | 3 · `calls`, `calls.persona`, `voicecall.ui` | main + test |
| 167 | `voice.model` | Model ASR/TTS trong thư mục giọng | 8 · `calls`, `core.model`, `voice.ondevice` +5 | 16 · `voice`, `voice.ui`, `settings.ui.models` +13 | main + test |
| 168 | `voice.model.adapters` | Adapter model giọng nói | 8 · `calls`, `voice.model`, `i18n` +5 | 6 · `voice`, `voice.model`, `voice.cascade` +3 | main + test |
| 169 | `voice.ondevice` | Nhận diện ngoại tuyến (offline pack) | 8 · `voice.model`, `i18n`, `voice` +5 | 8 · `voice`, `voice.ui`, `com.wangzan101.mika` +5 | main + test |
| 170 | `voice.ui` | UI giọng nói | 16 · `com.wangzan101.mika`, `chat.ui`, `ui.theme` +13 | 10 · `browser.ui`, `settings.ui.models`, `assistant` +7 | main + test |
| 171 | `voice.vendors` | Nhà cung cấp giọng nói | 5 · `core.model`, `voice.model`, `settings` +2 | 2 · `voice.model`, `voice.model.adapters` | main + test |
| 172 | `voicecall` | Cuộc gọi giọng trong app (VoiceDeskBridge) | 9 · `core.frontdesk`, `com.wangzan101.mika`, `ui` +6 | 2 · `voicecall.ui`, `ui` | main + test |
| 173 | `voicecall.ui` | UI cuộc gọi giọng | 18 · `com.wangzan101.mika`, `calls`, `core.agent` +15 | 2 · `chat.ui`, `ui` | main + test |
| 174 | `web` | Web takeover & trang web (app) | 1 · `cap.web` | 1 · `cap.web` | main |
| 175 | `wechat` | Runtime kênh WeChat (app) | 17 · `core.cap.wechat`, `cap.sandbox`, `channel` +14 | 4 · `wechat.ui`, `com.wangzan101.mika`, `task` +1 | main + test |
| 176 | `wechat.ui` | UI WeChat | 10 · `com.wangzan101.mika`, `core.cap.wechat`, `settings` +7 | 1 · `settings.ui` | main + test |

---

## 5. Module không sử dụng (không tới được từ entry point nào)

Phân tích BFS từ **toàn bộ 43 thành phần manifest + Application**, cộng FQN trong body (409 edge FQN được tính thêm). Kết quả: **172/176 package tới được**. 4 package còn lại:

| # | Package | Files | Bằng chứng | Kết luận | Confidence |
|---|---|---|---|---|---|
| 1 | `android.util` | 1 | `app/src/test/java/android/util/Log.java` — `package android.util` giả để JVM unit-test gọi được `android.util.Log` | **Không phải code sản phẩm** — test shadow, cố ý | **High** |
| 2 | `com.wangzan101.mika.acceptance` | 2 | `app/src/androidTest/.../acceptance/{DeskWatch,LiveRunTest}.kt` — không file nào ở `src/main` import nó | **Test-only** — entry là instrumentation test (`AndroidJUnitRunner`, `app/build.gradle.kts:24`), không phải ứng dụng chết | **High** |
| 3 | `com.wangzan101.mika.eval` | 3 | `app/src/androidTest/.../eval/{EvalRunTest,EvalProbes,EvalSites}.kt`; `eval/README.md` xác nhận evaluator chạy qua `TaskService` thật | **Test-only** — entry androidTest + 143 đề JSON trong `eval/tasks/` | **High** |
| 4 | `com.wangzan101.mika.core.model.chatgpt.check` | 1 | `core/src/chatgptCheck/kotlin/.../ChatGptSignInCheck.kt`; `core/build.gradle.kts:82` `sourceSets.creating("chatgptCheck")`, `:88` task `chatgptSignInCheck` (JavaExec) | **Không chết** — source set riêng, entry là task Gradle (chạy trên máy tính, không vào APK) | **High** |

**Ghi chú thêm:** package gốc `com.wangzan101.mika.core` (2 file) chỉ chứa `DocsConsistencyTest.kt` và `RepoRulesTest.kt` — **test-only** (test rule về tài liệu/đóng gói), nhưng được BFS đánh dấu "tới được" do tham chiếu FQN nội bộ giữa chúng; không phải sản phẩm.

**Không có package sản phẩm nào bị bỏ rơi.** Mọi module production đều reachable từ manifest/Application.

**Trường hợp "needs review" (động, không chứng minh được bằng import tĩnh):**

| Trường hợp | Bằng chứng | Vì sao cần review | Confidence |
|---|---|---|---|
| Kênh/đầu vào qua Intent | 13 chỗ `Intent(...)`/`setClass` trong `task/` | Binding theo manifest — đã xử lý bằng entry manifest, nhưng intent *nội bộ* giữa các thành phần không hiện thành edge tĩnh | Medium |
| `Class.forName` (35 chỗ) | `cap/phone/shell/HelperProcess.kt:144`, `ShellDisplayOps.kt:42`, `BuiltinShellManager.kt:420`… | Đều trỏ tới **framework Android ẩn** (`android.app.ActivityManager`, `DisplayManagerGlobal`…), **không** trỏ tới class trong repo → graph repo vẫn đầy đủ | High (đã đối chiếu mẫu) |
| Plugin | `plugin/PluginInstaller.kt:66` — `ZipFile` giải nén | Plugin chỉ thêm **skill markdown/scripts**, không nạp code DEX/JVM → không tạo edge mới | Medium — cần review nếu sau này plugin nạp code |
| `LegacyNames` (`core/tool/LegacyNames.kt`) | Ánh xạ tên tool cũ → tên hiện tại | Chỉ đọc route/record cũ, không phải import | Medium |
| Service bind qua manifest `+` | 5 service kênh start bằng `startChannelService` | Đã là entry (mục 1.1) | High |

---

## 6. Vấn đề (issues)

### 6.1 Circular dependency: **KHÔNG CÓ**

- Phân tích **Tarjan SCC** trên toàn bộ 176 node / 2.005 cạnh: **0 SCC có >1 package** → không có vòng ở cấp package.
- Khớp với cơ chế phòng vệ sẵn có trong repo: `PackageDependencyTest` (core) kiểm tra hướng phụ thuộc giữa các package; `ToolGroupsTest`, `PrefixStabilityTest`… ghim hành vi.
- Cạnh ngược `Learning ↔ AI (core)` (349/333 tham chiếu) và `Runtime ↔ AI` (704/424) **không phải vòng**: đó là cặp package *khác nhau* (`core.learn.*` ↔ `core.agent`), mỗi chiều một package khác — đã kiểm tra, không cặp nào trùng.

### 6.2 Broken import: **KHÔNG CÓ**

- 3.184/3.184 file parse được package + import, **0 lỗi**, **0 wildcard import** (nên edge từ import là chính xác tuyệt đối).
- 3 "thiếu file" khi đối chiếu manifest đều giải thích được, **không phải lỗi**:
  - `task.TriggerAlarmReceiver` → class nằm trong `task/TriggerRuntime.kt:410` (Kotlin: file ≠ tên class);
  - `calls.CallNotificationAction` → nằm trong `calls/CallService.kt:220`;
  - `rikka.shizuku.ShizukuProvider` → thư viện ngoài, khai báo trong `app/build.gradle.kts:144-145` (`shizuku.api`, `shizuku.provider`).
- Mọi import nội bộ đều resolve về một package khai báo thật (**0 import mồ côi**).

### 6.3 Vi phạm hướng phụ thuộc core → app: **0 compile, 6 cạnh "chỉ-đèn-chuỗi"**

Báo cáo thẳng: scan phát hiện **6 cặp `core → app`**, nhưng đối chiếu từng dòng thì **không có cặp nào là phụ thuộc biên dịch**:

| Cặp | File | Bản chất |
|---|---|---|
| `core.model → settings` | `core/model/ModelGroup.kt:26` | **Comment KDoc** (`[com.wangzan101.mika.settings.ProviderConfig]`) |
| `core.device.shell → shell` | `core/device/shell/HelperHandoff.kt:22` | **String hằng** `HELPER_CLASS = "com.wangzan101.mika.shell.HelperMain"` (tên class gửi qua Intent) |
| `core.device.shell → a11y` | `core/device/shell/RecoveryPermissions.kt:76` | **String hằng** tên service Accessibility ghi vào cài đặt hệ thống |
| `core.proactive → mika(.proactive)` | 2 file `core/src/test/...` | **String trong test** |
| `core.device.shell → mika` | 2 file `core/src/test/...` | **String trong test** |

- Bằng chứng quyết định: `grep '^import com.wangzan101.mika.[a-z]' core/src/main` (loại trừ `...mika.core`) → **0 kết quả**. Không file main nào của `core` import package `app`.
- Kết luận: **hướng phụ thuộc biên dịch app → core được giữ nguyên tắc**; 6 cạnh trên là *coupling cấp chuỗi* (tên class/component dưới dạng string) — cần review nếu đổi tên class `HelperMain`/`MikaAccessibilityService` mà quên sửa chuỗi (repo có test che phần này: `HelperHandoffTest`, `RecoveryPermissionsTest` trong `core/src/test`).

### 6.4 Cạnh chỉ-qua-FQN (không qua `import`): 409 cặp — needs review ở mức nhẹ

- 409/2.005 cặp package được tìm thấy nhờ tham chiếu **FQN đầy đủ trong body**, không qua `import` (ví dụ thật: `MikaApp.kt:121` — `com.wangzan101.mika.cap.phonedata.AndroidPhoneData(this, …)`).
- **Hệ quả phân tích:** nếu chỉ quét `import`, 14 file của `cap.phonedata` sẽ bị kết luận nhầm là "không dùng tới" — đã bắt và sửa bằng bước quét FQN.
- Đa số là code cố ý (tạo instance inline, tránh import dài); không phải lỗi. Mức confidence cho từng cặp: **Medium** (có thể có chuỗi tưởng là code — đã đối chiếu 6 cạnh core→app ở 6.3).

### 6.5 Khác (quan sát, không phải lỗi)

- **Package hub nhiều nhất (được phụ thuộc nhiều nhất):** `core.model` (85 package), `MikaApp` root (80), `core.agent` (68), `core.workspace` (56), `i18n` (56), `core.tool` (54) — đúng kỳ vọng: model + agent là lõi, `i18n`/`workspace` là hạ tầng dùng mọi nơi.
- **Package lan rộng nhất (phụ thuộc nhiều nhất):** `task` (81 package), `ui` (64), root `MikaApp` (61), `settings.ui` (56), `chat.ui` (50) — tầng composition/UI ở trên cùng, hợp lý.
- `core.mcp.McpServer` tạo `ActionExecutor` **thứ hai** (`McpServer.kt:49`) — cùng loại với instance trong `AgentLoop.kt:436`; không phải trùng lặp cửa sổ thực thi (cùng class, hai ngữ cảnh chạy), nhưng là điểm cần nhớ khi đổi constructor `ActionExecutor`.

---

## 7. Hạn chế của phân tích

1. **Edge tĩnh:** import/FQN không bắt gọi hàm gián tiếp qua interface (ví dụ `CapabilityProvider` trả implementation) — vai trò đó được bù bằng cách đọc tay `RunAssembler`, `TaskRun`, `AgentLoop` và đối chiếu manifest.
2. **Sơ đồ 2.2/2.3 ẩn edge yếu** (ngưỡng 25/30) để đọc được; bảng module (mục 4) chứa đầy đủ số đếm của tất cả 2.005 cạnh.
3. **Không đếm import của code bên ngoài** (OkHttp, Shizuku, Rikka…) — ngoài phạm vi "phụ thuộc giữa các module của repo".
4. File Go/Python/JS đọc theo entry + tài liệu, không dựng graph chi tiết (chúng tách biệt với APK, không tham gia graph Gradle).
5. Các file không đọc được: **không có** — toàn bộ 3.184 file Kotlin/Java parse thành công.

---
*Phân tích thực hiện ngày 2026-12-14. Mọi số liệu trong tài liệu này sinh từ dữ liệu quét tại chỗ, không suy đoán.*
