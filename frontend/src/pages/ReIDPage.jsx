/**
 * OmniTrack AI — Journeys (live Re-identification)
 *
 * Everything shown here comes from the Re-ID coordinator (/api/reid/*):
 * identities in memory and in the database, thresholds, the quality gate,
 * camera topology (transit-time gating) and expected arrivals (handoff).
 */

import React, { useCallback, useMemo, useState } from 'react';
import {
    Search, ArrowRight, Trash2, Plus, ScanSearch, Users, Eye, Route, Clock3, ShieldCheck,
    Network, ArrowLeftRight, Footprints,
} from 'lucide-react';
import api, { camerasAPI, evidenceAPI, reidAPI } from '../services/api';
import { ClipVideo } from '../components/alerts/EvidenceMedia';
import useLivePoll from '../hooks/useLivePoll';
import useWebSocket from '../hooks/useWebSocket';
import { Gauge } from '../components/ui';
import PersonThumb from '../components/ops/PersonThumb';
import ModuleHead from '../components/ops/ModuleHead';
import Readout from '../components/ops/Readout';

const fmtTime = (epoch) => (epoch ? new Date(epoch * 1000).toLocaleTimeString() : '—');
const fmtHm = (epoch) => (epoch ? new Date(epoch * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false }) : '—');
const fmtClock = (ms) => (ms == null ? '—' : new Date(ms).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false }));
const pct = (v) => (v === null || v === undefined ? '—' : `${Math.round(v * 100)}%`);
const cam = (id) => (id === null || id === undefined || id === '' ? '—' : String(id).padStart(2, '0'));
const fmtDur = (s) => {
    if (s == null || !Number.isFinite(Number(s))) return '—';
    const v = Math.round(Number(s));
    if (v < 60) return `${v} s`;
    const m = Math.floor(v / 60);
    return v % 60 ? `${m} min ${v % 60} s` : `${m} min`;
};
const errText = (err) => err?.response?.data?.detail
    ? (typeof err.response.data.detail === 'string' ? err.response.data.detail : JSON.stringify(err.response.data.detail))
    : err.message;
const GATE_LABEL = {
    too_small: 'Too small', edge: 'Cut by frame edge', aspect: 'Odd shape', low_conf: 'Low confidence',
    occluded: 'Occluded', blur: 'Blurred', dark: 'Too dark',
};

/** Similarity meter: 0..1 → width; no value → empty track with "—". */
function Confidence({ value, label = 'Similarity' }) {
    const has = value !== null && value !== undefined && Number(value) > 0;
    const v = has ? Math.max(0, Math.min(1, Number(value))) : 0;
    return (
        <div className="ops-conf" aria-label={`${label} ${has ? pct(v) : 'not available'}`}>
            <div className="meter-track"><div className="meter-fill" style={{ '--value': `${v * 100}%` }} /></div>
            <span className="ops-conf-value">{has ? pct(v) : '—'}</span>
        </div>
    );
}

function Empty({ title, children }) {
    return (
        <div className="empty-state ops-fill">
            <div className="empty-state-title">{title}</div>
            {children ? <p>{children}</p> : null}
        </div>
    );
}

/**
 * Journey across cameras: one lane per camera, a bar per leg placed on a shared time axis.
 * Legs still in view are lit; everything else stays quiet grey.
 */
/** Short clips of one person, one per camera they were seen on (recorded when the ID was assigned there). */
function PersonClips({ gid, camName }) {
    const { data } = useLivePoll(() => evidenceAPI.list({ person: gid, kind: 'clip', limit: 12 }), { intervalMs: 4000 });
    const clips = [...(data?.items || [])].sort((a, b) => String(a.created_at).localeCompare(String(b.created_at)));
    return (
        <section className="ops-clips" aria-label="Clips of this person">
            <h3 className="ops-similar-title">On video</h3>
            {clips.length === 0 ? (
                <p className="ops-muted ops-note">
                    {data ? 'No clip of this person yet. A clip is saved a few seconds after a camera assigns the ID.' : 'Looking for clips'}
                </p>
            ) : (
                <div className="ops-clip-grid">
                    {clips.map((c) => (
                        <figure key={c.id} className="ops-clip">
                            <div className="ops-clip-media"><ClipVideo id={c.id} loop /></div>
                            <figcaption>
                                <strong>{camName(c.camera_id)}</strong>
                                <span>{c.created_at ? new Date(c.created_at).toLocaleTimeString() : ''}</span>
                            </figcaption>
                        </figure>
                    ))}
                </div>
            )}
        </section>
    );
}

