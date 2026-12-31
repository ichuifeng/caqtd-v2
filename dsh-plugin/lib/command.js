/**
 * CAQTD-v2 斜杠命令注册（/caqtd2）。
 *
 * 与工具 `caqtd_v2` 共用同一套 Python 框架脚本（单一实现，两个调用方）：
 *   /caqtd2 daily  → run_full.py（日报诊断：当前状态速览 + 切换预警，仅打印）
 *   /caqtd2 weekly → weekly.py（周度结构诊断，与上周对比并落盘存档）
 *   /caqtd2 update → tools_update_all.py（指数日线 + 日频资金 + 自动触发季频）
 * 缺省参数按 weekly 处理。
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
// 三种模式：诊断（快，秒级）与数据更新（慢，季频 fetch 可能 10–30 分钟）。
const SCRIPTS = { weekly: 'weekly.py', daily: 'run_full.py', update: 'tools_update_all.py' }
const REPORT_TIMEOUT_MS = 180000
const UPDATE_TIMEOUT_MS = 40 * 60 * 1000 // 更新含季频全市场 fetch，给足余量
const MAX_BUFFER = 32 * 1024 * 1024

export function registerCommand(ctx, config = {}) {
  const qefDir = config.qefDir || DEFAULT_QEF_DIR
  const reportTimeoutMs = Number(config.timeoutMs) || REPORT_TIMEOUT_MS
  const updateTimeoutMs = Number(config.updateTimeoutMs) || UPDATE_TIMEOUT_MS

  ctx.commands.register({
    name: 'caqtd2',
    description: '运行 CAQTD-v2 中国A股结构诊断（谱隙 λ₁/λ₂ / 已实现波动 RV / 资金合力 J_Y + 六状态 + 季频资金背景），或更新数据（指数日线 + 日频资金 + 自动触发季频）。',
    input: { hint: '[daily|weekly|update]' },
    handler: async ({ rawInput, signal }) => {
      const arg = (rawInput ?? '').trim().toLowerCase()
      const mode = SCRIPTS[arg] ? arg : 'weekly'
      const script = SCRIPTS[mode]
      const timeoutMs = mode === 'update' ? updateTimeoutMs : reportTimeoutMs

      if (signal?.aborted) return { kind: 'error', text: '[CAQTD-v2] 已取消。' }

      try {
        const { stdout, stderr } = await execFileAsync('python3', [script], {
          cwd: qefDir,
          timeout: timeoutMs,
          maxBuffer: MAX_BUFFER,
          encoding: 'utf8',
          signal,
        })

        let text = stdout
        if (stderr && stderr.trim()) text += `\n[stderr]\n${stderr}`
        return { kind: 'success', text }
      } catch (error) {
        if (error?.name === 'AbortError') {
          return { kind: 'error', text: '[CAQTD-v2] 已取消。' }
        }
        if (error?.killed && error?.signal === 'SIGTERM') {
          return { kind: 'error', text: `[CAQTD-v2] 执行超时（>${timeoutMs}ms）。` }
        }
        const detail = error?.stderr ? `\n[stderr]\n${error.stderr}` : ''
        return { kind: 'error', text: `[CAQTD-v2] 执行失败：${error?.message ?? error}${detail}` }
      }
    },
  })
}
