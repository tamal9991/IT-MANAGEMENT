// Chart styling. CSS variables, so charts follow light/dark mode like the rest of the app.
// Cold vs trained: orange vs blue, checked with the dataviz validator (colour-blind safe, 3:1 contrast).
export const SERIES = { cold: 'var(--color-chart-a)', trained: 'var(--color-chart-b)', single: 'var(--color-chart-b)' }
export const GRID = 'var(--color-line)'
export const AXIS = 'var(--color-line)'
export const INK = 'var(--color-muted)'
export const AXIS_PROPS = { stroke: AXIS, tick: { fill: INK, fontSize: 12 }, tickLine: false }
export const TOOLTIP_PROPS = {
  contentStyle: { background: 'var(--color-panel)', border: '1px solid var(--color-line)', borderRadius: 12, color: 'var(--color-ink)' },
  labelStyle: { color: 'var(--color-ink)', fontWeight: 600 },
  itemStyle: { color: 'var(--color-ink)' },
  cursor: { fill: 'var(--color-soft)' },
}
export const BAR_RADIUS = [4, 4, 0, 0]
export const pct = (v) => `${Math.round(v * 100)}%`
