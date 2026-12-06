/**
 * OmniTrack AI — Live feeds (detection & live surveillance)
 * ────────────────────────────────────────────
 * • Camera wall: one module per feed (name, LED status, live screen, people / tracks / fps).
 * • Add any source: RTSP URL, local file, uploaded clip, webcam index.
 * • Per-camera recording (start/stop), collapse / maximize / stop per feed.
 * • Focus view: one feed full-screen with its live zone KPIs (Esc closes).
 */

import React, { useEffect, useMemo, useRef, useState } from 'react';
import { useMjpegImgRef } from '../lib/mjpeg';
import { createPortal } from 'react-dom';
import {
    Plus, Upload, Circle, Square, RefreshCw, Focus, X, Flame, Cctv, Maximize2, Minimize2,
    ChevronDown, ChevronUp, Activity, MonitorPlay,
} from 'lucide-react';
import {
    detectionAPI, pipelineAPI, footageAPI, modelAPI, zonesAPI, liveStreamUrl, camerasAPI,
} from '../services/api';
import useLivePoll from '../hooks/useLivePoll';
import useWebSocket from '../hooks/useWebSocket';
import CameraFrame, { OsdClock } from '../components/ops/CameraFrame';
import ModuleHead from '../components/ops/ModuleHead';
import { Gauge, Metric } from '../components/ui';
import withViewTransition, { prefersReducedMotion } from '../lib/viewTransition';

const title = (value) => String(value || 'unknown').replace(/[_-]/g, ' ').replace(/\b\w/g, (m) => m.toUpperCase());
const filename = (value) => String(value || '').split(/[\\/]/).pop();
const pad2 = (id) => String(id).padStart(2, '0');
const numOrNull = (v) => (v == null || !Number.isFinite(Number(v)) ? null : Number(v));

// Per-feed specialist models (backend `specialists` param). Labels are what operators see.
const SPECIALISTS = [
    { key: 'fire', label: 'Fire & smoke watch' },
    { key: 'product', label: 'Product detection' },
    { key: 'emotion', label: 'Emotion & demographics' },
];

/** A hardware key that toggles a setting; its LED lights when on. */
function KeyToggle({ on, onChange, children }) {
    return (
        <button type="button" className="chip ops-key" aria-pressed={on} onClick={() => onChange(!on)}>
            <span className={`ops-key-led${on ? ' is-on' : ''}`} aria-hidden />
            {children}
        </button>
    );
}

/** Feed status: LED + text. */
function FeedState({ state }) {
    const map = {
        live: ['pill-danger', 'REC'],
        ended: ['pill-neutral', 'Ended'],
        offline: ['pill-warn', 'Offline'],
        standby: ['pill-neutral', 'Standby'],
    };
    const [cls, label] = map[state] || map.standby;
    return <span className={`pill ${cls} ops-feed-state`}>{label}</span>;
}

