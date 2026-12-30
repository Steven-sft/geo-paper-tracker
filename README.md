# GeoScope 地研日报

每天检索 Nature 四刊、Elsevier、arXiv 及其他出版来源，为全部已收录论文分批生成中文导读、延伸问题和复现建议。直接打开 [site/index.html](site/index.html) 即可阅读最新生成的本地版本。站点不需要后端。托管到 GitHub 时只部署 `site/`。

[在线阅读](https://steven-sft.github.io/geo-paper-tracker/) · [论文精读示例](https://steven-sft.github.io/geo-paper-tracker/#10.1038/s41467-026-80111-9) · [云端任务](https://github.com/Steven-sft/geo-paper-tracker/actions/workflows/daily.yml)

## 每天怎么读

- 快速选择 Elsevier、arXiv 或原四刊，可继续叠加「逐条论点」「有原图」「附录已读」。默认按发表日期从新到旧。点击首页进度可筛选最新日期、已精读、有图解或待精读的记录，进度按全库统计。侧栏可按出版来源和具体刊名筛选。
- 逐条论点列出科学问题、主张、方法、证据和来源。写作思维导图展示问题、研究设计、论证与边界，点击分支跳转。导出笔记包含提纲、图注入口和附件摘要。材料不足时保留已知信息并标出空缺。
- 公开的 Nature HTML、Europe PMC XML 和 arXiv HTML 经 DOI 或编号、标题检查后，提取章节、图号、图题片段、原始图像链接和附件目录。图片由原站加载，原图使用许可请逐图核对。受限正文、仅 PDF 排版和外链失效可能无法预览。
- 文内附录和可读的 Nature 公开补充 PDF 分批处理。每文优先一份正文补充 PDF，最大 15 MB，检查前 60 页，每页最多读取 350 字符，从中最多抽取 22 页供模型归纳。页码链接可回查原件，无法识别的图片表格与公式需人工查看。未读取内容的附件仅列目录。

- 在「方向相关」按 GIS、地球科学、测绘遥感、空间分析或城市与人地筛选。切换「全部题录」和「原四刊」可查漏。按下 `/` 聚焦搜索框，可输入 DOI、题名或中文关键词。
- 在「数据与代码」查看作者给出的链接、下载步骤和可能的访问限制。点击文章，原文 DOI、反直觉之处、证据边界与复现步骤在同一页。
- 勾选步骤，记笔记，点击「导出笔记」保存 Markdown。收藏、进度和笔记只存在当前浏览器。更换电脑、浏览器或网址时不会同步，清除浏览器数据前请先导出。
- 点击顶部的检查时间，查看查询窗口、最新收录日期、各来源结果和失败状态。检查日、发表日和首次入库日各自独立。平台延迟收录或暂时无法访问时，当天可能没有新结果。

## 部署到 GitHub

在项目根目录运行。干净的 ZIP 解压目录会自动初始化本地 Git 仓库，已有仓库须位于 `main` 分支。首次发布会在当前登录账号下新建 **公开** 仓库 `geo-paper-tracker`，推送已提交的版本并启用 GitHub Pages。任何人都能访问站点和该仓库。代码不包括浏览器内的笔记与本地缓存。

1. 准备 Git、Python 3.10 或更高版本和 [GitHub CLI](https://cli.github.com/)。本项目在已准备好便携版 CLI 的工作区也可直接使用。
2. 在 Windows 双击 `发布到GitHub.cmd`，其他操作系统运行 `python scripts/publish.py`。登录或验证只在 GitHub 官方页面进行。仓库重名时脚本会停止，避免覆盖已有项目。
3. 在 GitHub 仓库的 Actions 查看「每日采集与发布」。首次推送先发布随附索引，脚本再触发一次实时采集与模型验证。发布后自动从公网读取首页与索引，核对内容和发表日期，再打印网址。以后按北京时间每天 06:17 计划运行，09:47 检查是否需要补跑，任务可能排队。需要立即采集时，选择 Run workflow。勾选实时验证可用 Elsevier 和 arXiv 各一篇真实摘要测试模型，保留已有导读。

已有独立仓库时也可直接将项目推到其默认分支，在 Settings → Pages → Build and deployment 把 Source 设为 GitHub Actions，在 Actions 里手动运行一次。工作流需要允许 Actions 写入默认分支的 `site/feed.js`。禁止直接推送的分支保护规则会阻止更新。参见 [GitHub Pages 工作流](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages)和[定时任务说明](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)。

## 自动分析

GitHub Actions 在临时 Linux 运行器上运行 Ollama 和 `qwen3:4b`，默认无需额外模型密钥。北京时间 06:17 采集，09:47 补查，另在 00:35、12:35、18:35 处理存量。每轮都继续精读，计划执行时间可能受排队影响。每轮最多 160 个任务或 30 分钟，在当前任务完成后停止。实际篇数受模型速度和来源可读性影响。

- 精读以全部已收录论文为范围，更正、撤稿通知单列，不受检索窗口与主题标签限制。每五篇优先处理四篇最新发表和一篇最早待处理的论文。只有已有中文摘要、科学问题和论点方法对应关系的记录计入完成。缺少摘要时回查 DOI 或 arXiv 版本，不能获取公开证据的继续排队并按间隔重试。
- 逐图处理可提取图号与完整图注的文章。图解与正文精读各自排队，图中数据、作者方法和重绘建议分开标注。模型读取图注和有明确引用关系的正文，未识别图像像素，重绘步骤未经实际执行。未开放、仅有 PDF 或不能解析的图表可能缺失。图解分母只统计已提取的图号。导出笔记包含逐图说明。
- 任务进度、失败和下次重试时间随公开索引保存，每轮与远端按论文和版本合并，更新同号同链接且同标题的图解。只允许快进推送 `site/feed.js`。推送触发站点验证和部署，不会再次启动推理。模型不可用时保留原记录。

可以在 Settings → Secrets and variables → Actions 中配置以下可选项。只在使用外部模型时，相关论文标题、公开摘要、正文节选、图注与附件节选会发给所选的第三方接口。请核对供应商的收费和数据政策。

| 配置 | 位置 | 用途 |
| --- | --- | --- |
| `ANALYSIS_API_KEY` | Secret | 启用兼容 Chat Completions 的外部模型，取代运行器本地模型 |
| `ANALYSIS_BASE_URL` | Variable | 默认为 `https://api.openai.com/v1`，必须支持 HTTPS 和 JSON 模式 |
| `ANALYSIS_MODEL` | Variable | 指定模型名。外部接口默认 `gpt-4.1-mini`，Ollama 需要支持结构化输出 |
| `OPENALEX_API_KEY` | Secret | 提高 OpenAlex API 可用额度 |
| `CROSSREF_MAILTO` | Secret | 可选的 Crossref API 联络邮箱 |

请勿在源代码、日志或网页里存放密码、令牌或密钥。发布前查看 `git ls-files`。脚本仅推送已提交历史，后续由工作流和可选的专用发布任务共同维护。若同时在本机运行，请勿把本地索引直接覆盖到已更新的远端。

## 本地刷新与 Windows 每日任务

在项目根目录运行。使用 [Ollama](https://ollama.com/) 时先确保服务可用。本地默认模型是 `qwen3.5:9b`。可以通过环境变量 `ANALYSIS_MODEL` 修改。

```powershell
python -m pip install -r requirements.txt
ollama pull qwen3.5:9b
python -m tracker
```

本机仅需打开 `site/index.html`。需要浏览器本机服务时运行 `python -m http.server 8762 --bind 127.0.0.1 --directory site`，再访问 http://127.0.0.1:8762/ 。

| 命令 | 结果 |
| --- | --- |
| `python -m tracker --days 14 --limit 10` | 回查 14 天，最多新生成 10 份导读 |
| `python -m tracker --limit 0` | 只更新题录和资源 |
| `python -m tracker --resume` | 如有当天同一时间窗口的缓存，接着生成导读 |
| `python -m tracker --verify-live` | 重新查询四刊和扩展来源，用 Elsevier 及 arXiv 摘要创建测试导读。若采用收费接口，这一步会消耗额度 |
| `python -m unittest discover -s tests -v` | 离线测试去重、资源解析、分析质量检查和索引结构 |
| `.\scripts\schedule.ps1` | 注册当前 Windows 用户每天本地时间 06:17 的更新任务 |
| `Get-ScheduledTaskInfo -TaskName GeoScope-PaperTracker` | 查询上次结果与下次运行时间 |
| `Start-ScheduledTask -TaskName GeoScope-PaperTracker` | 立即触发定时任务，日志在 `.cache/daily.log` |
| `Disable-ScheduledTask -TaskName GeoScope-PaperTracker` | 停用本机任务，云端部署后可按需停用 |

本机任务仅在当前用户登录时运行，需要联网和可用的 Ollama。错过计划时会尝试补跑，失败时每隔 20 分钟重试，最多三次。未启用发布任务时，本机和 GitHub 各自更新索引。

### 此仓库的可选 Windows 加速任务

仅面向 `Steven-sft/geo-paper-tracker`。在 Windows 用户的 `.ssh` 目录独立保存仅供该仓库使用的部署密钥 `geoscope-publish-ed25519` 和已核对指纹的主机公钥 `geoscope-github-hosts`。只把部署公钥添加至对应仓库。禁止把私钥加入项目。

- `python -m tracker.backfill --seconds 1320` 在本地现有索引补齐一批，`--limit 0` 只导入已完成的本地缓存。
- `python scripts/auto_publish.py --import-only` 只合并已生成的结果并发布。正常执行去掉该选项。该脚本使用独立工作文件和 Git 对象目录，不检出远端代码，使用本地 Ollama，远端可用后只发布公共索引。
- `.\scripts\schedule-backfill.ps1` 注册当前登录用户的 `GeoScope-Backfill`，接通电源时每 30 分钟运行，计算预算约 22 分钟，重复实例跳过。日志位于 `.cache/backfill.log`。可用 `Disable-ScheduledTask -TaskName GeoScope-Backfill` 暂停。长期停用时可在仓库设置撤销对应部署密钥。


## 数据与判断依据

追踪 [Nature Human Behaviour](https://www.nature.com/nathumbehav/)、[Nature Cities](https://www.nature.com/natcities/)、[Nature Geoscience](https://www.nature.com/ngeo/) 和 [Nature Communications](https://www.nature.com/ncomms/)。这四刊保留未过滤的题录。扩展检索回查近 14 天，保留与研究方向匹配的条目。

扩展刊源由 `tracker/catalog.py` 的 138 个 ISSN 和 `tracker/discovery.py` 的跨刊关键词共同决定。覆盖 Elsevier 的 Cities、Remote Sensing of Environment、ISPRS Journal of Photogrammetry and Remote Sensing 以及 IEEE、Wiley、Springer、Taylor & Francis、Copernicus、MDPI 等期刊。ScienceDirect 公开 RSS 按 ISSN 和规范化题名匹配原文入口，不用卷期日期给论文定日。预印本包括 [arXiv](https://info.arxiv.org/help/api/user-manual.html)、EarthArXiv、ESS Open Archive、EGUsphere 等。新增来源受公开元数据、API 限额、索引时间及匹配规则影响，无法保证全量收录。

1. [Crossref](https://www.crossref.org/documentation/retrieve-metadata/rest-api/rest-api-filters/)、[Europe PMC](https://europepmc.org/RestfulWebService) 和 [OpenAlex](https://developers.openalex.org/) 分页查询近 31 天，按 DOI 合并，以在线发表日期优先。若没有任何有效记录，保留旧版并报告错误。
2. 通过标题、摘要和刊物筛选，相关规则在 `tracker/topics.py`。两本专业刊默认纳入，另两本按方向筛选。评论、综述和简讯可能在内。更正及撤回通知保留在全部题录。匹配可能漏收或误收。
3. 从 Europe PMC 开放 XML、可访问的 Nature 页面、Crossref 关联信息和 [DataCite](https://support.datacite.org/docs/api) 获取资源。不绕过访问限制。链接按声明、仓库或 DOI 提取，不让模型生成网址。仅提供入口和常见获取方式，不下载整套研究数据。缺少链接不代表数据不公开，已有链接也不保证资源可直接使用。
4. `tracker/analysis.py` 与 `tracker/digest.py` 只在有足够公开摘要或正文时生成结构化中文解读。易混淆的概率、因果等表述会触发复核，部分首批文章做了人工校订。自动分析仍可能出错，关键结论、参数、使用许可和复现结果应以原文及仓库为准。
5. 完成后原子替换 `site/feed.js`，保留全部已入库题录及精读进度。公开索引不含完整摘要、本地缓存和阅读笔记。插图来自 [NASA 影像库](https://images.nasa.gov/)，为主题配图，具体署名与出处见页面底部及 `site/credits.js`。

## 发表时间

每篇论文的 `publicationDates` 保存各平台报告的日期。`dateSource` 是用来排序、筛选和导出笔记的发表日期 `date` 的来源。arXiv 使用首次提交日，另列版本和更新时间，有正式版 DOI 时独立关联。期刊优先采用 Crossref 的在线发表日，其次是 Europe PMC 的首次发表日，再其次是 OpenAlex 的发表日。若来源不同，详情会列出其他日期。上游只有日期时精确到日，不补造时分。首次入库日 `firstSeen` 与站点检查时间 `updated` 独立记录。可搜索 `YYYY-MM-DD` 或按自定义日期筛选。
