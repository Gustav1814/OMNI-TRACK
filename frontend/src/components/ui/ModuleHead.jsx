import React from 'react';

/**
 * Module header (direction A): icon, title and an optional sub line on the left, status or
 * actions on the right. Renders inside `.panel-body`. `as` sets the heading level.
 */
export default function ModuleHead({ icon: Icon, title, sub, as: Heading = 'h2', children = undefined, className = '' }) {
    return (
        <div className={`panel-head ui-module-head ${className}`.trim()}>
            <div className="module-head">
                {Icon ? <span className="ui-module-icon"><Icon size={17} strokeWidth={1.8} aria-hidden /></span> : null}
                <div className="ui-module-copy">
                    <Heading className="panel-title">{title}</Heading>
                    {sub ? <p className="panel-sub">{sub}</p> : null}
                </div>
            </div>
            {children ? <div className="ui-module-actions">{children}</div> : null}
        </div>
    );
}
