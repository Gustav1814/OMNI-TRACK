/**
 * Readout row (same anatomy as the Overview readouts): icon, label and context on the left,
 * the measured value on the right. No value -> "—", never a placeholder number.
 */
import React from 'react';
import { Link } from 'react-router-dom';

export default function Readout({ icon: Icon, label, value, unit, sub, to, tone, decimals = 0, text }) {
    const has = value !== null && value !== undefined && Number.isFinite(Number(value));
    const shown = text != null
        ? text
        : has
            ? Number(value).toLocaleString(undefined, { minimumFractionDigits: decimals, maximumFractionDigits: decimals })
            : '—';
    const body = (
        <>
            <span className={`ops-readout-icon${tone ? ` is-${tone}` : ''}`}><Icon size={17} strokeWidth={1.9} aria-hidden /></span>
            <span className="ops-readout-text">
                <span className="ops-readout-label">{label}</span>
                {sub ? <span className="ops-readout-sub" title={typeof sub === 'string' ? sub : undefined}>{sub}</span> : null}
            </span>
            <span className={`ops-readout-value${has || text != null ? '' : ' is-empty'}${text != null ? ' ops-readout-value--text' : ''}`}>
                {shown}
                {(has || text != null) && unit ? <small>{unit}</small> : null}
            </span>
        </>
    );
    return to
        ? <Link to={to} className="panel ops-readout">{body}</Link>
        : <div className="panel ops-readout">{body}</div>;
}
