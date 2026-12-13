import { useResolvedTheme } from './theme'

/**
 * 차트(recharts)는 SVG 속성으로 색을 받아서 CSS 변수가 닿지 않으므로, 테마별 값을 여기 모은다.
 * 값은 index.css의 라이트/다크 색 변수와 같다. 강조는 하나(잉크 블루)만, 나머지는 회색 단계.
 */
const CHART_COLORS = {
  light: {
    ink: '#2f4fa3',
    neutralBar: '#cbc7be',
    softBar: '#e3e0d9',
    midBar: '#a29d93',
    grid: '#e3e0d9',
    axis: '#736e65',
    cursor: '#f8f7f4',
    tooltipBg: '#ffffff',
    tooltipText: '#1f1d1a',
  },
  dark: {
    ink: '#8da5e8',
    neutralBar: '#46423c',
    softBar: '#2f2c28',
    midBar: '#6e695f',
    grid: '#2f2c28',
    axis: '#a39e94',
    cursor: '#24221f',
    tooltipBg: '#1b1a17',
    tooltipText: '#f1efea',
  },
} as const

export type ChartColors = (typeof CHART_COLORS)[keyof typeof CHART_COLORS]

export function useChartColors(): ChartColors {
  return CHART_COLORS[useResolvedTheme()]
}
