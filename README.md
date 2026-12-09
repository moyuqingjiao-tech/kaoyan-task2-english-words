# EnglishLearningTest（英语伴学系统测试项目）

## 一、项目名称

EnglishLearningTest —— 英语伴学系统测试项目

## 二、项目用途

本项目是「英语伴学系统」的测试项目，当前处于**第二关已完成**状态：前端已从「只能看单词的展示页」升级为「可增删改查、可搜索、数据自动保存在本机、可导入导出 JSON 的单词管理系统」。

- 家长可以在这里管理孩子的英语词汇；
- 所有数据保存在本机浏览器（localStorage），刷新不丢失；
- 支持导出备份和导入恢复，方便换电脑或多人整理词库。

本项目不涉及后端、数据库和账号体系，纯静态即可运行。本关**只做词汇模块**，未扩展阅读、听力、口语。

## 三、目录结构

```
EnglishLearningTest/
├── README.md                    # 项目说明（本文件）
├── docs/
│   ├── project-plan.md          # 开发计划 + 本关完成情况记录
│   └── test-report.md           # 第二关测试报告（逐项实测结果）
├── data/
│   └── vocabulary.json          # 初始词汇数据（5 个单词，仅首次打开时导入一次）
├── frontend/
│   ├── index.html               # 页面结构
│   ├── css/
│   │   └── style.css            # 样式
│   └── js/
│       ├── validator.js         # 数据校验（纯函数）
│       ├── storage.js           # localStorage 读写
│       ├── io.js                # JSON 导入导出
│       └── app.js               # 页面逻辑与渲染
└── _deliverables/               # 测试截图、测试数据、辅助脚本
    ├── task2-screenshots/       # 第二关运行截图
    ├── testdata/                # 导入测试用 JSON 文件
    ├── import-test.html         # 导入逻辑实测页
    └── logic-check.js           # 逻辑层检查脚本（Node）
```

## 四、如何启动

**必须通过本地服务器打开**（不能直接双击 HTML）。

原因：本项目首次打开时要用 `fetch` 读取 `data/vocabulary.json`，而浏览器在 `file://` 协议下禁止读取本地文件，直接双击会看到报错提示。

在项目根目录执行：

```bash
python -m http.server 8000
```

然后浏览器访问：

```
http://localhost:8000/frontend/index.html
```

如果 8000 端口被占用，换一个端口即可，例如 `python -m http.server 8780`。

### 检查 JSON 格式

```bash
python -m json.tool data/vocabulary.json
```

### 运行逻辑层检查（可选）

```bash
node _deliverables/logic-check.js
```

## 五、使用方法

### 1. 查看与搜索

- 页面顶部显示当前单词总数。
- 在搜索框输入英文单词或中文释义，列表实时筛选，英文不区分大小写。
- 清空搜索框即恢复显示全部。

### 2. 新增单词

点「+ 新增单词」，填写英文单词、中文释义、词性、英文例句四项，点保存。

- 四项都不能为空，会自动去掉首尾空格。
- 英文单词不区分大小写，已存在的会被拒绝（提示「已存在，不能重复」）。
- 保存成功后列表立即更新，数量自动加 1。

### 3. 编辑单词

点卡片上的「编辑」，在弹窗中修改任意字段后保存。

- 如果把英文改成了另一个已存在的单词（不区分大小写），系统会拒绝保存并提示。
- 保存后页面和数据同步更新。

### 4. 删除单词

点卡片上的「删除」，会弹出确认框，显示要删的单词和释义。点「删除」才真正删除，点「取消」或按 Esc 取消。

### 5. 导出 JSON

点「导出 JSON」，浏览器会下载一个 `vocabulary-年-月-日.json` 文件，包含当前全部单词的完整字段，格式规范可读，可用于备份或再导入。

### 6. 导入 JSON

点「导入 JSON」，选择文件。

- 系统会先完整检查：JSON 语法是否正确、每条记录是否含英文/中文/词性/例句四个字段、字段是否为空、文件内英文是否重复（不区分大小写）。
- **只要文件里有任何一条不合格，整个文件都会被拒绝**，原来的单词一个都不会动。
- 检查全部通过后，才会替换当前数据并保存到本机。

支持的 JSON 写法（两种都可以）：

```json
{
  "words": [
    { "word": "apple", "meaning": "苹果", "partOfSpeech": "n.", "example": "I eat an apple every day." }
  ]
}
```

或直接是数组：

```json
[
  { "word": "apple", "meaning": "苹果", "partOfSpeech": "n.", "example": "I eat an apple every day." }
]
```

字段名固定为 `word` / `meaning` / `partOfSpeech` / `example`，四者缺一不可。

## 六、数据保存规则（重要）

- 第一次打开网页时，本机还没有保存过数据，系统才会从 `data/vocabulary.json` 导入初始 5 个单词，并立刻保存到本机。
- 之后所有新增、编辑、删除、导入操作都会同步写入 localStorage。
- 刷新网页数据不会丢。
- **即使把单词全部删光，刷新后也仍然是空列表**，系统不会重新导入初始 5 个单词。
  - 实现方式：localStorage 里「没存过」返回 `null`，「存了空数组」返回 `"[]"`。系统严格区分这两种情况，只有前者才触发初始导入。
- 数据保存在当前这台电脑的这个浏览器里。换浏览器或清除浏览器数据会丢失，建议定期用「导出 JSON」备份。

## 七、技术栈

- 数据格式：JSON
- 前端：原生 HTML + CSS + JavaScript，无第三方依赖
- 持久化：浏览器 localStorage
- 本地服务：Python 内置 HTTP Server
- 代码组织：HTML / CSS / JS 分离，JS 按职责拆成 4 个文件

## 八、当前状态

**第二关已完成**：单词展示、新增、编辑、删除、搜索、本地持久化、JSON 导出、JSON 导入，全部实现并在真实浏览器中逐项实测通过。详见 `docs/test-report.md`。

阅读、听力、口语模块**尚未实现**，仍只是 `docs/project-plan.md` 里的计划。