/** One camera on the wall: header (name, area, status, window keys), the screen, a stats footer. */
function CameraModule({
    id, camera, zone, stats, live, recording, models,
    minimized, maximized, onMinimize, onMaximize, onStop, onFocus, onRecord,
}) {
    const finished = Boolean(stats.finished);
    const connected = stats.connected !== false;
    const state = finished ? 'ended' : connected ? 'live' : 'offline';
    const name = camera?.name || `Camera ${id}`;
    const fps = numOrNull(stats.fps ?? stats.fps_actual);
    const people = numOrNull(live.person_count);
    const tracks = numOrNull(live.active_tracks);
    const modelNames = (models?.paths || []).map(filename).filter(Boolean).join(' + ') || filename(models?.label);
    const icon = { size: 15, strokeWidth: 1.8, 'aria-hidden': true };

    return (
        <article
            className={`panel ops-cammod is-${state}${minimized ? ' is-minimized' : ''}${maximized ? ' is-maximized' : ''}`}
            style={{ viewTransitionName: `feed-${id}` }}
            aria-label={`${name}, ${state === 'live' ? 'live' : state}`}
        >
            <header className="module-head ops-cammod-head">
                <Cctv size={18} strokeWidth={1.8} aria-hidden />
                <h3 className="panel-title" title={name}>{name}</h3>
                <span className="ops-tag">Cam {pad2(id)}</span>
                {zone ? <span className="ops-tag ops-cammod-zone">{title(zone)}</span> : null}
                <FeedState state={state} />
                <span className="ops-cammod-keys">
                    <button type="button" className="btn btn-secondary btn-xs btn-icon" onClick={onMinimize}
                        title={minimized ? 'Restore feed' : 'Collapse feed'} aria-label={minimized ? 'Restore feed' : 'Minimize feed'}>
                        {minimized ? <ChevronDown {...icon} /> : <ChevronUp {...icon} />}
                    </button>
                    {!minimized ? (
                        <button type="button" className="btn btn-secondary btn-xs btn-icon" onClick={onMaximize} aria-pressed={maximized}
                            title={maximized ? 'Restore feed size' : 'Maximize feed'} aria-label={maximized ? 'Restore feed size' : 'Maximize feed'}>
                            {maximized ? <Minimize2 {...icon} /> : <Maximize2 {...icon} />}
                        </button>
                    ) : null}
                    <button type="button" className="btn btn-secondary btn-xs btn-icon ops-key-stop" onClick={onStop} title="Stop feed" aria-label="Stop feed">
                        <X {...icon} />
                    </button>
                </span>
            </header>

            {!minimized ? (
                <>
                    <CameraFrame camera={camera || { id }} live={state === 'live'} osd={false} fit="contain" className="ops-cammod-screen">
                        <span className="ops-screen-osd">
                            <span className="ops-screen-osd-l">
                                <span className={`live-dot ${state === 'live' ? 'is-live' : ''}`} aria-hidden />
                                <strong>{state === 'live' ? 'Live' : state === 'ended' ? 'Last frame' : 'No signal'}</strong>
                                {recording ? <span className="ops-screen-rec">Saving to disk</span> : null}
                            </span>
                            {state === 'live' ? <span className="ops-screen-osd-r"><OsdClock /></span> : null}
                        </span>
                    </CameraFrame>
                    <footer className="ops-cammod-foot">
                        <dl className="ops-cammod-stats">
                            <div><dt>People</dt><dd className={people == null ? 'is-empty' : ''}>{people ?? '—'}</dd></div>
                            <div><dt>Tracks</dt><dd className={tracks == null ? 'is-empty' : ''}>{tracks ?? '—'}</dd></div>
                            <div><dt>FPS</dt><dd className={fps == null ? 'is-empty' : ''}>{fps != null ? fps.toFixed(1) : '—'}</dd></div>
                            <div className="ops-cammod-model"><dt>Detector</dt><dd title={modelNames || undefined}>{modelNames || '—'}</dd></div>
                        </dl>
                        <span className="ops-cammod-actions">
                            <button type="button" className="btn btn-secondary btn-xs" onClick={onFocus} title="Full-screen view with live zone figures">
                                <Focus size={14} strokeWidth={1.75} aria-hidden /> Focus
                            </button>
                            <button
                                type="button"
                                className={`btn btn-secondary btn-xs ops-key-rec${recording ? ' is-on' : ''}`}
                                onClick={onRecord}
                                aria-pressed={recording}
                            >
                                {recording ? <Square size={13} strokeWidth={1.75} aria-hidden /> : <Circle size={13} strokeWidth={1.75} aria-hidden />}
                                {recording ? 'Stop' : 'Record'}
                            </button>
                        </span>
                    </footer>
                </>
            ) : (
                <div className="ops-cammod-mini osd-strip">
                    <span>People <strong>{people ?? '—'}</strong></span>
                    <span>Tracks <strong>{tracks ?? '—'}</strong></span>
                    <span>FPS <strong>{fps != null ? fps.toFixed(1) : '—'}</strong></span>
                </div>
            )}
        </article>
    );
}

/** A configured camera with no feed running: its latest frame, on standby. */
function StandbyModule({ camera }) {
    const name = camera.name || `Camera ${camera.id}`;
    return (
        <article className="panel ops-cammod is-standby" aria-label={`${name}, standby`}>
            <header className="module-head ops-cammod-head">
                <Cctv size={18} strokeWidth={1.8} aria-hidden />
                <h3 className="panel-title" title={name}>{name}</h3>
                <span className="ops-tag">Cam {pad2(camera.id)}</span>
                <FeedState state="standby" />
            </header>
            <CameraFrame camera={camera} live={false} osd={false} fit="contain" className="ops-cammod-screen">
                <span className="ops-screen-osd">
                    <span className="ops-screen-osd-l"><span className="live-dot" aria-hidden /><strong>Last frame</strong></span>
                </span>
            </CameraFrame>
            {camera.location ? <footer className="ops-cammod-foot ops-cammod-foot--note">{camera.location}</footer> : null}
        </article>
    );
}

