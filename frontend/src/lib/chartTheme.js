/**
 * Shared chart styling (Chart.js + Recharts), driven entirely by design tokens.
 * Pass the object from useTokens() — never literal colours.
 */
import { withAlpha } from './tokens';

const TICK_SIZE = 12;

/** Vertical fade under a single line: series colour at the top, transparent at the baseline. */
function areaFill(color, alpha = 0.22) {
    return (ctx) => {
        const { chart } = ctx;
        const area = chart?.chartArea;
        if (!area) return withAlpha(color, alpha * 0.5);
        const g = chart.ctx.createLinearGradient(0, area.top, 0, area.bottom);
        g.addColorStop(0, withAlpha(color, alpha));
        g.addColorStop(1, withAlpha(color, 0));
        return g;
    };
}

function tooltip(t) {
    return {
        backgroundColor: t.tooltipBg,
        titleColor: t.tooltipText,
        bodyColor: t.tooltipText,
        borderWidth: 0,
        padding: { x: 12, y: 10 },
        cornerRadius: 10,
        caretSize: 6,
        displayColors: true,
        boxWidth: 8,
        boxHeight: 8,
        boxPadding: 4,
        usePointStyle: true,
        titleFont: { family: t.fontSans, size: 13, weight: 600 },
        bodyFont: { family: t.fontSans, size: 12 },
        titleMarginBottom: 6,
    };
}

/** Chart.js line options. `t` = useTokens() snapshot. */
export function buildLineChartOptions(t, overrides = {}) {
    const tick = { color: t.axis, font: { family: t.fontSans, size: TICK_SIZE } };
    return {
        responsive: true,
        maintainAspectRatio: false,
        animation: { duration: 300 },
        interaction: { intersect: false, mode: 'index' },
        elements: {
            line: { borderCapStyle: 'round', borderJoinStyle: 'round' },
            point: { hoverRadius: 5, hitRadius: 8 },
        },
        plugins: {
            legend: { display: false },
            tooltip: tooltip(t),
        },
        scales: {
            x: {
                grid: { display: false },
                border: { color: t.lineStrong },
                ticks: { ...tick, maxTicksLimit: 8, maxRotation: 0, padding: 6 },
            },
            y: {
                min: 0,
                grid: { color: t.grid, drawTicks: false },
                border: { display: false, dash: [3, 4] },
                ticks: { ...tick, maxTicksLimit: 5, padding: 10 },
            },
        },
        ...overrides,
    };
}

/** Chart.js bar options: rounded tops, quiet grid, same tooltip as lines. */
export function buildBarChartOptions(t, overrides = {}) {
    const base = buildLineChartOptions(t);
    return {
        ...base,
        interaction: { intersect: false, mode: 'index' },
        elements: { bar: { borderRadius: { topLeft: 6, topRight: 6 }, borderSkipped: 'start' } },
        datasets: { bar: { maxBarThickness: 36, categoryPercentage: 0.8, barPercentage: 0.9 } },
        ...overrides,
    };
}

/** Chart.js line datasets in fixed categorical order (series i → --chart-(i+1)). */
export function buildLineDatasets(t, series) {
    return series.map((s, i) => {
        const color = s.color || t.series[i % t.series.length];
        const single = series.length === 1;
        return {
            label: s.label,
            data: s.data,
            borderColor: color,
            backgroundColor: single ? areaFill(color) : withAlpha(color, 0.06),
            fill: s.fill ?? single,
            tension: 0.35,
            pointRadius: 0,
            pointHoverRadius: 5,
            pointHoverBorderWidth: 2,
            pointHoverBorderColor: t.surface,
            pointHoverBackgroundColor: color,
            borderWidth: single ? 2.5 : 2,
        };
    });
}

/** Props shared by every Recharts chart: axes, grid, tooltip. */
export function rechartsTheme(t) {
    const tick = { fill: t.axis, fontSize: TICK_SIZE, fontFamily: t.fontSans };
    return {
        grid: { stroke: t.grid, strokeDasharray: '3 4', vertical: false },
        xAxis: { tick, tickLine: false, axisLine: { stroke: t.lineStrong }, minTickGap: 16, tickMargin: 8 },
        yAxis: { tick, tickLine: false, axisLine: false, width: 44, tickMargin: 6 },
        tooltip: {
            cursor: { stroke: t.lineStrong, strokeWidth: 1, fill: withAlpha(t.text, 0.05) },
            contentStyle: {
                background: t.tooltipBg,
                border: 'none',
                borderRadius: 10,
                padding: '10px 12px',
                fontFamily: t.fontSans,
                fontSize: 12,
                boxShadow: '0 8px 24px -8px rgba(0,0,0,0.35)',
            },
            labelStyle: { color: t.tooltipText, fontFamily: t.fontSans, fontWeight: 600, marginBottom: 6, fontSize: 13 },
            itemStyle: { color: t.tooltipText, padding: '1px 0' },
        },
        legend: { wrapperStyle: { fontSize: 13, color: t.text2 }, iconType: 'circle', iconSize: 8 },
        bar: { radius: [6, 6, 2, 2], maxBarSize: 36 },
        area: { fillOpacity: 0.18, strokeWidth: 2.5 },
        series: t.series,
    };
}
