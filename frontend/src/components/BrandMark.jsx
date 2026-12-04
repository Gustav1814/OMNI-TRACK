import React from 'react';

/** OmniTrack mark: circular viewfinder, lens ring, the tracked subject (orange trail) and the focal core. */
export default function BrandMark({ className }) {
    return (
        <svg className={className} viewBox="0 0 120 120" aria-hidden="true" focusable="false">
            <path
                d="M110.46 72.58A52 52 0 0 1 72.58 110.46 M47.42 110.46A52 52 0 0 1 9.54 72.58 M9.54 47.42A52 52 0 0 1 47.42 9.54 M72.58 9.54A52 52 0 0 1 110.46 47.42"
                fill="none" stroke="currentColor" strokeWidth="10"
            />
            <circle cx="60" cy="60" r="36" fill="none" stroke="currentColor" strokeOpacity="0.28" strokeWidth="2" />
            <path d="M17.70 47.87A44 44 0 0 1 92.70 30.56" fill="none" stroke="var(--accent-fill)" strokeOpacity="0.55" strokeWidth="4" strokeLinecap="round" />
            <circle cx="92.7" cy="30.56" r="6" fill="var(--accent-fill)" />
            <circle cx="60" cy="60" r="13" fill="var(--accent-fill)" />
        </svg>
    );
}