export default function DetectionPage() {
    const [form, setForm] = useState({
        cameraId: '1',
        streamType: 'file',
        source: '',
        zone: 'entrance',
        fps: '30',
        enableReid: true,
        loop: false,
        // Extra models for this feed only. Off by default: a feed only raises fire alerts
        // when fire watch is on for it.
        fire: false,
        product: false,
        emotion: false,
        tracker: 'bytetrack',
    });
    const [focusFeed, setFocusFeed] = useState(null);
    const [minimizedFeeds, setMinimizedFeeds] = useState(() => new Set());
    const [maximizedFeed, setMaximizedFeed] = useState(null);
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState(null);
    const [notice, setNotice] = useState(null);

    const { data: pipeState, refresh: refreshPipeline } = useLivePoll(
        () => pipelineAPI.status(), { intervalMs: 3000 }
    );
    const { data: detStatus, refresh: refreshDet } = useLivePoll(
        () => detectionAPI.status(), { intervalMs: 2000 }
    );
    const { data: recStatus, refresh: refreshRec } = useLivePoll(
        () => detectionAPI.recordingStatus(), { intervalMs: 5000 }
    );
    const { data: footage, refresh: refreshFootage } = useLivePoll(
        () => footageAPI.list(), { intervalMs: 10000 }
    );
    // Configured cameras: names for the wall, and standby frames (latest snapshot) while no feed runs.
    const { data: cameraList, refresh: refreshCameras } = useLivePoll(() => camerasAPI.list(), { intervalMs: 30000 });
    // One person detector for every feed, chosen from evaluation (backend settings).
    const { data: currentModel } = useLivePoll(
        () => modelAPI.current(), { intervalMs: 60000 }
    );
    const personModel = currentModel
        ? `${currentModel.default_model} @${currentModel.imgsz} (${currentModel.device})`
        : '—';

    // The server analyses at most `target_fps` frames per second per feed: show that as the FPS cap
    // (a higher number in the form would be clamped anyway) until the operator types their own.
    const fpsTouched = useRef(false);
    const serverFps = numOrNull(pipeState?.processing?.target_fps);
    useEffect(() => {
        if (!serverFps || fpsTouched.current) return;
        setForm((f) => (f.fps === String(serverFps) ? f : { ...f, fps: String(serverFps) }));
    }, [serverFps]);

    // Per-camera detection counters via WebSocket
    const [cameraLive, setCameraLive] = useState({});
    useWebSocket('/ws/live', {
        onType: {
            detection_update: (d) => setCameraLive((prev) => ({
                ...prev,
                [d.camera_id]: {
                    person_count: d.person_count,
                    active_tracks: d.active_tracks,
                    ts: Date.now(),
                },
            })),
        },
    });

    const activeCameras = useMemo(() => {
        const ids = detStatus?.active_cameras;
        if (Array.isArray(ids)) return ids.map(Number);
        if (pipeState?.cameras?.zones) return Object.keys(pipeState.cameras.zones).map(Number);
        return [];
    }, [detStatus, pipeState]);

    const cams = Array.isArray(cameraList) ? cameraList : [];
    const camById = (id) => cams.find((c) => String(c.id) === String(id));
    const cameraStats = detStatus?.camera_stats || {};
    const cameraZones = pipeState?.cameras?.zones || {};
    const cameraModels = pipeState?.cameras?.models || {};
    const processingStatus = pipeState?.processing || {};
    const frameCounts = processingStatus.frame_counts || {};
    const totalFramesProcessed = Object.values(frameCounts).reduce((sum, value) => sum + Number(value || 0), 0);
    const trackerLabel = pipeState?.ai_modules?.tracker
        ? title(pipeState.ai_modules.tracker)
        : '—';
    const recordingIds = new Set(
        (recStatus?.recording_cameras || recStatus?.recording || []).map(Number)
    );
    const activeModelSummary = Object.entries(cameraModels)
        .map(([cameraId, info]) => {
            const names = (info?.paths || []).map(filename).filter(Boolean);
            return `Feed ${cameraId}: ${names.join(' + ') || filename(info?.label) || 'person detector'}`;
        })
        .join(' | ');
    const statOf = (id) => cameraStats[id] || cameraStats[String(id)] || {};
    const liveCount = activeCameras.filter((id) => { const s = statOf(id); return s.connected !== false && !s.finished; }).length;
    const endedCount = activeCameras.filter((id) => statOf(id).finished).length;
    const maxFeeds = numOrNull(pipeState?.cameras?.max);

    const toggleMinimizedFeed = (id) => withViewTransition(() => {
        setMinimizedFeeds((prev) => {
            const next = new Set(prev);
            if (next.has(id)) next.delete(id);
            else next.add(id);
            return next;
        });
        if (maximizedFeed === id) setMaximizedFeed(null);
    });

    const toggleMaximizedFeed = (id) => withViewTransition(() => {
        setMaximizedFeed((current) => (current === id ? null : id));
        setMinimizedFeeds((prev) => {
            if (!prev.has(id)) return prev;
            const next = new Set(prev);
            next.delete(id);
            return next;
        });
    });

    // A maximised feed moves to the top of the wall; bring it into view. Esc restores it.
    const gridRef = useRef(null);
    useEffect(() => {
        if (maximizedFeed == null) return undefined;
        gridRef.current?.scrollIntoView({ block: 'start', behavior: prefersReducedMotion() ? 'auto' : 'smooth' });
        const onKey = (e) => {
            if (e.key === 'Escape' && focusFeed == null) withViewTransition(() => setMaximizedFeed(null));
        };
        window.addEventListener('keydown', onKey);
        return () => window.removeEventListener('keydown', onKey);
    }, [maximizedFeed, focusFeed]);

    const addCamera = async (e) => {
        e.preventDefault();
        setBusy(true); setError(null); setNotice(null);
        try {
            const { cameraId, streamType, source, zone, fps, enableReid, loop } = form;
            if (!source?.toString().trim()) throw new Error('Pick a video source before adding the feed.');
            const specialists = SPECIALISTS.filter((s) => form[s.key]).map((s) => s.key);
            const res = await detectionAPI.start(Number(cameraId), {
                source,
                stream_type: streamType,
                zone: zone || 'default',
                fps: Number(fps) || 30,
                skip_frames: 1,
                model_mode: 'auto',
                enable_reid: enableReid,
                tracker: form.tracker,
                // Only sent for uploaded clips; live sources never loop.
                ...(streamType === 'file' ? { loop } : {}),
                specialists,
            });
            const usedModel = res?.data?.model || currentModel?.default_model || 'person detector';
            const extras = specialists.length
                ? SPECIALISTS.filter((s) => specialists.includes(s.key)).map((s) => s.label.toLowerCase()).join(', ')
                : 'no extra models';
            setNotice(
                `Camera ${cameraId} added · ${usedModel} · ${form.tracker === 'botsort' ? 'BoT-SORT' : 'ByteTrack'} · Re-ID ${enableReid ? 'on' : 'off'} · ${extras}.`
            );
            // The camera is registered when its feed starts: show its name on the wall at once.
            await Promise.all([refreshPipeline(), refreshDet(), refreshCameras()]);
        } catch (e) {
            setError(e?.response?.data?.detail || e.message);
        } finally { setBusy(false); }
    };

    const stopCamera = async (id) => {
        setBusy(true); setError(null);
        try {
            await detectionAPI.stop(id);
            await Promise.all([refreshPipeline(), refreshDet()]);
        } catch (e) {
            setError(e?.response?.data?.detail || e.message);
        } finally { setBusy(false); }
    };

    const toggleRecord = async (id) => {
        try {
            if (recordingIds.has(id)) await detectionAPI.recordingStop(id);
            else await detectionAPI.recordingStart(id);
            await refreshRec();
        } catch (e) {
            setError(e?.response?.data?.detail || e.message);
        }
    };

    const uploadClip = async (fileList) => {
        if (!fileList || fileList.length === 0) return;
        setBusy(true); setError(null);
        try {
            await footageAPI.upload(fileList[0], Number(form.cameraId) || 1);
            setNotice('Clip uploaded. Pick it from the dropdown below.');
            await refreshFootage();
        } catch (e) {
            setError(e?.response?.data?.detail || e.message);
        } finally { setBusy(false); }
    };

    // The pipeline stays up after the last feed is stopped; with no feed it is idle, not live.
    const running = pipeState?.state === 'running' && activeCameras.length > 0;
    const idleLabel = pipeState?.state === 'running' ? 'Idle' : title(pipeState?.state || 'Idle');
    const ic = { size: 16, strokeWidth: 1.75, 'aria-hidden': true };
    const standby = activeCameras.length === 0 && cams.length > 0;

    return (
        <div className="page-scroll ops-det">
            <header className="page-header">
                <div>
                    <h1 className="page-title">Live feeds</h1>
                    <div className="osd-strip ops-head-osd" aria-label="Session status">
                        <span>
                            <span className={`live-dot ${running ? 'is-live' : pipeState ? 'is-warn' : ''}`} aria-hidden />
                            <strong>{pipeState ? (running ? 'Live' : idleLabel) : 'Connecting'}</strong>
                        </span>
                        <span>Feeds <strong>{activeCameras.length}</strong></span>
                        <span>Rec <strong>{recordingIds.size}</strong></span>
                        <span>Detector <strong>{personModel}</strong></span>
                    </div>
                </div>
            </header>

            {error && <div className="alert-banner danger" role="alert">{error}</div>}
            {notice && <div className="alert-banner info">{notice}</div>}

            <section className="ops-det-wall" aria-label="Active feeds">
                <div className="ops-wall-head">
                    <div className="module-head">
                        <MonitorPlay size={18} strokeWidth={1.8} aria-hidden />
                        <h2 className="section-title">{standby ? 'Cameras on standby' : 'Camera wall'}</h2>
                    </div>
                    <span className="osd-strip ops-wall-osd">
                        {standby ? (
                            <span>Cameras <strong>{cams.length}</strong></span>
                        ) : activeCameras.length ? (
                            <>
                                <span><span className={`live-dot ${liveCount ? 'is-live' : ''}`} aria-hidden />Live <strong>{liveCount}</strong></span>
                                {endedCount ? <span>Ended <strong>{endedCount}</strong></span> : null}
                                <span>Tracker <strong>{trackerLabel}</strong></span>
                            </>
                        ) : null}
                    </span>
                </div>
                {activeCameras.length === 0 ? (
                    standby ? (
                        <>
                            <p className="ops-note ops-muted">No feed is being analysed. These are the latest frames from your cameras; add a feed below to go live.</p>
                            <div className="ops-wall ops-wall--standby">
                                {cams.map((cam) => <StandbyModule key={cam.id} camera={cam} />)}
                            </div>
                        </>
                    ) : (
                        <div className="panel ops-wall-empty">
                            <div className="empty-state ops-det-empty">
                                <span className="empty-state-title">{cameraList ? 'No active feeds' : 'Reading the camera wall'}</span>
                                <span>{cameraList ? 'Upload a clip or enter a stream below, then add it as a feed.' : 'Loading cameras and feeds.'}</span>
                            </div>
                        </div>
                    )
                ) : (
                    <div ref={gridRef} className={`ops-wall ops-det-grid${maximizedFeed ? ' has-maximized-feed' : ''}`}>
                        {activeCameras.map((id) => (
                            <CameraModule
                                key={id}
                                id={id}
                                camera={camById(id)}
                                zone={cameraZones[id] || cameraZones[String(id)]}
                                stats={statOf(id)}
                                live={cameraLive[id] || cameraLive[String(id)] || {}}
                                recording={recordingIds.has(id)}
                                models={cameraModels[id] || cameraModels[String(id)]}
                                minimized={minimizedFeeds.has(id)}
                                maximized={maximizedFeed === id}
                                onMinimize={() => toggleMinimizedFeed(id)}
                                onMaximize={() => toggleMaximizedFeed(id)}
                                onStop={() => stopCamera(id)}
                                onFocus={() => setFocusFeed(id)}
                                onRecord={() => toggleRecord(id)}
                            />
                        ))}
                    </div>
                )}
            </section>

            <div className="ops-split ops-det-lower">
                <section className="panel ops-panel" aria-labelledby="det-add">
                    <ModuleHead icon={Plus} id="det-add" title="Add a feed" sub="Run an uploaded clip as a virtual camera, or connect a live source.">
                        <label className="btn btn-secondary btn-sm ops-upload-btn">
                            <Upload {...ic} />
                            <span>Upload video</span>
                            <input
                                type="file" accept="video/*" hidden
                                onChange={(e) => uploadClip(e.target.files)}
                            />
                        </label>
                    </ModuleHead>
                    <div className="panel-body">
                        <form onSubmit={addCamera} className="ops-form">
                            <div className="ops-form-grid">
                                <div className="form-group">
                                    <label className="form-label" htmlFor="det-slot">Feed slot</label>
                                    <input
                                        id="det-slot"
                                        className="form-input"
                                        type="number" min={1}
                                        value={form.cameraId}
                                        onChange={(e) => setForm({ ...form, cameraId: e.target.value })}
                                        required
                                    />
                                </div>
                                <div className="form-group">
                                    <label className="form-label" htmlFor="det-zone">Area label</label>
                                    <input
                                        id="det-zone"
                                        className="form-input"
                                        value={form.zone}
                                        onChange={(e) => setForm({ ...form, zone: e.target.value })}
                                        placeholder="entrance, aisle, checkout"
                                    />
                                </div>
                                <div className="form-group">
                                    <label className="form-label" htmlFor="det-type">Input type</label>
                                    <select
                                        id="det-type"
                                        className="form-select"
                                        value={form.streamType}
                                        onChange={(e) => setForm({ ...form, streamType: e.target.value })}
                                    >
                                        <option value="file">Uploaded video (recommended)</option>
                                        <option value="rtsp">RTSP camera</option>
                                        <option value="webcam">USB webcam</option>
                                        <option value="http">HTTP(S) or MJPEG URL</option>
                                    </select>
                                </div>
                                <div className="form-group">
                                    <label className="form-label" htmlFor="det-fps">FPS cap</label>
                                    <input
                                        id="det-fps"
                                        className="form-input" type="number" min={1} max={60}
                                        value={form.fps}
                                        onChange={(e) => { fpsTouched.current = true; setForm({ ...form, fps: e.target.value }); }}
                                    />
                                </div>
                                <div className="form-group ops-form-span">
                                    <label className="form-label" htmlFor="det-source">Source</label>
                                    {form.streamType === 'file' ? (
                                        <select
                                            id="det-source"
                                            className="form-select"
                                            value={form.source}
                                            onChange={(e) => setForm({ ...form, source: e.target.value })}
                                        >
                                            <option value="">Select an uploaded video</option>
                                            {(footage || []).map((f) => (
                                                <option key={f.filename} value={`footage:${f.filename}`}>
                                                    {f.filename} · feed {f.camera_id ?? '—'}
                                                </option>
                                            ))}
                                        </select>
                                    ) : (
                                        <input
                                            id="det-source"
                                            className="form-input mono"
                                            value={form.source}
                                            onChange={(e) => setForm({ ...form, source: e.target.value })}
                                            placeholder={
                                                form.streamType === 'rtsp' ? 'rtsp://user:pass@192.168.1.10:554/stream' :
                                                    form.streamType === 'http' ? 'https://cam.example.com/mjpeg' :
                                                        '0'
                                            }
                                        />
                                    )}
                                </div>
                                <div className="form-group">
                                    <label className="form-label" htmlFor="det-tracker">Tracker</label>
                                    <select
                                        id="det-tracker"
                                        className="form-select"
                                        value={form.tracker}
                                        onChange={(e) => setForm({ ...form, tracker: e.target.value })}
                                    >
                                        <option value="bytetrack">ByteTrack (default, best on CCTV corridors)</option>
                                        <option value="botsort">BoT-SORT (slightly better in crowded aisles)</option>
                                    </select>
                                </div>
                                <fieldset className="ops-keys-field">
                                    <legend className="form-label">Feed options</legend>
                                    <div className="ops-keys">
                                        <KeyToggle on={form.enableReid} onChange={(v) => setForm({ ...form, enableReid: v })}>Re-ID on this feed</KeyToggle>
                                        {form.streamType === 'file' && (
                                            <KeyToggle on={form.loop} onChange={(v) => setForm({ ...form, loop: v })}>Loop video</KeyToggle>
                                        )}
                                    </div>
                                </fieldset>
                            </div>

                            <fieldset className="ops-keys-field" aria-describedby="det-specialists-hint">
                                <legend className="form-label">Extra models on this feed</legend>
                                <div className="ops-keys">
                                    {SPECIALISTS.map((s) => (
                                        <KeyToggle key={s.key} on={form[s.key]} onChange={(v) => setForm({ ...form, [s.key]: v })}>
                                            {s.label}
                                        </KeyToggle>
                                    ))}
                                </div>
                            </fieldset>

                            <div className="ops-form-foot">
                                <p className="form-hint" id="det-specialists-hint">
                                    Person detector <span className="mono">{personModel}</span> always runs. Extra models run
                                    only on feeds where they are on: a feed without fire watch never raises fire alerts.
                                </p>
                                <button type="submit" className="btn btn-primary" disabled={busy}>
                                    <Plus {...ic} /> Add feed
                                </button>
                            </div>
                        </form>
                    </div>
                </section>

                <section className="panel ops-panel" aria-labelledby="det-session">
                    <ModuleHead icon={Activity} id="det-session" title="Session" sub="This pipeline run">
                        <span className={`pill ${running ? 'pill-danger' : pipeState ? 'pill-warn' : 'pill-neutral'}`}>
                            {pipeState ? (running ? 'Running' : idleLabel) : 'Connecting'}
                        </span>
                    </ModuleHead>
                    <div className="panel-body ops-session">
                        <div className="ops-session-gauge">
                            <Gauge
                                label="Feeds in use"
                                value={pipeState ? activeCameras.length : null}
                                max={maxFeeds}
                                sub={maxFeeds
                                    ? `${liveCount} live${endedCount ? ` · ${endedCount} ended` : ''} · up to ${maxFeeds} at once`
                                    : 'Feed limit not reported'}
                            />
                        </div>
                        <ul className="ops-status-list">
                            <Row label="Frames processed" value={pipeState ? totalFramesProcessed.toLocaleString() : '—'} />
                            <Row label="People detections" value={processingStatus.total_detections_processed != null ? Number(processingStatus.total_detections_processed).toLocaleString() : '—'} />
                            <Row label="Cross-feed identities" value={pipeState?.ai_modules?.reid?.unique_identities ?? '—'} />
                            <Row label="Tracker" value={trackerLabel} />
                            <Row label="Detection weights" value={activeModelSummary || personModel} />
                            <Row label="Recording" value={recordingIds.size ? `${recordingIds.size} feed${recordingIds.size > 1 ? 's' : ''}` : 'Off'} />
                        </ul>
                    </div>
                </section>
            </div>

            {focusFeed != null && (
                <FocusView
                    cameraId={focusFeed}
                    cameraName={camById(focusFeed)?.name}
                    zoneLabel={cameraZones[focusFeed] || cameraZones[String(focusFeed)]}
                    stats={statOf(focusFeed)}
                    live={cameraLive[focusFeed] || cameraLive[String(focusFeed)] || {}}
                    isActive={activeCameras.includes(focusFeed)}
                    onClose={() => setFocusFeed(null)}
                />
            )}
        </div>
    );
}

