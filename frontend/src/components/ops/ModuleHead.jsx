/**
 * Module header for the ops pages (direction A): icon, title and an optional sub-line on the
 * left, status / actions on the right. Same anatomy as the Overview modules.
 */
import React from 'react';

export default function ModuleHead({ icon: Icon, title, sub, id, level = 2, children, className = '' }) {
    const H = `h${level}`;
    return (
        <div className={`panel-head ops-mhead${className ? ` ${className}` : ''}`}>
            <div className="module-head ops-mhead-main">
                {Icon ? <Icon size={18} strokeWidth={1.8} aria-hidden /> : null}
                <div className="ops-mhead-text">
                    <H className="panel-title" id={id}>{title}</H>
                    {sub ? <p className="panel-sub">{sub}</p> : null}
                </div>
            </div>
            {children ? <div className="ops-mhead-side">{children}</div> : null}
        </div>
    );
}
