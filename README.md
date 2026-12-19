# NarrativeOS · 长篇小说编剧室

[![CI](https://github.com/CCCCgy/NarrativeOS/actions/workflows/ci.yml/badge.svg)](https://github.com/CCCCgy/NarrativeOS/actions/workflows/ci.yml)　[MIT](LICENSE)　**[在线演示 ↗](https://ccccgy.github.io/NarrativeOS/demo.html)**　[复验方法](docs/EVALUATION.md)　[项目单页](docs/NarrativeOS.pdf)

**前文已经还了钥匙，下一段怎么又还了一次？** NarrativeOS 为长篇写作者提供原文检索、角色视角过滤和草稿核查。作者决定剧情走向，程序把可疑动作和前文证据放在一起。

![原创案例中，编剧室将草稿中的重复交接与前文逐句对照](docs/assets/review.png)

<details>
<summary>展开查看《雾渡》阅读器和三步创作回放</summary>

![原创样例阅读器](docs/assets/reader.png)
![创作回放，含已确认场景和两段旧稿](docs/assets/flow.png)

</details>

## 先跑一个可复验的实验

```sh
python -B run.py eval
```

安装 Python 依赖后，脚本用 15 个原创场景分别构造全量上下文、负向提示、硬隔离三种请求。默认不联网调用模型，完整秘密标记进入请求的次数依次为 **15/15、15/15、0/15**。历史在线实验的回答命中依次为 **5/15、1/15、0/15**。只检查精确标记，仍可能有语义泄露。[评测源码](eval/perspective.py) · [实验限制](docs/EVALUATION.md)

## 两种打开方式

**完全离线**　下载项目后双击 [docs/demo.html](docs/demo.html)。这是原创建模案例的静态回放，可切换初稿和修改稿。GitHub 文件预览不会执行脚本。

**启动完整工作台**　推荐 Python 3.12 和 Node.js 22 或 24（带 npm）。首次安装需要访问 PyPI 和 npm。无需数据库、Docker、云存储或模型密钥。Windows 可双击 `start.cmd`，也可在项目根目录运行

```sh
python -B run.py
```

macOS / Linux 可将 python 换成 python3。默认打开 [本机工作台](http://127.0.0.1:18765/)，用 Ctrl+C 停止。不要同时运行多个实例。服务仅监听环回地址，使用固定端口，浏览器请保留 127.0.0.1。端口被占用时先退出已有实例。首次安装耗时取决于网络，后续启动复用依赖和构建。

### 60 秒体验

1. 左栏打开「全文检索」，搜索 **墨羽**。在原创小说《雾渡》第一、三章间切换，检查约定和信号是否对应。
2. 打开「编剧室 → 一致性演示 → 本地检查」。核对重复归还、离场者重现两处提示。将草稿改成「她摸到空口袋，门外的脚步声越来越远。」再检查。
3. 「返回创作 → 三步演示」查看剧情分支、节拍卡与起草回放。教学稿为手写内容，无模拟账单。演示区保存修改后将保留你的版本。
4. 切回《雾渡》打开「原创盲评演练」。12 组内容均为手写样本，仅供验证匿名展示、进度恢复和防重复提交。全题提交后揭晓排列。

## 运行模式

| 功能 | 默认本地模式 | 明确开启在线模式 |
|---|---|---|
| 原创样例、原文检索、动作检查、匿名练习 | 可用 | 可用 |
| 角色权限过滤、工具调用协议与 SSE 事件 | 自动化测试 | 真实请求 |
| 剧情体检、节拍、片段起草 | 手写示例回放 | 每步按需调用 |
| 作者笔记与状态 | 本地保存 | 本地保存，确认后相关上下文会发给模型 |

### 可选的在线模式

仅在后端进程环境中设置 `DEEPSEEK_API_KEY`，不要写入代码、前端、命令历史或 Git。启动器默认清除传给子进程的该变量。密钥已由当前终端的秘密管理工具注入时运行

```sh
python -B run.py --online
```

沿用项目的单模型配置，目标为 DeepSeek-V4.1-Flash，API 请求标识为 `deepseek-flash`，无其他模型回退。别名指向由服务商控制，使用前核对自己的服务端映射。未配置密钥时在线启动会退出。点击发送会产生费用并将相关文本交给第三方。账本按估算金额控制请求，不能代替服务商计费；存在未结算调用时暂停发送，不自动重试。开发和 CI 验收都不需要真实 API。

## 可复现验证

从新目录执行，脚本会安装锁定的依赖。若只运行后端测试，不需要 Node。

```sh
python -B run.py test
python -B run.py build
python -B smoke.py
```

最后一步会短暂启动真实 HTTP 服务，检查前端首页、离线状态与动作检查 API，再退出。运行前关闭 18765 上的工作台。持续集成配置位于 [.github/workflows/ci.yml](.github/workflows/ci.yml)。

### 目录与数据

- [backend/app](backend/app) 包含检索、模型协议、视角投影、长期记忆、节拍状态机和规则核查。
- [backend/room_api.py](backend/room_api.py) 与 [backend/live_api.py](backend/live_api.py) 实现创作 API、流式对话和预算账本。
- [frontend/src/components](frontend/src/components) 包含阅读器、编剧室与证据对照。
- [原创章节](backend/sample_story.py)、[教学稿](backend/walkthrough.py)、[盲评练习](backend/demo_cards.py) 是随仓库分发的测试素材。
- `.runtime/` 是默认运行目录，包含虚拟环境、前端构建、个人状态和临时文件。可在启动前设置绝对路径 `NARRATIVEOS_HOME` 指向专用空目录。不要把个人运行目录或其备份提交到仓库。选用新目录可获得独立进度。
- 本项目为本机单作者应用，不提供多人身份验证或网络部署安全边界。请勿将接口直接暴露到公网。

## 设计

```mermaid
flowchart LR
  UI[Vue 阅读与编剧室] --> API[FastAPI / SSE]
  API --> R[原文检索与引用]
  API --> P[按视角与时间投影]
  P --> M[DeepSeek 单主 Agent]
  R --> M
  M --> B[剧情分支与节拍]
  B --> H[作者确认和版本检查]
  H --> D[指定片段起草]
  D --> V[规则检测与前文证据]
  V --> UI
```

角色推演只读取已授权原子记录，关闭自由检索。作者起草可见更多信息，场景快照仍需人工核对。程序能发现一部分重复动作，复杂代词、场景切换和隐含知识仍可能漏判。历史大规模实验的私人语料及运行记录未分发，公开测试只能复验原创样例和实现机制。