const FOCUS_POLL_MS = 2000;
const STALE_MS = 10000;
const fmtNum = (v, digits = 0) => (v == null || !Number.isFinite(Number(v)) ? '—' : Number(v).toFixed(digits));
const fmtSecs = (v) => {
    if (v == null || !Number.isFinite(Number(v))) return '—';
    const s = Math.round(Number(v));
    return s >= 60 ? `${Math.floor(s / 60)}m ${s % 60}s` : `${s}s`;
};
// Crowd levels from analytics/definitions.py CROWD_LEVELS.
const LEVEL_TONE = { critical: 'danger', high: 'warn', moderate: 'info' };

/** Full-screen single-feed monitor: big live stream + live zone KPIs from /api/zones/live. */
function FocusView({ cameraId, cameraName, zoneLabel, stats, live, isActive, onClose }) {
    const [snap, setSnap] = useState(null);
    const [error, setError] = useState(null);
    const [streamKey, setStreamKey] = useState(() => Date.now());
    const [streamFailed, setStreamFailed] = useState(false);
    const dialogRef = useRef(null);
    const streamImgRef = useMjpegImgRef();   // frees the stream's connection when the view closes

    useEffect(() => {
        const onKey = (e) => { if (e.key === 'Escape') { e.stopPropagation(); onClose(); } };
        window.addEventListener('keydown', onKey);
        const prevOverflow = document.body.style.overflow;
        document.body.style.overflow = 'hidden';
        const opener = document.activeElement;
        dialogRef.current?.focus();
        return () => {
            window.removeEventListener('keydown', onKey);
            document.body.style.overflow = prevOverflow;
            if (opener && typeof opener.focus === 'function') opener.focus();
        };
    }, [onClose]);

    useEffect(() => {
        let alive = true;
        let timer = null;
        const tick = async () => {
            try {
                const res = await zonesAPI.live(cameraId);
                if (!alive) return;
                const cams = Array.isArray(res.data?.cameras) ? res.data.cameras : [];
                setSnap(cams.find((c) => String(c.camera_id) === String(cameraId)) || null);
                setError(null);
            } catch (e) {
                if (alive) setError(e?.response?.data?.detail || e.message || 'Could not load live zone data');
            }
            if (alive) timer = setTimeout(tick, FOCUS_POLL_MS);
        };
        tick();
        return () => { alive = false; clearTimeout(timer); };
    }, [cameraId]);

    const streamUrl = useMemo(() => {
        const u = liveStreamUrl(cameraId);
        return `${u}${u.includes('?') ? '&' : '?'}t=${streamKey}`;
    }, [cameraId, streamKey]);

    const snapTs = snap?.ts ? new Date(typeof snap.ts === 'number' && snap.ts < 1e12 ? snap.ts * 1000 : snap.ts).getTime() : null;
    const stale = snapTs != null && Number.isFinite(snapTs) && Date.now() - snapTs > STALE_MS;
    const zones = Array.isArray(snap?.zones) ? snap.zones : [];
    const lanes = Array.isArray(snap?.lanes) ? snap.lanes : [];
    const fire = snap?.fire || null;
    const fps = stats.fps ?? stats.fps_actual;
    const live_ = isActive && !streamFailed;

    const toNum = (v) => (v == null || !Number.isFinite(Number(v)) ? null : Number(v));

    return createPortal(
        <div className="ops-focus-backdrop" role="presentation">
            <div className="ops-focus" role="dialog" aria-modal="true" aria-label={`Camera ${cameraId} focus view`} tabIndex={-1} ref={dialogRef}>
                <header className="ops-focus-head">
                    <div className="module-head ops-focus-title">
                        <Cctv size={18} strokeWidth={1.8} aria-hidden />
                        <h2 className="panel-title">{cameraName || `Camera ${cameraId}`}</h2>
                        <span className="ops-tag">Cam {pad2(cameraId)}</span>
                        {zoneLabel ? <span className="ops-tag ops-hide-sm">{title(zoneLabel)}</span> : null}
                        <span className={`pill ${live_ ? 'pill-danger' : 'pill-neutral'}`}>{live_ ? 'REC' : isActive ? 'No signal' : 'Feed stopped'}</span>
                    </div>
                    <div className="ops-focus-actions">
                        {fps != null && <span className="osd-strip ops-hide-sm"><span>FPS <strong>{fmtNum(fps, 1)}</strong></span></span>}
                        <span className="osd ops-hide-sm">Esc to close</span>
                        <button type="button" className="btn btn-secondary btn-sm btn-icon" onClick={onClose} aria-label="Close focus view"><X size={16} strokeWidth={1.75} /></button>
                    </div>
                </header>

                <div className="ops-focus-body">
                    <div className="ops-focus-stage vf vf--on-media">
                        {streamFailed ? (
                            <div className="ops-focus-stream-error">
                                <p>The live stream is not available.</p>
                                <button type="button" className="btn btn-secondary btn-xs" onClick={() => { setStreamFailed(false); setStreamKey(Date.now()); }}>
                                    <RefreshCw size={14} strokeWidth={1.75} aria-hidden /> Retry
                                </button>
                            </div>
                        ) : (
                            <img ref={streamImgRef} src={streamUrl} alt={`Camera ${cameraId} live`} className="ops-focus-stream" onError={() => setStreamFailed(true)} />
                        )}
                        {live_ ? (
                            <span className="ops-screen-osd">
                                <span className="ops-screen-osd-l"><span className="live-dot is-live" aria-hidden /><strong>Live</strong></span>
                                <span className="ops-screen-osd-r"><OsdClock /></span>
                            </span>
                        ) : null}
                    </div>

                    <aside className="ops-focus-pane">
                        <div className="ops-focus-kpis">
                            <Metric size="sm" label="In view" value={toNum(snap?.occupancy ?? live.person_count)} />
                            <Metric size="sm" label="Active tracks" value={toNum(snap?.active_tracks ?? live.active_tracks)} />
                        </div>

                        {error && <div className="alert-banner danger">{error}</div>}
                        {stale && <div className="alert-banner warning">Zone data is stale (last update over {STALE_MS / 1000}s ago).</div>}
                        {snap?.status && snap.status !== 'ok' && (
                            <div className="alert-banner info">Zone analytics: {String(snap.status).replace(/_/g, ' ')}</div>
                        )}

                        {fire && (
                            <div className={`alert-banner ${fire.active ? 'danger' : 'success'}`}>
                                <Flame size={14} strokeWidth={1.75} aria-hidden />
                                <span>
                                    {fire.active
                                        ? `${fire.class_name || 'Fire or smoke'} detected · peak ${fmtNum((fire.peak_conf ?? 0) * 100)}%`
                                        : 'No fire or smoke detected'}
                                </span>
                            </div>
                        )}

                        <section className="ops-focus-section">
                            <h3 className="osd">Zones</h3>
                            {!snap && !error && <p className="ops-muted">Loading zones…</p>}
                            {snap && zones.length === 0 && <p className="ops-muted">No zones drawn for this camera. Add them in store setup.</p>}
                            {zones.map((z) => {
                                const tone = z.alert_open ? 'danger' : (LEVEL_TONE[String(z.level || '').toLowerCase()] || 'neutral');
                                // pct is occupancy / capacity as a fraction (may exceed 1 when over capacity).
                                const pct = z.pct != null && Number.isFinite(Number(z.pct)) ? Math.max(0, Math.min(100, Number(z.pct) * 100)) : null;
                                const meterTone = tone === 'danger' ? ' meter--danger' : tone === 'warn' ? ' meter--warn' : '';
                                return (
                                    <div key={z.id} className="ops-zone">
                                        <div className="ops-zone-head">
                                            <span className="ops-zone-name">{z.name || `Zone ${z.id}`}</span>
                                            <span className="ops-zone-type">{String(z.zone_type || '').replace(/_/g, ' ')}</span>
                                            {z.alert_open && <span className="pill pill-danger">Alert</span>}
                                        </div>
                                        <div className="ops-zone-count num">
                                            <span className="ops-zone-big">{fmtNum(z.count)}</span>
                                            {z.capacity ? <span className="ops-muted">/ {z.capacity}</span> : null}
                                            {z.level ? <span className="ops-zone-level">{z.level}{pct != null ? ` · ${Math.round(Number(z.pct) * 100)}%` : ''}</span> : null}
                                        </div>
                                        {pct != null && z.capacity ? (
                                            <div className={`meter${meterTone}`} style={{ '--value': `${pct}%` }}>
                                                <div className="meter-track"><div className="meter-fill" /></div>
                                            </div>
                                        ) : null}
                                        <dl className="ops-zone-stats">
                                            <div><dt>Visits</dt><dd>{fmtNum(z.visits)}</dd></div>
                                            <div><dt>Engaged</dt><dd>{fmtNum(z.engaged_visits)}</dd></div>
                                            <div><dt>Median dwell</dt><dd>{fmtSecs(z.median_dwell_s)}</dd></div>
                                            <div><dt>In / out</dt><dd>{fmtNum(z.entries)} / {fmtNum(z.exits)}</dd></div>
                                        </dl>
                                    </div>
                                );
                            })}
                        </section>

                        {lanes.length > 0 && (
                            <section className="ops-focus-section">
                                <h3 className="osd">Checkout lanes</h3>
                                {lanes.map((l) => (
                                    <div key={l.lane} className="ops-zone">
                                        <div className="ops-zone-head"><span className="ops-zone-name">Lane {l.lane}</span></div>
                                        <dl className="ops-zone-stats">
                                            <div><dt>Queue</dt><dd>{fmtNum(l.queue_length)}</dd></div>
                                            <div><dt>Median wait</dt><dd>{fmtSecs(l.median_wait_s)}</dd></div>
                                            <div><dt>Served</dt><dd>{fmtNum(l.served)}</dd></div>
                                            <div><dt>Abandoned</dt><dd>{fmtNum(l.abandoned)}</dd></div>
                                        </dl>
                                    </div>
                                ))}
                            </section>
                        )}
                    </aside>
                </div>
            </div>
        </div>,
        document.body,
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
