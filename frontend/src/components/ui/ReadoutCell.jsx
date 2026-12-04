import React from 'react';

/**
 * One instrument cell in a `.ui-cells` row: icon chip, label, the measured value and a context line.
 * A missing value renders "—" in the quiet ink; pass `children` for a non-numeric readout (LED + text).
 */
export default function ReadoutCell({ icon: Icon, label, value = undefined, unit = undefined, sub = undefined, mono = false, tone = undefined, children = undefined }) {
    const empty = children == null && (value == null || value === '');
    return (
        <div className={`ui-cell${tone ? ` is-${tone}` : ''}`}>
            {Icon ? <span className="ui-cell-icon"><Icon size={16} strokeWidth={1.8} aria-hidden /></span> : null}
            <div className="ui-cell-copy">
                <span className="ui-cell-label">{label}</span>
                <span className={`ui-cell-value${mono ? ' is-mono' : ''}${empty ? ' is-empty' : ''}`}>
                    {children != null ? children : empty ? '—' : value}
                    {!empty && unit ? <small>{unit}</small> : null}
                </span>
                {sub ? <span className="ui-cell-sub">{sub}</span> : null}
            </div>
        </div>
    );
}
