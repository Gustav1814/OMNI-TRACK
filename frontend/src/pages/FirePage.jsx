/**
 * OmniTrack AI — Fire & smoke
 * Live per-camera state (/api/fire/status) and confirmed incidents
 * (/api/fire/alerts). An incident needs k-of-n confirming frames, so single
 * false positives never raise an alarm.
 */

import React, { useEffect, useMemo, useState } from 'react';
import {
    Check, Flame, Minus, TriangleAlert, Cctv, History, CalendarClock, Eye, Cpu, Siren,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import { camerasAPI, fireAPI } from '../services/api';
import useLivePoll from '../hooks/useLivePoll';
import CameraFrame, { OsdClock } from '../components/ops/CameraFrame';
import ModuleHead from '../components/ops/ModuleHead';
import Readout from '../components/ops/Readout';
import {
    AnalyticsHeader, DASH, Definitions, Seg, fmtDuration, fmtPct, fmtTime,
} from '../components/zones/analyticsUi';

const STATUS_PILL = { active: 'danger', cleared: 'success' };
const HOURS = [
    { value: 24, label: '24 h' },
    { value: 168, label: '7 days' },
    { value: 720, label: '30 days' },
];

/** One safety state, always with a text label next to the status light. */
function safetyState(status, error) {
    if (error && !status) {
        return { key: 'unknown', label: 'State unknown', detail: 'Fire detection could not be reached. Check that the backend is running.', Icon: Minus };
    }
    if (!status) return { key: 'unknown', label: 'Checking', detail: 'Reading the live fire state.', Icon: Minus };
    if (status.active) {
        const cams = (status.active_cameras || []).join(', ');
        return { key: 'alarm', label: 'Fire or smoke detected', detail: `Camera ${cams}. Check the feed now.`, Icon: Flame, role: 'alert' };
    }
    if (status.model_present === false) {
        return {
            key: 'disabled',
            label: 'Detection off',
            detail: 'The fire and smoke model is not installed. Add the weights and restart the backend to turn detection on.',
            Icon: TriangleAlert,
        };
    }
    const cams = status.cameras || [];
    if (cams.length === 0) {
        return { key: 'idle', label: 'Not monitoring', detail: 'No camera has fire watch on, so nothing is being watched for fire or smoke. Turn on fire watch when adding a feed.', Icon: Minus };
    }
    return { key: 'clear', label: 'All clear', detail: `${cams.length} camera${cams.length === 1 ? '' : 's'} watched live. No confirmed fire or smoke.`, Icon: Check };
}

function EmbedWrap({ children }) {
    return <div className="an-embed ops-fire">{children}</div>;
}

function PageWrap({ children }) {
    return <div className="an-page ops-fire">{children}</div>;
}

function Empty({ title, children }) {
    return (
        <div className="empty-state ops-fill">
            <div className="empty-state-title">{title}</div>
            {children ? <p>{children}</p> : null}
        </div>
    );
}

export default function FirePage({ embedded = false }) {
    const [hours, setHours] = useState(24);
    const { data: status, error } = useLivePoll(() => fireAPI.status(), { intervalMs: 3000 });
    const { data: alerts, refresh } = useLivePoll(() => fireAPI.alerts(hours), { intervalMs: 10000 });
    const { data: cameraList } = useLivePoll(() => camerasAPI.list(), { intervalMs: 60000 });
    useEffect(() => { refresh(); }, [hours, refresh]);

    const incidents = alerts?.incidents || [];
    const cams = status?.cameras || [];
    const active = status?.active;
    const state = safetyState(status, error);
    const { Icon } = state;
    const windowLabel = HOURS.find((h) => h.value === hours)?.label || `${hours} h`;

    const cameras = useMemo(() => (Array.isArray(cameraList) ? cameraList : []), [cameraList]);
    const camById = (id) => cameras.find((c) => String(c.id) === String(id));
    const camName = (id) => camById(id)?.name || `Camera ${id}`;
    const liveIds = cams.map((c) => c.camera_id);
    const frameId = (active ? status?.active_cameras?.[0] : null) ?? liveIds[0] ?? cameras[0]?.id;
    const frameCamera = frameId != null ? (camById(frameId) || { id: frameId, name: `Camera ${frameId}` }) : null;
    const frameWatched = frameCamera != null && liveIds.some((id) => String(id) === String(frameCamera.id));
    const frameAlarm = frameCamera != null && (status?.active_cameras || []).some((id) => String(id) === String(frameCamera.id));

    const windowSeg = <Seg value={hours} onChange={setHours} options={HOURS} label="Incident window" />;
    const Wrap = embedded ? EmbedWrap : PageWrap;

    return (
        <Wrap>
            {embedded ? (
                <div className="ops-embed-bar">
                    <div className="osd-strip ops-head-osd" aria-label="Fire watch status">
                        <span>
                            <span className={`live-dot ${state.key === 'alarm' ? 'is-bad' : state.key === 'clear' ? 'is-ok' : state.key === 'disabled' ? 'is-warn' : ''}`} aria-hidden />
                            <strong>{state.label}</strong>
                        </span>
                        <span>Watched <strong>{status ? cams.length : '—'}</strong>{cameras.length ? ` of ${cameras.length}` : ''}</span>
                        <span>Model <strong>{status ? (status.model_present ? 'Installed' : 'Missing') : '—'}</strong></span>
                    </div>
                    <div className="ops-embed-actions">{windowSeg}</div>
                </div>
            ) : (
                <AnalyticsHeader title="Fire and smoke" subtitle="Confirmed fire and smoke incidents from the fire detection model.">
                    {windowSeg}
                </AnalyticsHeader>
            )}

            <section className="ops-fire-top" aria-label="Fire watch">
                <div className="panel ops-fire-cam">
                    <div className="module-head ops-cammod-head">
                        <Cctv size={18} strokeWidth={1.8} aria-hidden />
                        <h2 className="panel-title" title={frameCamera?.name}>{frameCamera ? frameCamera.name : 'No camera yet'}</h2>
                        {frameCamera ? <span className="ops-tag">Cam {String(frameCamera.id).padStart(2, '0')}</span> : null}
                        <span className={`pill ${frameAlarm ? 'pill-danger' : frameWatched ? 'pill-success' : 'pill-neutral'}`}>
                            {frameAlarm ? 'Alarm' : frameWatched ? 'Fire watch on' : 'Not watched'}
                        </span>
                    </div>
                    {frameCamera ? (
                        <CameraFrame camera={frameCamera} live={frameWatched} osd={false} fit="contain" className="ops-cammod-screen ops-fire-screen">
                            <span className="ops-screen-osd">
                                <span className="ops-screen-osd-l">
                                    <span className={`live-dot ${frameWatched ? 'is-live' : ''}`} aria-hidden />
                                    <strong>{frameWatched ? 'Live' : 'Last frame'}</strong>
                                </span>
                                {frameWatched ? <span className="ops-screen-osd-r"><OsdClock /></span> : null}
                            </span>
                        </CameraFrame>
                    ) : (
                        <div className="ops-fire-noframe">
                            <Empty title="No camera yet">Add a camera with fire watch on to see it here.</Empty>
                        </div>
                    )}
                </div>

                <div className="ops-fire-side">
                    <div className={`panel ops-safety is-${state.key}`} role={state.role || 'status'} aria-live="polite">
                        <span className="ops-safety-lamp" aria-hidden><Icon size={20} strokeWidth={1.9} /></span>
                        <div className="ops-safety-text">
                            <span className="ops-safety-label">{state.label}</span>
                            <p className="ops-safety-detail">{state.detail}</p>
                            {active ? <Link to="/detection" className="btn btn-secondary btn-sm">Open live feeds</Link> : null}
                        </div>
                    </div>
                    <Readout
                        icon={Siren}
                        label="Incidents today"
                        value={status ? status.incidents_today ?? null : null}
                        sub="Confirmed since midnight, store time"
                        tone={status?.incidents_today ? 'danger' : undefined}
                    />
                    <Readout
                        icon={CalendarClock}
                        label={`Incidents, last ${windowLabel}`}
                        value={alerts ? incidents.length : null}
                        sub={alerts ? (incidents.length ? `Latest ${fmtTime(incidents[0].started_at, true)}` : 'Nothing confirmed in this window') : 'Loading'}
                    />
                    <Readout
                        icon={Eye}
                        label="Cameras on fire watch"
                        value={status ? cams.length : null}
                        unit={cameras.length ? `of ${cameras.length}` : undefined}
                        sub={status ? `${status.active_cameras?.length || 0} in alarm` : 'Reading the live state'}
                    />
                    <Readout
                        icon={Cpu}
                        label="Fire model"
                        value={null}
                        text={status ? (status.model_present ? 'Installed' : 'Missing') : null}
                        sub="Fire and smoke detector weights"
                        tone={status && status.model_present === false ? 'danger' : undefined}
                    />
                </div>
            </section>

            <div className="ops-fire-lower">
                <section className="panel ops-panel" aria-labelledby="fire-cams">
                    <ModuleHead icon={Cctv} id="fire-cams" title="Cameras" sub="Live fire state per watched camera: confirming frames out of the recent window.">
                        <span className="ops-tag">{cams.length}</span>
                    </ModuleHead>
                    <div className="panel-body ops-col-body">
                        {cams.length === 0 ? (
                            <Empty title="No camera on fire watch">
                                Turn on fire and smoke watch when you add a feed in Live feeds. Feeds without it never raise fire alerts.
                            </Empty>
                        ) : (
                            <ul className="ops-fire-rows">
                                {cams.map((c) => {
                                    const hits = Number(c.recent_hits ?? 0);
                                    const win = Number(c.window ?? 0);
                                    return (
                                        <li key={c.camera_id} className={`ops-fire-row${c.active ? ' is-alarm' : ''}`}>
                                            <span className={`pill ${c.active ? 'pill-danger' : 'pill-success'}`}>{c.active ? 'Alarm' : 'Clear'}</span>
                                            <span className="ops-fire-row-main">
                                                <strong>{camName(c.camera_id)}</strong>
                                                <span>
                                                    {hits} of last {win || DASH} frames
                                                    {c.active ? ` · ${c.class_name || 'fire'} · peak ${fmtPct(c.peak_conf)}` : ''}
                                                </span>
                                            </span>
                                            <span className={`ops-fire-meter${c.active ? ' is-alarm' : ''}`} aria-hidden>
                                                <span style={{ '--v': win ? Math.min(1, hits / win) : 0 }} />
                                            </span>
                                        </li>
                                    );
                                })}
                            </ul>
                        )}
                    </div>
                </section>

                <section className="panel ops-panel" aria-labelledby="fire-incidents">
                    <ModuleHead icon={History} id="fire-incidents" title="Incidents" sub={`${incidents.length} confirmed in the last ${windowLabel}`}>
                        <span className="ops-tag">{incidents.length}</span>
                    </ModuleHead>
                    <div className="panel-body ops-col-body">
                        {incidents.length === 0 ? (
                            <Empty title="No fire or smoke incidents">
                                Nothing has been confirmed in this window. An incident needs several confirming frames, so single detections never raise one.
                            </Empty>
                        ) : (
                            <div className="table-scroll">
                                <table className="data-table ops-fire-table">
                                    <thead>
                                        <tr>
                                            <th>Incident</th>
                                            <th className="num">Peak</th>
                                            <th className="num">Lasted</th>
                                            <th className="num">Frames</th>
                                            <th>Status</th>
                                        </tr>
                                    </thead>
                                    <tbody>
                                        {incidents.map((f) => (
                                            <tr key={f.id}>
                                                <td>
                                                    <div className="rank-name">{f.class_name ? f.class_name.charAt(0).toUpperCase() + f.class_name.slice(1) : 'Fire'} · {camName(f.camera_id)}</div>
                                                    <div className="rank-sub">{fmtTime(f.started_at, true)}</div>
                                                </td>
                                                <td className="num">{fmtPct(f.peak_conf)}</td>
                                                <td className="num">{f.status === 'active' && !f.duration_s ? 'Ongoing' : fmtDuration(f.duration_s)}</td>
                                                <td className="num">{f.hits ?? DASH}{f.retriggers ? ` · ${f.retriggers}× re-trig.` : ''}</td>
                                                <td><span className={`pill pill-${STATUS_PILL[f.status] || 'neutral'}`}>{f.status ? f.status.charAt(0).toUpperCase() + f.status.slice(1) : DASH}</span></td>
                                            </tr>
                                        ))}
                                    </tbody>
                                </table>
                            </div>
                        )}
                        <Definitions items={alerts?.definitions || status?.definitions} />
                    </div>
                </section>
            </div>
        </Wrap>
    );
}
