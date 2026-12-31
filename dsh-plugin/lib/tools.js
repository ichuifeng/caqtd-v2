/**
 * CAQTD-v2 工具注册。
 *
 * 走 ToolRegistry 原始契约：parameters 是 JSON Schema，output.render 返回内容块
 * 数组，execute 返回值过 JSON 往返。
 *
 * 工具：caqtd_v2
 *   mode=weekly → python3 weekly.py（周度结构诊断，与上周对比并落盘存档）
 *   mode=daily  → python3 run_full.py（日报诊断：当前状态速览 + 切换预警，仅打印）
 *   mode=update → python3 tools_update_all.py（指数日线 + 日频资金 + 自动触发季频）
 */
import { execFile } from 'node:child_process'
import { promisify } from 'node:util'

const execFileAsync = promisify(execFile)

import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'

// 框架目录：优先配置项 config.qefDir → 环境变量 CAQTD_V2_DIR → ~/caqtd-v2（及常见工作区路径，含 weekly.py 的目录优先）
function defaultQefDir() {
  const candidates = [
    process.env.CAQTD_V2_DIR,
    path.join(os.homedir(), 'caqtd-v2'),
    path.join(os.homedir(), 'Documents', 'deepseek-harness', 'default-workspace', 'caqtd-v2'),
  ].filter(Boolean)
  for (const dir of candidates) {
    try { if (fs.existsSync(path.join(dir, 'weekly.py'))) return dir } catch {}
  }
  return candidates[0] || path.join(os.homedir(), 'caqtd-v2')
}
const DEFAULT_QEF_DIR = defaultQefDir()
const SCRIPTS = { weekly: 'weekly.py', daily: 'run_full.py', update: 'tools_update_all.py' }
const REPORT_TIMEOUT_MS = 180000
const UPDATE_TIMEOUT_MS = 40 * 60 * 1000 // 更新含季频全市场 fetch，给足余量
const MAX_BUFFER = 32 * 1024 * 1024 // 报告文本 + 可能的 stderr

const text = (t) => [{ type: 'text', text: t }]

/** 工具结果必须是严格 JSON，返回值过 JSON 往返避免 undefined。 */
const clean = (value) => JSON.parse(JSON.stringify(value ?? null))

const OUTPUT_SCHEMA = {
  type: 'object',
  additionalProperties: true,
  properties: {},
  description: '结构化结果，渲染层会转成可读文本',
}

export function register(ctx, config = {}) {
  const qefDir = config.qefDir || DEFAULT_QEF_DIR
  const reportTimeoutMs = Number(config.timeoutMs) || REPORT_TIMEOUT_MS
  const updateTimeoutMs = Number(config.updateTimeoutMs) || UPDATE_TIMEOUT_MS

  ctx.tools.register({
    name: 'caqtd_v2',
    description:
      '运行 CAQTD-v2 中国A股结构诊断，或更新数据。三层指标：第一层谱隙 λ₁/λ₂（13 互斥行业指数 60 日窗口相关矩阵最大/次大特征值之比，判市场单因子主导度，正 IC 预测未来收益）；第二层已实现波动 RV（沪深300 60 日年化波动，判波动聚集，正 IC 预测未来波动）；第三层资金合力 J_Y（机构大宗/融资净买入/龙虎榜 三路资金 20 日 Z 的对称合力 C·D·sgn，负 IC 预测未来波动，独立于 RV）；外加季频资金背景（被动ETF/主动公募净申购、杠杆游资净额，并列展示不进 J，已验证无预测力只作背景事实）。六状态判读（滚动 250 交易日分位 p30/p70 防前视：主线趋势期/主线过热期/系统性风险期/缩量低迷期/资金撤离期/常态震荡期）。mode=weekly 时与上周读数对比并落盘存档到 runs/weekly/；mode=daily 时输出日报诊断（当前状态速览 + 切换预警，仅打印不落盘）；mode=update 时更新数据（指数日线+日频资金，季频仅在季度披露完成后自动触发）。',
    parameters: {
      type: 'object',
      additionalProperties: false,
      properties: {
        mode: {
          type: 'string',
          enum: ['weekly', 'daily', 'update'],
          default: 'weekly',
          description: 'weekly=周度结构诊断（与上周对比并落盘存档）；daily=日报诊断（当前状态速览+切换预警，仅打印不落盘）；update=更新数据（指数日线+日频资金，季频按披露完成自动触发，可能耗时 10–30 分钟）。',
        },
      },
    },
    output: {
      schema: OUTPUT_SCHEMA,
      render: (_args, value) => text(value.report),
    },
    async execute(args, exec) {
      const mode = SCRIPTS[args?.mode] ? args.mode : 'weekly'
      const script = SCRIPTS[mode]
      const timeoutMs = mode === 'update' ? updateTimeoutMs : reportTimeoutMs

      if (exec?.signal?.aborted) {
        return clean({ mode, report: '[CAQTD-v2] 已取消。' })
      }

      try {
        const { stdout, stderr } = await execFileAsync('python3', [script], {
          cwd: qefDir,
          timeout: timeoutMs,
          maxBuffer: MAX_BUFFER,
          encoding: 'utf8',
          signal: exec?.signal,
        })

        let report = stdout
        if (stderr && stderr.trim()) report += `\n[stderr]\n${stderr}`
        return clean({ mode, report })
      } catch (error) {
        if (error?.name === 'AbortError') {
          return clean({ mode, report: '[CAQTD-v2] 已取消。' })
        }
        if (error?.killed && error?.signal === 'SIGTERM') {
          return clean({ mode, report: `[CAQTD-v2] 执行超时（>${timeoutMs}ms）或被杀。\n${error?.stderr ?? ''}` })
        }
        const detail = error?.stderr ? `\n[stderr]\n${error.stderr}` : ''
        return clean({
          mode,
          report: `[CAQTD-v2] 执行失败：${error?.message ?? error}${detail}`,
        })
      }
    },
  })
}