function JourneyTimeline({ legs, camName }) {
    const rows = legs
        .map((leg, i) => {
            const start = leg.timestamp ? new Date(leg.timestamp).getTime() : NaN;
            const dur = Number(leg.duration || leg.dwell_time || 0);
            return { i, leg, start, end: start + Math.max(0, dur) * 1000, dur };
        })
        .filter((r) => Number.isFinite(r.start));
    if (!rows.length) return null;
    const t0 = Math.min(...rows.map((r) => r.start));
    const t1 = Math.max(...rows.map((r) => r.end));
    const span = Math.max(1000, t1 - t0);
    const lanes = [];
    rows.forEach((r) => {
        const key = String(r.leg.camera_id ?? '—');
        let lane = lanes.find((l) => l.key === key);
        if (!lane) { lane = { key, id: r.leg.camera_id, rows: [] }; lanes.push(lane); }
        lane.rows.push(r);
    });
    const anyLive = rows.some((r) => r.leg.in_progress);
    const lastIdx = rows.reduce((best, r) => (r.end >= best.end ? r : best), rows[0]).i;
    return (
        <div className="ops-tl" role="img" aria-label={`Journey across ${lanes.length} camera${lanes.length === 1 ? '' : 's'} from ${fmtClock(t0)} to ${fmtClock(t1)}`}>
            {lanes.map((lane) => (
                <div key={lane.key} className="ops-tl-lane">
                    <span className="ops-tl-cam" title={camName(lane.id)}>
                        <span className="ops-tag">Cam {cam(lane.id)}</span>
                        <span className="ops-tl-cam-name">{camName(lane.id)}</span>
                    </span>
                    <span className="ops-tl-track">
                        {lane.rows.map((r) => {
                            const left = ((r.start - t0) / span) * 100;
                            const width = Math.max(1.5, (r.dur * 1000 / span) * 100);
                            const lit = anyLive ? r.leg.in_progress : r.i === lastIdx;
                            return (
                                <span
                                    key={r.i}
                                    className={`ops-tl-bar${lit ? ' is-lit' : ''}`}
                                    style={{ left: `${Math.min(left, 98.5)}%`, width: `${Math.min(width, 100 - Math.min(left, 98.5))}%` }}
                                    title={`${r.leg.zone || 'Camera'} · ${fmtDur(r.dur)} · from ${fmtClock(r.start)}${r.leg.in_progress ? ' · in view now' : ''}`}
                                >
                                    <span className="ops-tl-bar-label">{fmtDur(r.dur)}</span>
                                </span>
                            );
                        })}
                    </span>
                </div>
            ))}
            <div className="ops-tl-axis" aria-hidden>
                <span>{fmtClock(t0)}</span>
                <span>{fmtClock(t0 + span / 2)}</span>
                <span>{fmtClock(t0 + span)}</span>
            </div>
        </div>
    );
}

/** Horizontal bars, largest lit: crop-gate reject reasons. */
function ReasonBars({ entries }) {
    const max = Math.max(0, ...entries.map(([, v]) => v));
    return (
        <ul className="ops-hbars">
            {entries.map(([k, v]) => (
                <li key={k} className={`ops-hbar${v === max && max > 0 ? ' is-max' : ''}`}>
                    <span className="ops-hbar-label">{GATE_LABEL[k] || k.replace(/_/g, ' ')}</span>
                    <span className="ops-hbar-track"><span className="ops-hbar-fill" style={{ '--v': max ? v / max : 0 }} /></span>
                    <span className="ops-hbar-val">{v.toLocaleString()}</span>
                </li>
            ))}
        </ul>
    );
}

