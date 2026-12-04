/**
 * Evidence grid grouped by store-local day, then by camera. Each file is a small media module:
 * the frame with its time and type over it, then source, size and retention.
 */

import React, { useMemo } from 'react';
import { CalendarDays, Cctv, Film, Hourglass, Image as ImageIcon } from 'lucide-react';
import { EvidenceThumb } from '../alerts/EvidenceMedia';
import { fmtStoreTime, formatBytes, relTime, sourceLabel, storeDay } from '../alerts/alertFormat';

/** Retention: how long until the file is purged (an hourglass and text, amber when close). */
export function ExpiryBadge({ expiresAt, tz }) {
    if (!expiresAt) {
        return (
            <span className="ops-expiry" title="No expiry set">
                <Hourglass size={13} strokeWidth={1.75} aria-hidden /> Kept
            </span>
        );
    }
    const ms = new Date(expiresAt).getTime() - Date.now();
    if (!Number.isFinite(ms)) return null;
    const tone = ms <= 0 ? 'danger' : ms < 24 * 3600 * 1000 ? 'warn' : 'neutral';
    return (
        <span className={`ops-expiry is-${tone}`} title={`Deleted automatically ${fmtStoreTime(expiresAt, tz)}`}>
            <Hourglass size={13} strokeWidth={1.75} aria-hidden /> {ms <= 0 ? 'Expired' : `Expires ${relTime(expiresAt)}`}
        </span>
    );
}

export function groupCaptures(items, tz, cameraName) {
    const days = new Map();
    items.forEach((it) => {
        const { key, label } = storeDay(it.created_at, tz);
        if (!days.has(key)) days.set(key, { key, label, cameras: new Map(), count: 0 });
        const day = days.get(key);
        day.count += 1;
        const camKey = String(it.camera_id ?? 'unknown');
        if (!day.cameras.has(camKey)) day.cameras.set(camKey, { id: it.camera_id, name: cameraName(it.camera_id), items: [] });
        day.cameras.get(camKey).items.push(it);
    });
    // items arrive newest-first; Map keeps insertion order, so days and cameras do too
    return [...days.values()].map((d) => ({ ...d, cameras: [...d.cameras.values()] }));
}

export default function CaptureGrid({ items, tz, cameraName, onOpen }) {
    const groups = useMemo(() => groupCaptures(items, tz, cameraName), [items, tz, cameraName]);
    return (
        <div className="ops-cap-days">
            {groups.map((day) => (
                <section key={day.key} className="ops-cap-day" aria-label={day.label}>
                    <header className="ops-cap-dayhead">
                        <CalendarDays size={16} strokeWidth={1.8} aria-hidden />
                        <h3 className="ops-cap-daytitle">{day.label}</h3>
                        <span className="ops-tag">{day.count} file{day.count === 1 ? '' : 's'}</span>
                    </header>
                    {day.cameras.map((cam) => (
                        <div key={`${day.key}-${cam.id}`} className="ops-cap-cam">
                            <div className="ops-cap-camhead">
                                <Cctv size={15} strokeWidth={1.8} aria-hidden />
                                <strong>{cam.name}</strong>
                                <span className="ops-muted">{cam.items.length}</span>
                            </div>
                            <div className="ops-cap-grid">
                                {cam.items.map((it) => {
                                    const clip = it.kind === 'clip';
                                    return (
                                        <article key={it.id} className="ops-cap">
                                            <div className="ops-cap-media vf vf--on-media">
                                                <EvidenceThumb
                                                    item={it}
                                                    size="lg"
                                                    onClick={() => onOpen(it)}
                                                    title={`Open ${clip ? 'clip' : 'snapshot'} from ${fmtStoreTime(it.created_at, tz)}`}
                                                />
                                                <span className="ops-cap-osd" aria-hidden>
                                                    <span className="ops-cap-kind">
                                                        {clip ? <Film size={12} strokeWidth={2} /> : <ImageIcon size={12} strokeWidth={2} />}
                                                        {clip ? 'Clip' : 'Snapshot'}
                                                    </span>
                                                    <strong>{fmtStoreTime(it.created_at, tz, { date: false })}</strong>
                                                </span>
                                            </div>
                                            <div className="ops-cap-meta">
                                                <div className="ops-cap-row">
                                                    <strong>{sourceLabel(it.source)}</strong>
                                                    <span className="num ops-muted">{formatBytes(it.bytes)}</span>
                                                </div>
                                                <ExpiryBadge expiresAt={it.expires_at} tz={tz} />
                                            </div>
                                        </article>
                                    );
                                })}
                            </div>
                        </div>
                    ))}
                </section>
            ))}
        </div>
    );
}
