/**
 * Gauge: a semicircular instrument dial. The arc shows value/max; with no measured value it shows
 * only the empty track and "—" (never a placeholder number). Styling lives in base.css (.gauge*).
 */
import React from 'react';

const R = 80;                  // radius in the 200 x 120 viewBox
const LEN = Math.PI * R;       // length of the half circle

export default function Gauge({ label, value, max, unit, sub, tone = 'accent', format }) {
    const has = typeof value === 'number' && Number.isFinite(value);
    const hasMax = typeof max === 'number' && Number.isFinite(max) && max > 0;
    const frac = has && hasMax ? Math.max(0, Math.min(1, value / max)) : 0;
    const shown = has ? (format ? format(value) : value.toLocaleString()) : '—';
    return (
        <div className={`gauge gauge--${tone}`}>
            <div className="gauge-label">{label}</div>
            <div className="gauge-dial">
                <svg viewBox="0 0 200 116" role="img" aria-label={`${label}: ${shown}${has && hasMax ? ` of ${max}` : ''}`}>
                    <path className="gauge-track" d="M20 100 A80 80 0 0 1 180 100" pathLength={LEN} />
                    {has && hasMax ? (
                        <path
                            className="gauge-arc"
                            d="M20 100 A80 80 0 0 1 180 100"
                            pathLength={LEN}
                            strokeDasharray={`${frac * LEN} ${LEN}`}
                        />
                    ) : null}
                </svg>
                <div className="gauge-value">
                    <span className={has ? '' : 'is-empty'}>{shown}</span>
                    {has && (hasMax || unit) ? <small>{hasMax ? `/ ${max.toLocaleString()}` : unit}</small> : null}
                </div>
            </div>
            {sub ? <div className="gauge-sub">{sub}</div> : null}
        </div>
    );
}
