# CAQTD v2 插件（DSH 薄封装）

中国A股结构诊断框架的 DSH 插件。框架代码与数据在仓库根目录（caqtd-v2 本体），
本插件只注册工具 / 命令 / 侧边栏面板，不包含任何计算逻辑。

仓库：<https://github.com/ichuifeng/caqtd-v2>（插件位于 `dsh-plugin/`）

## 安装

1. 先准备框架：

   ```bash
   git clone https://github.com/ichuifeng/caqtd-v2.git ~/caqtd-v2
   cd ~/caqtd-v2
   pip install -r requirements.txt
   python3 tools/rebuild_data.py       # 首次重建数据（约 5–20 分钟）
   ```

2. 插件安装（任选其一）：
   - **DSH 网页版插件市场**：在「DeepSeek Harness 插件市场」搜索 `caqtd`，点「安装」。
   - **发现索引**：DSH → 插件 → 发现 → 添加索引源：
     `https://raw.githubusercontent.com/ichuifeng/caqtd-v2/main/docs/index.json`
     然后在发现页搜索 `caqtd` 安装。
   - **命令行**：`dsh plugin --profile web add "github:ichuifeng/caqtd-v2#<commit>&path:/dsh-plugin"`
   - **本地目录**：DSH → 插件 → 添加插件 → 选择本目录 `dsh-plugin/`

3. 框架目录定位：插件默认使用 `~/caqtd-v2`；若框架在别处，设置环境变量
   `CAQTD_V2_DIR=/path/to/caqtd-v2`，或在插件配置里写 `qefDir`。

## 三层指标

| 层 | 量 | 定义 | 验证 IC |
|---|---|---|---|
| L1 | 谱隙 λ₁/λ₂ | 13 互斥行业指数 60 日相关矩阵最大/次大特征值比 | 收益 +0.156/+0.259/+0.291 |
| L2 | 已实现波动 RV | 沪深300 60 日年化波动 | 波动 +0.248/+0.276/+0.245 |
| L3 | 资金合力 J_Y | 机构大宗/融资净买入/龙虎榜 20 日 Z 的对称合力 | 波动 −0.212/−0.240 |

六状态判读（滚动 250 交易日分位 p30/p70 防前视）：
主线趋势期 / 主线过热期 / 系统性风险期 / 缩量低迷期 / 资金撤离期 / 常态震荡期。

季频资金背景（并列展示，非预测）：被动 ETF / 主动公募净申购、杠杆游资净额。

## 用法

- 工具 `caqtd_v2`：mode = `weekly` / `daily` / `update`
- 命令 `/caqtd2 [daily|weekly|update]`
- 侧边栏面板：三个按钮（日报诊断 / 周度诊断 / 更新数据）

详见 `docs/DETAIL.md` 与框架仓库的 `验证报告.md`。

## 许可

MIT
