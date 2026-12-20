# PDF 翻译工作区

按原书分页制作中文 PDF。程序负责提取、排版和检查，当前对话模型负责翻译与审校。脚本不调用外部翻译 API。

[快速开始](#快速开始) · [进度与文件](#进度与文件) · [翻译与审校](#翻译与审校) · [全书交付](#全书交付) · [配置与维护](#配置与维护) · [工作流与分工](#工作流与分工)

## 快速开始

**已有工作区**时，直接在项目对话中说

> 继续翻译<example-book>。先检查进度，完成本批翻译、审校和排版，告诉我译本位置及未决问题。

**首次处理新书**时，在项目根目录打开 PowerShell，把 `<example-book>` 换成书名。不同版本分开建工作区。

| 步骤 | 操作 |
|---|---|
| 1. 建工作区 | `python -B scripts/translate.py init <example-book>` |
| 2. 放入原书 | 将一份可直接打开的 PDF 放入 `books/<example-book>/input/` |
| 3. 分析版面 | `python -B scripts/translate.py analyze <example-book>` |
| 4. 提取全文 | `python -B scripts/translate.py extract <example-book>` |
| 5. 开始翻译 | 在对话中说「请按项目规范试译<example-book>的前三页正文，生成 PDF 并逐页校对。」 |

> **新电脑**使用 Python 3.13，运行 `python -m pip install --target .deps -r config/requirements.txt`，再核对 [字体路径](config/settings.json)。扫描件需另做 OCR。

下文命令表中省略的前缀均为 `python -B scripts/translate.py`。

## 进度与文件

```powershell
python -B scripts/translate.py status <example-book>
```

| 进度字段 | 怎么看 |
|---|---|
| `complete / total` | 已完成页数 / 全书页数 |
| `next_incomplete`、`pending_stage` | 优先处理哪一页、还差哪一步 |
| `next_translation` | 下一张待译文字页，可能与待审页不同 |
| `pending_issues` | 尚未核实的原书疑点数 |

**页码从 PDF 第一页算起**，可能与印刷页码不同。无文本页需查看原图，确认是空白页、封面还是扫描页。

```text
books/<example-book>/
├── input/              原书 PDF
├── config/             原书指纹、页码偏移、本书配置
├── drafts/             pages/ 逐页译稿、outline.json 书签、progress.json 进度
├── glossary/           terms.csv 术语、abbreviations.csv 缩写、conventions.md 约定
├── issues/             issues.json 疑点、evidence/ 依据
├── quality/            tasks/ 任务与结果、reports/ 报告、previews/ 原译对照图
├── output/
│   ├── batches/        阶段译本
│   ├── preview/        全书预览 current.pdf
│   └── final/          正式译本 translated.pdf 和独立疑点文档
└── logs/               运行日志、迁移备份
```

## 翻译与审校

日常续译由对话模型按 [AGENTS.md](AGENTS.md) 执行。下表以第 5 页为例。

| 顺序 | 命令参数 | 结果 |
|---|---|---|
| 1 | `prepare <example-book> --pages 5` | 生成翻译任务，省略页码则自动分批 |
| 2 | `import <example-book> --pages 5 --file <结果文件>` | 校验并导入模型返回的译稿 |
| 3 | `review <example-book> --pages 5 --stage semantic` | 生成语义审校任务，逐条核对警告 |
| 4 | `render <example-book> --pages 5` | 生成 `pages-0005-0005.pdf` |
| 5 | `check <example-book> --pages 5` | 核对文字、尺寸、插图、书签和链接 |
| 6 | `review <example-book> --pages 5 --stage visual` | 刷新原译对照图，逐页检查版面 |

**两次审校都要提交结论。** 在相应的 `review` 命令后加 `--decision` 和 `--note`。可选 `passed` 通过、`revise` 返修、`uncertain` 待确认。修订后重新生成相关任务。

```powershell
python -B scripts/translate.py review <example-book> --pages 5 --stage semantic --decision revise --note "第 2 段漏译条件，修订后复审"
```

<details>
<summary>手动导入时查看 JSON 示例与填写规则</summary>

读取 `quality/tasks/translate-5-5.json`。假设有两个块，将以下结果以 UTF-8 保存到同目录的 `result-5-5.json`。

```json
{
  "signature": "原样复制任务中的 signature",
  "translations": [
    {"id": "0005-0", "zh": "接入网（access network）"},
    {"id": "0005-1", "zh": "="}
  ],
  "bookmarks": [{"page": 5, "source": "Access Network", "zh": "接入网"}],
  "new_terms": [{"source": "access network", "target": "接入网", "first_page": 5}],
  "potential_issues": []
}
```

| 字段 | 填写规则 |
|---|---|
| `translations` | 每个 ID 恰好一次。整块保留填 `=`，空白表示待译，无法导入 |
| `bookmarks` | 可选。书签沿用原文时，将原标题填入 `zh` |
| `new_terms` | 可选。缩写用 `full_name` 补充全称 |
| `potential_issues` | 可选。每条填 `pdf_page`、`source`、`description`、`category` |

任务过期时重新 `prepare`。修订已有译稿时只改逐页文件或书签文件中的 `zh`，保留 ID、原文、顺序和坐标。

```powershell
python -B scripts/translate.py import <example-book> --pages 5 --file books/<example-book>/quality/tasks/result-5-5.json
```

</details>

## 全书交付

先按[全书复核清单](resources/prompts/final-review.md)检查前置页、跨页衔接、术语首现、目录和索引。全书从原书和译稿直接重建。

```powershell
python -B scripts/translate.py render <example-book>
python -B scripts/translate.py check <example-book>
python -B scripts/translate.py status <example-book>
```

| 交付件 | 导出条件 | 命令参数 |
|---|---|---|
| `translated.pdf` | 各页完成、书签已填、全书预览有效 | `finalize <example-book>` |
| `原书疑点与核算说明.pdf` | 已填分析与依据，状态为 `verified` 且 `include_in_report` 为 `true` | `issues <example-book>` |

两份 PDF 独立保存，不互相链接。页面外观变化后需补做视觉校对。仅在确认覆盖已有交付件时加 `--force`。

<details>
<summary>可选功能 · 另制双栏索引</summary>

原书已有索引时直接翻译对应页面，保持分页。单独制作索引时，在 `drafts/index.tsv` 按顺序填写印刷页、缩进层级、英文、中文、引用页码。用制表符分隔，不含表头。

| 用途 | 命令 |
|---|---|
| 生成固定 504 × 661.5 磅双栏索引 | `python -B scripts/render_index.py <example-book>` |
| 追加到无索引的全书预览并建立跳转 | `python -B scripts/render_index.py <example-book> --append --offset 12` |

将 12 换成正文印刷页 1 之前的页数。追加版写入 `output/preview/with-index.pdf`，需另行检查分页和跳转。

</details>

## 配置与维护

本书 `config/` 下的同名配置优先于项目默认值。只需填写要修改的项。

| 默认配置 | 常用设置 |
|---|---|
| [translation.json](config/translation.json) | 翻译风格、保留内容、公共术语表。默认每批最多 5 页，约 12000 字符，前后各带 1 页上下文 |
| [settings.json](config/settings.json) | 字体、字号、行距、预览 |
| [quality.json](config/quality.json) | 检查项、相邻页字号差异、审校要求 |

| 场景 | 操作 |
|---|---|
| 旧版有 `drafts/source.sha256` | 先执行 `migrate <example-book>`，再分析、提取、重新排版和审校 |
| 误删对照图 | `preview <example-book> --pages 5-8`，需有有效排版记录 |
| 清理临时文件 | 先用 `clean <example-book> --dry-run` 查看清单，确认后去掉 `--dry-run` |
| 同时清理阶段 PDF 或日志 | 分别加 `--batches` 或 `--logs`。前者还会删除全书预览，之后需重新排版 |
| 备份 | 单独备份整个书籍工作区，Git 默认忽略书籍数据 |
| 测试程序 | `python -B -m unittest discover -s tests -v` |

## 工作流与分工

程序和当前对话模型通过 `quality/tasks/` 中的 JSON 文件交接。运行 `prepare` 只会生成任务，模型在对话中读取任务、写回译文并执行审校。

```mermaid
flowchart TD
    A[程序 · 分析原书并提取文本] --> B[程序 · 读取进度与术语，生成任务]
    B --> C[模型 · 结合上下文翻译]
    C --> D[程序 · 导入译稿并检查差异]
    D --> E{模型 · 语义审校}
    E -->|返修| F[修订译稿并重新生成审校任务]
    F --> E
    E -->|通过| G[程序 · 排版并生成原译对照图]
    G --> H{模型 · 逐页校对}
    H -->|调整版面| G
    H -->|修订译文| F
    H -->|通过| I{程序 · 更新进度}
    I -->|还有待译页| B
    I -->|还有待审页| E
    I -->|全部完成| J[模型 · 全书复核]
    J --> K[程序 · 重建全书并检查后导出]
```

| 环节 | 程序负责 | 大模型负责 |
|---|---|---|
| 选页 | 读取进度，提供书签、上下页和匹配术语 | 判断章节边界、跨页句意和无文本页内容 |
| 翻译 | 校验任务版本、块 ID 和术语冲突 | 忠实直译，术语首现附英文，翻译图注，保留图内英文、代码、表格和公式 |
| 审校 | 标记数字、单位、网址、引用和术语差异 | 逐条判断是误报、误译还是原书疑点，记录结论 |
| 排版 | 按原位置回填，检查尺寸、图片和跳转目标 | 对照原译图检查遮挡、断行、字号和链接点击位置 |
| 收尾 | 核验进度与输出文件，分别导出译本和疑点文档 | 复核全书一致性，确认哪些疑点有证据支持 |