export default function ReIDPage() {
    const { data: status } = useLivePoll(() => api.get('/reid/status'), { intervalMs: 5000 });
    const { data: gallery } = useLivePoll(() => api.get('/reid/gallery', { params: { limit: 50 } }), { intervalMs: 8000 });
    const { data: active } = useLivePoll(() => reidAPI.active(), { intervalMs: 4000 });
    const { data: expected } = useLivePoll(() => api.get('/reid/expected'), { intervalMs: 5000 });
    const { data: topology, refresh: refreshTopology } = useLivePoll(() => api.get('/reid/topology'), { intervalMs: 30000 });
    const { data: cameraList } = useLivePoll(() => camerasAPI.list(), { intervalMs: 60000 });

    const [query, setQuery] = useState('');
    const [journey, setJourney] = useState(null);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState(null);
    const [similar, setSimilar] = useState(null);   // null = not searched; [] = searched, none found
    const [simLoading, setSimLoading] = useState(false);
    const [simError, setSimError] = useState(null);

    const [matches, setMatches] = useState([]);
    useWebSocket('/ws/live', {
        onType: {
            // The same handover can arrive twice (once per channel); keep one row per person and camera pair.
            reid_match: (d) => setMatches((prev) => {
                const same = (m) => m.global_id === d.global_id && m.current_camera === d.current_camera
                    && m.previous_camera === d.previous_camera;
                const now = Date.now();
                if (prev.some((m) => same(m) && now - m.ts < 5000)) return prev;
                return [{ ...d, ts: now }, ...prev].slice(0, 40);
            }),
        },
    });

    const lookup = useCallback(async (gid) => {
        const id = String(gid || '').trim();
        if (!id) return;
        setQuery(id);
        setLoading(true); setError(null); setJourney(null);
        setSimilar(null); setSimError(null);
        try {
            const res = await reidAPI.journey(id);
            setJourney(res.data);
        } catch (err) {
            setError(errText(err));
        } finally { setLoading(false); }
    }, []);

    const findSimilar = useCallback(async (gid) => {
        setSimLoading(true); setSimError(null);
        try {
            const res = await reidAPI.search({ global_id: gid, top_k: 8 });
            setSimilar(Array.isArray(res.data) ? res.data : []);
        } catch (err) {
            setSimError(errText(err));
        } finally { setSimLoading(false); }
    }, []);

    const cams = useMemo(() => (Array.isArray(cameraList) ? cameraList : []), [cameraList]);
    const camName = useCallback((id) => cams.find((c) => String(c.id) === String(id))?.name || `Camera ${cam(id)}`, [cams]);

    const st = status?.status === 'ok' ? status : null;
    const model = st?.model || {};
    const activeList = Array.isArray(active) ? active : [];
    const onCamera = new Set(activeList.map((p) => String(p.global_id)));
    const identities = gallery?.identities || [];
    const expectedList = expected?.expected || [];
    const gate = st?.quality_gate || {};
    const gateTotal = Object.values(gate).reduce((a, b) => a + Number(b || 0), 0);
    const gateRejects = Object.entries(gate).filter(([k]) => k !== 'ok').map(([k, v]) => [k, Number(v || 0)]).sort((a, b) => b[1] - a[1]);
    const journeyLegs = journey?.journey_data || [];
    const persisted = gallery?.persisted_identities;
    const storedValue = persisted ?? st?.total_identities ?? null;
    const camSet = new Set();
    let multiCam = 0;
    identities.forEach((p) => {
        const cs = (p.cameras || []).length ? p.cameras : [p.last_camera_id];
        cs.filter((c) => c != null).forEach((c) => camSet.add(String(c)));
        if (new Set(cs.filter((c) => c != null).map(String)).size > 1) multiCam += 1;
    });
    const camerasSeen = camSet.size;
    const selectedMeta = journey ? identities.find((p) => p.global_id === journey.global_id) : null;
    const journeyCams = [...new Set(journeyLegs.map((l) => l.camera_id).filter((c) => c != null).map(String))];

    return (
        <div className="page-scroll ops-reid">
            <header className="page-header">
                <div>
                    <h1 className="page-title">Journeys</h1>
                    <div className="osd-strip ops-head-osd" aria-label="Re-ID status">
                        <span>
                            <span className={`live-dot ${st ? 'is-ok' : status ? 'is-warn' : ''}`} aria-hidden />
                            <strong>{st ? 'Running' : status ? 'Not running' : 'Connecting'}</strong>
                        </span>
                        <span>Model <strong>{model.model || (model.status === 'not_loaded' ? 'Loads with first feed' : model.status ? model.status.replace(/_/g, ' ') : '—')}</strong></span>
                        {gallery?.model_version ? <span>Version <strong>{gallery.model_version}</strong></span> : null}
                        <span>Match ≥ <strong>{st?.t_match ?? '—'}</strong></span>
                        <span>Update ≥ <strong>{st?.t_update ?? '—'}</strong></span>
                    </div>
                </div>
            </header>

            <section className="ops-readout-row" aria-label="Re-ID summary">
                <Readout
                    icon={Users}
                    label={persisted != null ? 'Identities stored' : 'Identities in memory'}
                    value={storedValue}
                    sub={st ? `${st.total_identities ?? identities.length} in memory${camerasSeen ? ` · ${camerasSeen} cameras` : ''}` : 'People the matcher knows'}
                />
                <Readout icon={Eye} label="On camera now" value={Array.isArray(active) ? activeList.length : null} sub="Tracks in the last 10 s" />
                <Readout icon={ArrowLeftRight} label="On 2+ cameras" value={gallery ? multiCam : null} sub="Matched across feeds" />
                <Readout icon={Clock3} label="Expected arrivals" value={expected ? expectedList.length : null} sub="Due on a linked camera" />
            </section>

            <div className="ops-reid-main">
                <section className="panel ops-panel" aria-labelledby="reid-ids">
                    <ModuleHead icon={Users} id="reid-ids" title="Identities" sub="Most recent first. Select a person to trace their journey.">
                        <span className="ops-tag">{identities.length}</span>
                    </ModuleHead>
                    <div className="panel-body ops-col-body">
                        {identities.length === 0 ? (
                            <Empty title={gallery ? 'No identities yet' : 'Reading the gallery'}>
                                {gallery ? 'People appear here once a camera tracks them long enough to embed.' : 'Loading Re-ID identities.'}
                            </Empty>
                        ) : (
                            <ol className="ops-ids">
                                {identities.map((p) => {
                                    const cs = (p.cameras || []).length ? p.cameras : [p.last_camera_id];
                                    const here = onCamera.has(String(p.global_id));
                                    const selected = journey?.global_id === p.global_id;
                                    return (
                                        <li key={p.global_id}>
                                            <button
                                                type="button"
                                                className={`ops-id${selected ? ' is-selected' : ''}`}
                                                onClick={() => lookup(p.global_id)}
                                                aria-label={`Trace ${p.global_id}`}
                                                aria-pressed={selected}
                                            >
                                                <span className="ops-id-media">
                                                    <PersonThumb gid={p.global_id} size="card" />
                                                    {here ? <span className="ops-id-live"><span className="live-dot is-live" aria-hidden />On camera</span> : null}
                                                    {cs.filter((c) => c != null).length > 1 ? <span className="ops-id-multi" title="Seen on more than one camera"><ArrowLeftRight size={12} strokeWidth={2} aria-hidden />{cs.length}</span> : null}
                                                </span>
                                                <span className="ops-id-meta">
                                                    <span className="ops-id-gid mono">{p.global_id}</span>
                                                    <span className="ops-id-sub">Cam {cs.map(cam).join(' · ')}</span>
                                                    <span className="ops-id-sub" title={`Last seen ${fmtTime(p.last_seen)}`}>{p.views ?? 0} views · {fmtHm(p.last_seen)}{p.restored ? ' · restored' : ''}</span>
                                                </span>
                                            </button>
                                        </li>
                                    );
                                })}
                            </ol>
                        )}
                    </div>
                </section>

                <section className="panel ops-panel" aria-labelledby="reid-journey">
                    <ModuleHead icon={Route} id="reid-journey" title="Journey" sub="Where one person went, camera by camera." />
                    <div className="panel-body ops-col-body">
                        <form className="ops-inline-form" onSubmit={(e) => { e.preventDefault(); lookup(query); }}>
                            <label className="sr-only" htmlFor="reid-query">Global ID</label>
                            <input
                                id="reid-query"
                                className="form-input mono"
                                placeholder="PERSON-00001"
                                value={query}
                                onChange={(e) => setQuery(e.target.value)}
                            />
                            <button className="btn btn-secondary" disabled={loading || !query.trim()}>
                                <Search size={16} strokeWidth={1.75} /> {loading ? 'Searching…' : 'Look up'}
                            </button>
                        </form>

                        {error && <div className="alert-banner danger">{error}</div>}

                        {journey ? (
                            <div className="ops-journey">
                                <div className="ops-person-head">
                                    <PersonThumb gid={journey.global_id} size="lg" />
                                    <div className="ops-person-head-main">
                                        <div className="ops-person-id">
                                            <span className="mono">{journey.global_id}</span>
                                            {onCamera.has(String(journey.global_id))
                                                ? <span className="pill pill-danger">On camera</span>
                                                : <span className="pill pill-neutral">Not in view</span>}
                                        </div>
                                        <dl className="ops-facts">
                                            <div><dt>Time tracked</dt><dd>{fmtDur(journey.total_duration)}</dd></div>
                                            <div><dt>Cameras</dt><dd>{journeyCams.length || '—'}</dd></div>
                                            <div><dt>Zones</dt><dd>{journey.zones_visited ?? '—'}</dd></div>
                                            <div><dt>First seen</dt><dd>{selectedMeta ? fmtTime(selectedMeta.first_seen) : journey.entry_time ? new Date(journey.entry_time).toLocaleTimeString() : '—'}</dd></div>
                                        </dl>
                                        <button type="button" className="btn btn-secondary btn-sm" onClick={() => findSimilar(journey.global_id)} disabled={simLoading}>
                                            <ScanSearch size={14} strokeWidth={1.75} /> {simLoading ? 'Searching…' : 'Find similar people'}
                                        </button>
                                    </div>
                                </div>

                                {journeyLegs.length === 0 ? (
                                    <p className="ops-muted ops-note">No journey legs stored yet.</p>
                                ) : (
                                    <>
                                        <JourneyTimeline legs={journeyLegs} camName={camName} />
                                        <ol className="ops-legs">
                                            {journeyLegs.map((leg, i) => (
                                                <li key={i} className="ops-leg">
                                                    <span className="ops-leg-step mono">{String(i + 1).padStart(2, '0')}</span>
                                                    <span className="ops-leg-where">
                                                        <span className="ops-leg-zone">{camName(leg.camera_id)}</span>
                                                        <span className="ops-leg-cam">{leg.zone ? String(leg.zone).replace(/_/g, ' ') : 'No zone'}</span>
                                                    </span>
                                                    <span className="ops-leg-dur num">{fmtDur(leg.duration || leg.dwell_time || 0)}</span>
                                                    <span className="ops-leg-time">
                                                        {leg.in_progress
                                                            ? <span className="pill pill-danger">In view</span>
                                                            : (leg.timestamp ? new Date(leg.timestamp).toLocaleTimeString() : '')}
                                                    </span>
                                                </li>
                                            ))}
                                        </ol>
                                    </>
                                )}

                                <PersonClips key={journey.global_id} gid={journey.global_id} camName={camName} />

                                {simError && <div className="alert-banner danger">{simError}</div>}
                                {similar ? (
                                    <div className="ops-similar">
                                        <h3 className="ops-similar-title">
                                            {similar.length ? 'Looks similar: other IDs that may be the same person' : 'Nobody else looks similar enough to be this person.'}
                                        </h3>
                                        {similar.length ? (
                                            <ol className="ops-similar-list">
                                                {similar.map((m) => (
                                                    <li key={m.global_id}>
                                                        <button type="button" className="ops-similar-row" onClick={() => lookup(m.global_id)} aria-label={`Trace ${m.global_id}`}>
                                                            <PersonThumb gid={m.global_id} />
                                                            <span className="ops-rank-main">
                                                                <span className="rank-name mono">{m.global_id}</span>
                                                                <span className="rank-sub">Cam {cam(m.camera_id)} · {m.timestamp ? new Date(m.timestamp).toLocaleTimeString() : '—'}</span>
                                                            </span>
                                                            <Confidence value={m.confidence} />
                                                        </button>
                                                    </li>
                                                ))}
                                            </ol>
                                        ) : null}
                                    </div>
                                ) : null}
                            </div>
                        ) : !error ? (
                            <div className="empty-state ops-fill">
                                <div className="empty-state-title">No person selected</div>
                                <p>Pick someone from Identities or enter a global ID to see their path across cameras.</p>
                            </div>
                        ) : null}
                    </div>
                </section>
            </div>

            <div className="ops-split ops-split--even">
                <section className="panel ops-panel" aria-labelledby="reid-matches">
                    <ModuleHead icon={ArrowLeftRight} id="reid-matches" title="Camera transitions" sub="Streamed live when a known person appears on another camera.">
                        <span className="ops-tag">{matches.length}</span>
                    </ModuleHead>
                    <div className="panel-body ops-col-body">
                        {matches.length === 0 ? (
                            <Empty title="Waiting for cross-camera matches">Matches stream in while two or more feeds are running.</Empty>
                        ) : (
                            <ol className="ops-transitions ops-scroll">
                                {matches.map((m, i) => (
                                    <li key={`${m.ts}-${i}`} className="ops-transition">
                                        <button type="button" className="ops-transition-id" onClick={() => lookup(m.global_id)} aria-label={`Trace ${m.global_id}`}>
                                            <PersonThumb gid={m.global_id} />
                                            <span className="mono">{m.global_id}</span>
                                        </button>
                                        <span className="ops-transition-path">
                                            <span className="ops-tag">Cam {cam(m.previous_camera)}</span>
                                            <ArrowRight size={14} strokeWidth={1.75} aria-label="to" />
                                            <span className="ops-tag">Cam {cam(m.current_camera)}</span>
                                            {m.reason && m.reason !== 'match' ? <span className="ops-transition-reason">{m.reason}</span> : null}
                                        </span>
                                        <Confidence value={m.similarity} />
                                        <span className="ops-transition-time">{new Date(m.ts).toLocaleTimeString()}</span>
                                    </li>
                                ))}
                            </ol>
                        )}
                    </div>
                </section>

                <section className="panel ops-panel" aria-labelledby="reid-active">
                    <ModuleHead icon={Eye} id="reid-active" title="On camera now" sub="Live tracks and their similarity at assignment.">
                        <span className="ops-tag">{activeList.length}</span>
                    </ModuleHead>
                    <div className="panel-body ops-col-body">
                        {activeList.length === 0 ? (
                            <Empty title="Nobody on camera">Live tracks from the last 10 seconds show here.</Empty>
                        ) : (
                            <ul className="ops-active ops-scroll">
                                {activeList.map((p, i) => (
                                    <li key={`${p.global_id}-${p.camera_id}-${i}`}>
                                        <button type="button" className="ops-active-row" onClick={() => lookup(p.global_id)}>
                                            <PersonThumb gid={p.global_id} />
                                            <span className="ops-active-id">
                                                <span className="mono">{p.global_id}</span>
                                                <span className="ops-muted">{camName(p.camera_id)}</span>
                                            </span>
                                            {p.confidence
                                                ? <Confidence value={p.confidence} />
                                                : <span className="pill pill-accent ops-new">New</span>}
                                        </button>
                                    </li>
                                ))}
                            </ul>
                        )}
                    </div>
                </section>
            </div>

            <div className="ops-split ops-split--even">
                <section className="panel ops-panel" aria-labelledby="reid-expected">
                    <ModuleHead icon={Footprints} id="reid-expected" title="Expected arrivals" sub="People who left a camera and are due on a linked one.">
                        <span className="ops-tag">{expectedList.length}</span>
                    </ModuleHead>
                    <div className="panel-body ops-col-body">
                        {expectedList.length === 0 ? (
                            <Empty title={topology?.active_links?.length ? 'Nobody in transit' : 'No camera links yet'}>
                                {topology?.active_links?.length ? null : 'Add links in Camera topology below.'}
                            </Empty>
                        ) : (
                            <div className="table-scroll">
                                <table className="data-table">
                                    <thead>
                                        <tr><th>Global ID</th><th>Route</th><th className="num">Window</th></tr>
                                    </thead>
                                    <tbody>
                                        {expectedList.map((e, i) => (
                                            <tr key={`${e.global_id}-${i}`}>
                                                <td className="mono">{e.global_id}</td>
                                                <td>Cam {cam(e.from_camera)} → Cam {cam(e.to_camera)}</td>
                                                <td className="num">{fmtTime(e.earliest)}–{fmtTime(e.latest)}</td>
                                            </tr>
                                        ))}
                                    </tbody>
                                </table>
                            </div>
                        )}
                    </div>
                </section>

                <section className="panel ops-panel" aria-labelledby="reid-health">
                    <ModuleHead icon={ShieldCheck} id="reid-health" title="Matcher health" sub="Crop quality gate and coordinator counters." />
                    <div className="panel-body ops-col-body">
                        {!st ? (
                            <Empty title="Re-ID is not running">Counters appear once the pipeline starts.</Empty>
                        ) : (
                            <>
                                <div className="ops-gate">
                                    <div className="ops-gate-gauge">
                                        <Gauge
                                            label="Crops accepted"
                                            value={gateTotal ? Number(gate.ok || 0) : null}
                                            max={gateTotal || null}
                                            sub={gateTotal ? `${Math.round((Number(gate.ok || 0) / gateTotal) * 100)}% of crops checked` : 'No crops checked yet'}
                                        />
                                    </div>
                                    {gateRejects.length ? (
                                        <div className="ops-gate-reasons">
                                            <div className="form-label">Why crops were rejected</div>
                                            <ReasonBars entries={gateRejects} />
                                        </div>
                                    ) : null}
                                </div>
                                <ul className="ops-status-list">
                                    <Row label="Tracklets (pending)" value={`${st.tracklets} (${st.tracklets_pending})`} />
                                    <Row label="New identities" value={st.created} />
                                    <Row label="Matched existing" value={st.assigned_existing} />
                                    <Row label="Fused (overlap)" value={`${st.fused} · fusion ${st.fusion}`} />
                                    <Row label="Views added / rejected" value={`${st.views_added} / ${st.updates_rejected}`} />
                                    <Row label="Topology links" value={st.topology_links} />
                                    <Row label="Calibrated cameras" value={(st.calibrated_cameras || []).join(', ') || 'None'} />
                                </ul>
                            </>
                        )}
                    </div>
                </section>
            </div>

            <TopologyEditor topology={topology} onSaved={refreshTopology} />
        </div>
    );
}

