# CAQTD v2 — 中国A股市场结构诊断框架

**定位：对 A 股市场结构的描述与监测，不是择时预测工具。**

三层指标回答三个问题——主线是否明确（谱隙）、波动是否聚集（已实现波动）、
资金是否同向（资金合力）；六状态把三层读数合成一句可复盘的判读；季频资金
背景作为结构事实并列展示。

> ⚠️ 本框架是研究型诊断工具，不构成任何投资建议。历史回测与统计验证均存在
> 样本期短、参数事后选择等局限（详见 `验证报告.md` 与 `工程评估报告.md`）。

---

## 三层指标

| 层 | 指标 | 定义 | 验证 IC（5/10/20 日） |
|---|---|---|---|
| L1 | 谱隙 λ₁/λ₂ | 13 个互斥行业指数 60 日收益率相关矩阵最大/次大特征值之比，衡量单因子主导度 | 收益 **+0.156/+0.259/+0.291**（p 0.005/0.001/0.003） |
| L2 | 已实现波动 RV | 沪深300 60 日年化波动 | 波动 **+0.248/+0.276/+0.245**（p 0.001/0.001/0.019） |
| L3 | 资金合力 J_Y | 机构大宗 / 融资净买入 / 龙虎榜 20 日 Z 的对称合力 C·D·sgn(Σf) | 波动 **−0.212/−0.240/−0.100**（p 0.001/0.001/0.376） |

验证方法：不重叠子样本 + Spearman IC + 1000 次置换（双尾 p）+ 五分位 ΔQ；
信号(t) 只用截至 t 的数据，目标为 t 之后 N 日对数收益 / 已实现波动。
完整证据见 [`验证报告.md`](验证报告.md)。

## 六状态判读

阈值 = **滚动 250 交易日分位 p30/p70**（防前视）。L1/L2 每 5 个交易日更新一次，
L3 每个交易日更新（分位窗口同为 250 交易日）。

| # | 状态 | 判定 | 前瞻 20 日收益（样本内实测） |
|---|---|---|---|
| 1 | 主线趋势期 | 谱隙 ≥ p70 且 RV < p70 | +1.15% |
| 2 | 主线过热期 | 谱隙 ≥ p70 且 RV ≥ p70 | +0.76% |
| 3 | 系统性风险期 | 谱隙 ≤ p30 且 RV > p70 | −2.45% |
| 4 | 缩量低迷期 | 谱隙 ≤ p30 且 RV ≤ p30 | −0.65% |
| 5 | 资金撤离期 | J_Y ≤ p30（且不在 1–4） | +0.54% |
| 6 | 常态震荡期 | 其余 | +0.36% |

关键对比：主线趋势期 vs 系统性风险期，前瞻 20 日收益差 **+3.60pp**。

## 季频资金背景

被动 ETF / 主动公募净申购（亿份）与杠杆游资净额（亿元），并列展示、不进合力。
严格测法下无可验证预测力，仅作「被动化趋势」的背景事实。

---

## 快速开始

依赖：Python 3（≥3.10）+ numpy。

```bash
pip install -r requirements.txt

# 0. 首次使用：重建数据（data/ 约 10MB，未入库；见下文「数据」）
python3 tools/rebuild_data.py            # 指数历史 + 四臂资金流，约 5–20 分钟

# 1. 日常增量更新（指数日线 + 日频资金 + 季频自动触发）
python3 tools_update_all.py

# 2. 周度诊断（落盘 runs/weekly/<anchor>.md，并追加 history.csv）
python3 weekly.py

# 3. 日报诊断（当前状态速览 + 切换预警，仅打印）
python3 run_full.py

# 可选：回测 / 六状态统计 / 仪表盘 / 季频全量抓取
python3 run_backtest.py
python3 run_sixstate.py
python3 make_dashboard.py                # 生成 dashboard.html
python3 tools/fetch_quarterly.py --pool all   # 季频全量（约 20–30 分钟）
```

### 输出怎么看

- **当前状态**：六状态名 + 三条依据（谱隙 / RV / J_Y 的数值与滚动分位）。
- **切换预警**：哪个分位接近 0.3 / 0.7 边界（<5pp 提示），可能切向哪个状态。
- **三层读数**：每层的原始值、滚动分位、历史极值。
- **与上周对比**（`weekly.py`）：数值与判读变化。
- **季频背景**：最新完整季度 + 近四季 / 近一季的被动化趋势。
- 周报存档在 `runs/weekly/<anchor>.md`，历史判读见 `runs/weekly/history.csv`。

---

## 目录结构

