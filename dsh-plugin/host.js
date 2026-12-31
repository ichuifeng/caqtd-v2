/**
 * CAQTD-v2 插件入口。
 *
 * Host-only 工具插件：注册一个 `caqtd_v2` 工具，按 mode（weekly/daily/update）
 * 调用 Python 框架脚本，返回结构诊断报告文本。
 * 框架代码与数据保持 workspace 单一来源（caqtd-v2/），插件只做薄封装。
 */
import { register } from './lib/tools.js'
import { registerCommand } from './lib/command.js'

export const name = 'caqtd-v2'
export const inject = ['tools', 'commands']

export function apply(ctx, config = {}) {
  register(ctx, config)
  registerCommand(ctx, config)
}