function TopologyEditor({ topology, onSaved }) {
    const stored = topology?.links || [];
    const [draft, setDraft] = useState(null);
    const [form, setForm] = useState({ from: '', to: '', min_s: '0', max_s: '', overlapping: false, bidirectional: true });
    const [msg, setMsg] = useState(null);
    const [saving, setSaving] = useState(false);

    const links = draft ?? stored.map((l) => ({
        from: l.from, to: l.to,
        min_s: l.min_s, max_s: l.max_s, overlapping: !!l.overlapping, bidirectional: false,
    }));

    const add = (e) => {
        e.preventDefault();
        const from = Number(form.from); const to = Number(form.to);
        const minS = Number(form.min_s || 0);
        const maxS = Number(form.max_s || topology?.default_max_transit_s || 300);
        if (!from || !to || from === to) { setMsg({ kind: 'danger', text: 'Pick two different camera IDs.' }); return; }
        if (maxS < minS) { setMsg({ kind: 'danger', text: 'Max transit must be ≥ min transit.' }); return; }
        setDraft([...links, { from, to, min_s: minS, max_s: maxS, overlapping: form.overlapping, bidirectional: form.bidirectional }]);
        setMsg(null);
    };

    const save = async () => {
        setSaving(true); setMsg(null);
        try {
            const res = await api.put('/reid/topology', { links });
            setDraft(null);
            setMsg({ kind: 'success', text: `Saved. ${res.data.directed_links} directed links active.` });
            onSaved?.();
        } catch (err) {
            setMsg({ kind: 'danger', text: errText(err) });
        } finally { setSaving(false); }
    };

    return (
        <section className="panel ops-panel" aria-labelledby="reid-topology">
            <ModuleHead
                icon={Network}
                id="reid-topology"
                title="Camera topology"
                sub={`Allowed transit times between cameras. Without links, any pair is allowed within ${topology?.default_max_transit_s ?? 300} s.`}
            >
                {draft !== null ? <span className="pill pill-warn">Unsaved changes</span> : null}
            </ModuleHead>
            <div className="panel-body ops-topo">
                {links.length === 0 ? (
                    <p className="ops-muted ops-note">No links configured.</p>
                ) : (
                    <ul className="ops-links">
                        {links.map((l, i) => (
                            <li key={i} className="ops-link">
                                <span className="ops-transition-path">
                                    <span className="ops-tag">Cam {cam(l.from)}</span>
                                    <span aria-label={l.bidirectional ? 'both ways' : 'to'}>{l.bidirectional ? '↔' : '→'}</span>
                                    <span className="ops-tag">Cam {cam(l.to)}</span>
                                </span>
                                <span className="ops-link-meta num">{l.min_s}–{l.max_s} s</span>
                                <span className="ops-link-meta">{l.overlapping ? 'Overlapping views' : ''}</span>
                                <button
                                    type="button"
                                    className="btn btn-secondary btn-xs btn-icon"
                                    aria-label={`Remove link cam ${l.from} to cam ${l.to}`}
                                    onClick={() => setDraft(links.filter((_, j) => j !== i))}
                                >
                                    <Trash2 size={14} strokeWidth={1.75} />
                                </button>
                            </li>
                        ))}
                    </ul>
                )}

                <form onSubmit={add} className="ops-topo-form">
                    <div className="form-group">
                        <label className="form-label" htmlFor="topo-from">From cam</label>
                        <input id="topo-from" className="form-input" inputMode="numeric" value={form.from}
                            onChange={(e) => setForm({ ...form, from: e.target.value })} />
                    </div>
                    <div className="form-group">
                        <label className="form-label" htmlFor="topo-to">To cam</label>
                        <input id="topo-to" className="form-input" inputMode="numeric" value={form.to}
                            onChange={(e) => setForm({ ...form, to: e.target.value })} />
                    </div>
                    <div className="form-group">
                        <label className="form-label" htmlFor="topo-min">Min s</label>
                        <input id="topo-min" className="form-input" inputMode="numeric" value={form.min_s}
                            onChange={(e) => setForm({ ...form, min_s: e.target.value })} />
                    </div>
                    <div className="form-group">
                        <label className="form-label" htmlFor="topo-max">Max s</label>
                        <input id="topo-max" className="form-input" inputMode="numeric"
                            placeholder={String(topology?.default_max_transit_s ?? 300)} value={form.max_s}
                            onChange={(e) => setForm({ ...form, max_s: e.target.value })} />
                    </div>
                    <div className="ops-keys ops-topo-checks" role="group" aria-label="Link options">
                        <button type="button" className="chip ops-key" aria-pressed={form.overlapping}
                            onClick={() => setForm({ ...form, overlapping: !form.overlapping })}>
                            <span className={`ops-key-led${form.overlapping ? ' is-on' : ''}`} aria-hidden /> Overlapping
                        </button>
                        <button type="button" className="chip ops-key" aria-pressed={form.bidirectional}
                            onClick={() => setForm({ ...form, bidirectional: !form.bidirectional })}>
                            <span className={`ops-key-led${form.bidirectional ? ' is-on' : ''}`} aria-hidden /> Both ways
                        </button>
                    </div>
                    <div className="ops-topo-actions">
                        <button className="btn btn-secondary" type="submit"><Plus size={16} strokeWidth={1.75} /> Add link</button>
                        {draft !== null && (
                            <button className="btn btn-ghost" type="button" onClick={() => setDraft(null)}>Discard</button>
                        )}
                        <button className="btn btn-primary" type="button" disabled={saving || draft === null} onClick={save}>
                            {saving ? 'Saving…' : 'Save topology'}
                        </button>
                    </div>
                </form>
                {msg && <div className={`alert-banner ${msg.kind}`}>{msg.text}</div>}
            </div>
        </section>
    );
}

function Row({ label, value }) {
    return (
        <li className="ops-status-row">
            <span className="ops-status-label">{label}</span>
            <span className="ops-status-value" title={String(value)}>{String(value)}</span>
        </li>
    );
}