```
caqtd-v2/                  框架本体
├── optimal.py             三层指标 + 六状态 + 切换预警（单一状态来源 build_rows/build_states）
├── validate.py            严格验证 harness（IC / 置换 p / ΔQ）
├── lib.py                 纯 Python 数学工具（无 numpy）
├── report.py              报告生成（周报完整版 / 日报速览）
├── weekly.py              周度诊断入口（落盘）
├── run_full.py            日报诊断入口
├── run_backtest.py        状态回测
├── run_sixstate.py        六状态频率 / 前瞻收益 / 转移矩阵
├── make_dashboard.py      生成 dashboard.html
├── run_*.py               单项验证脚本（谱隙 vs S_E、边缘态、季频等）
├── tools/
│   ├── update_index.py    指数日线增量更新
│   ├── update_daily.py    四臂资金流增量更新
│   ├── fetch_quarterly.py 季频申购赎回抓取
│   └── rebuild_data.py    全量重建（首次用）
├── tools_update_all.py    一键更新编排
├── data/                  数据（不入库，见下）
├── runs/weekly/           周报存档 + history.csv
├── 验证报告.md             完整验证证据（13 节）
└── 工程评估报告.md         工程问题清单与修复记录
```

## 数据

`data/` 约 10MB，未随仓库分发。首次使用运行:

```bash
python3 tools/rebuild_data.py
```

| 文件 | 覆盖 | 来源 |
|---|---|---|
| `indices.csv` | 39 个指数，2018-09-04 起 | 新浪财经日线 |
| `arm_block_inst.csv` | 机构大宗净买入，2020-01-02 起 | 东方财富数据中心 |
| `arm_margin_net.csv` | 融资净买入（RZMRE−RZCHE），2010-03-31 起 | 东方财富数据中心 |
| `arm_lhb_net.csv` | 龙虎榜净买入，2020-01-02 起 | 东方财富数据中心 |
| `arm_connect.csv` | 沪深股通成交总额（外资活跃度参考，不进合力），2020-01-02 起 | 东方财富数据中心 |
| `etf_gmbd.jsonl` / `active_gmbd.jsonl` | 全市场 ETF / 主动公募季报申购赎回 | 天天基金 |

若数据接口变更导致重建失败，请按 `tools/` 中脚本自带的接口说明调整。

## DSH 插件

`dsh-plugin/` 是框架的薄封装，提供工具 `caqtd_v2`、命令 `/caqtd2` 与侧边栏面板。
插件不包含任何计算逻辑，只调用本仓库的 Python 脚本；框架目录通过配置项
`qefDir` 或环境变量 `CAQTD_V2_DIR` 指定，默认 `~/caqtd-v2`。

### 安装方式

**方式一：DSH 网页版插件市场（社区目录）**
在 DSH 网页版「DeepSeek Harness 插件市场」搜索 `caqtd`，点「安装」即可
（插件以 GitHub 源码方式安装：`github:ichuifeng/caqtd-v2#<sha>`）。
*需该条目合并进 awesome-dsh-plugin 社区目录后才可搜索到。*

**方式二：发现索引（自定义索引源）**
DSH → 插件 → 发现 → 添加索引源：

```
https://raw.githubusercontent.com/ichuifeng/caqtd-v2/main/docs/index.json
```

随后在发现页搜索 `caqtd` 安装（Git 源，固定到 `dsh-plugin/` 子目录）。

**方式三：命令行（固定到 `dsh-plugin/` 子目录）**

```bash
dsh plugin --profile web add "github:ichuifeng/caqtd-v2#<commit>&path:/dsh-plugin"
```

**方式四：本地目录**
DSH → 插件 → 添加插件 → 选择本仓库的 `dsh-plugin/` 目录，或
`dsh plugin install <本仓库路径>/dsh-plugin`。

> 安装插件前请先把本仓库克隆到要作为框架目录的位置（默认 `~/caqtd-v2`），
> 并完成 `pip install -r requirements.txt` 与 `python3 tools/rebuild_data.py`。
> 若框架在别处，设置环境变量 `CAQTD_V2_DIR=/path/to/caqtd-v2`。

## 已知局限（务必阅读）

- 六状态样本约 325 个信号点（2020-04 起），状态 1 / 3 各约 24 个样本，统计效力有限。
- IC 在 0.15–0.29 之间，统计显著但经济显著性中等。
- 谱隙与 v1.1 谱熵相关 −0.921，属于对谱熵的边际改进，不是独立的新信号。
- 回测为单一历史路径（约 6 次换仓），不构成策略有效性证明。
- 全部工作基于事后样本探索，未做严格的样本外验证。

## 许可证

[MIT](LICENSE)
