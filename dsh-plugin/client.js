/**
 * CAQTD-v2 客户端 UI 模块（侧边栏面板，自包含）。
 *
 * 面板上有「日报诊断 / 周度诊断 / 更新数据」三个按钮，点击后通过
 * `ctx.remote.commands.execute(sessionId, '/caqtd2 <mode>', [])` 直接执行
 * Host 侧的斜杠命令，并把报告文本渲染在面板内 —— 不预填输入框、不依赖
 * 用户再按回车。
 *
 * 框架本身（caqtd-v2/ 的 Python 代码、公式、阈值、数据）一个字不改；这里也
 * 不做任何计算，只是触发 Host 侧已有的 /caqtd2 命令并展示结果。
 */
window.__ModuleLoader__.load({
  id: 'dsh-caqtd-v2',
  factory(require) {
    const React = require('react')
    const h = React.createElement

    const PANEL_ID = 'caqtd-v2'

    // 与 icon.svg 一致：谱（折线山峰）图标，按 size 渲染。
    function PanelIcon({ size }) {
      return h('svg', {
        viewBox: '0 0 36 36',
        width: size,
        height: size,
        'aria-hidden': true,
        style: { display: 'block', pointerEvents: 'none' },
      },
        h('rect', { width: 36, height: 36, rx: 8, fill: '#0d1b2a' }),
        h('path', { d: 'M8 27 L15 12 L19 19 L24 8 L28 27 Z', fill: '#4cc9f0' }),
        h('path', { d: 'M15 12 L19 19 L24 8', stroke: '#0d1b2a', strokeWidth: 2, fill: 'none' }))
    }

    const btnStyle = {
      padding: '8px 16px',
      borderRadius: 8,
      border: '1px solid var(--dsw-alias-border, currentColor)',
      background: 'transparent',
      color: 'inherit',
      cursor: 'pointer',
      fontSize: 14,
    }

    function PanelPage({ run }) {
      const [phase, setPhase] = React.useState('idle') // idle | busy | done | error
      const [text, setText] = React.useState('')
      const [modeName, setModeName] = React.useState('')

      const doRun = async (mode) => {
        setModeName(mode === 'daily' ? '日报诊断' : mode === 'weekly' ? '周度诊断' : '数据更新')
        setPhase('busy')
        setText('')
        const result = await run(mode)
        if (result && result.error) {
          setPhase('error')
          setText(result.error)
        } else {
          setPhase('done')
          setText(result.text)
        }
      }

      return h('div', {
        style: {
          padding: 24,
          maxWidth: 860,
          margin: '0 auto',
          fontFamily: 'system-ui, -apple-system, sans-serif',
          lineHeight: 1.6,
        },
      },
        h('h1', { style: { fontSize: 20, margin: '0 0 4px' } }, 'CAQTD v2'),
        h('p', { style: { margin: '0 0 16px', color: 'var(--dsw-alias-text-secondary, #888)' } },
          '中国A股结构诊断框架'),
        h('p', { style: { margin: '0 0 12px' } },
          '三层指标 + 六状态判读 + 季频资金背景：'),
        h('ul', { style: { margin: '0 0 16px', paddingLeft: 20 } },
          h('li', null, '谱隙 λ₁/λ₂ —— 13 行业指数 60 日相关矩阵最大/次大特征值比，判单因子主导度'),
          h('li', null, '已实现波动 RV —— 沪深300 60 日年化波动，判波动聚集'),
          h('li', null, '资金合力 J_Y —— 机构大宗 / 融资净买入 / 龙虎榜 三路资金对称合力'),
          h('li', null, '六状态判读 —— 主线趋势/主线过热/系统性风险/缩量低迷/资金撤离/常态震荡'),
          h('li', null, '季频资金背景 —— 被动ETF / 主动公募净申购、杠杆游资净额（并列展示，非预测）')),
        h('div', { style: { display: 'flex', gap: 12, flexWrap: 'wrap' } },
          h('button', { onClick: () => doRun('daily'), disabled: phase === 'busy', style: btnStyle }, '日报诊断'),
          h('button', { onClick: () => doRun('weekly'), disabled: phase === 'busy', style: btnStyle }, '周度诊断'),
          h('button', { onClick: () => doRun('update'), disabled: phase === 'busy', style: btnStyle }, '更新数据')),
        phase === 'busy' && h('p', { style: { marginTop: 16, color: 'var(--dsw-alias-text-secondary, #888)' } },
          modeName === '数据更新'
            ? '正在更新数据…（指数日线 + 日频资金；季频仅在季度披露完成后自动触发，可能需 10–30 分钟）'
            : `正在运行${modeName}…（首次可能需数秒）`),
        (phase === 'done' || phase === 'error') && h('pre', {
          style: {
            marginTop: 16,
            padding: 16,
            borderRadius: 8,
            border: '1px solid var(--dsw-alias-border, currentColor)',
            background: 'var(--dsw-alias-bg-subtle, transparent)',
            whiteSpace: 'pre-wrap',
            wordBreak: 'break-word',
            fontFamily: 'ui-monospace, SFMono-Regular, Menlo, monospace',
            fontSize: 12,
            lineHeight: 1.5,
            maxHeight: '60vh',
            overflow: 'auto',
          },
        }, text))
    }

    return {
      inject: ['slots', 'remote', 'remote.commands', 'sessions'],
      apply(ctx) {
        const run = async (mode) => {
          const snap = ctx.sessions.list.getSnapshot()
          // 优先「当前主视图会话」（retainedBy.mainView > 0），多会话时不会误注入
          // 列表第一个旧会话；找不到主视图会话再回退到 ids[0]。
          const byId = snap.byId || {}
          let sessionId = Object.values(byId).find(s => (s?.retainedBy?.mainView ?? 0) > 0)?.id
          if (!sessionId) {
            const ids = Array.isArray(snap.ids) ? snap.ids : []
            if (ids.length === 0) {
              return { error: '（无可用会话）请先在左侧新建一个对话，再回到本面板重试。' }
            }
            sessionId = ids[0]
          }
          let r
          try {
            r = await ctx.remote.commands.execute(sessionId, `/caqtd2 ${mode}`, [])
          } catch (err) {
            return { error: `执行失败：${err?.message ?? err}` }
          }
          if (!r.ok) return { error: `执行失败：${r.error?.message ?? ''} (${r.error?.code ?? ''})` }
          if (r.value === undefined) return { error: `未知命令：/caqtd2 ${mode}` }
          const res = r.value.result
          if (res.kind === 'error') return { error: `诊断出错：${res.text}` }
          return { text: res.text ?? '' }
        }

        // 侧边栏图标：id 寻址到下面 main keyed slot 的面板。
        ctx.slots.inject('sidebar.panellist', () => ctx.slots.register({
          name: 'sidebar.panellist',
          id: PANEL_ID,
          order: 52,
          label: 'CAQTD v2',
        }, PanelIcon))

        // 主面板：同一 PANEL_ID。
        const Page = (props) => h(PanelPage, { ...props, run })
        ctx.slots.inject('main', () => ctx.slots.register({
          name: 'main',
          key: PANEL_ID,
        }, Page))
      },
    }
  },
})
