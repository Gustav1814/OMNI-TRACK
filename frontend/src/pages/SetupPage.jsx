import React, { useEffect, useRef, useState } from 'react';
import { useMjpegImgRef } from '../lib/mjpeg';
import { useLocation, useNavigate } from 'react-router-dom';
import {
    Activity, ArrowUpRight, Cctv, Cpu, Database, ExternalLink, Fingerprint, KeyRound, Layers, Plug, Radio, Ruler, Server, Shapes,
} from 'lucide-react';
import {
    camerasAPI, liveStreamUrl, modelAPI, pipelineAPI, systemAPI, zonesAPI,
} from '../services/api';
import useLivePoll from '../hooks/useLivePoll';
import useUserRole from '../hooks/useUserRole';
import PageHeader from '../components/PageHeader';
import { ModuleHead, ReadoutCell } from '../components/ui';
import ZoneEditor from '../components/zones/ZoneEditor';
import FloorCalibration from '../components/zones/FloorCalibration';

const mb = (bytes) => (bytes ? `${(bytes / 1048576).toFixed(1)} MB` : '—');
const statusPill = (s) => (s === 'healthy' || s === 'ok' || s === 'connected' ? 'pill-success' : s ? 'pill-warn' : 'pill-neutral');

const isStreaming = (pipeline, id) => {
    const st = pipeline?.cameras?.stats?.[String(id)];
    return Boolean(st && st.connected !== false && !st.finished);
};

const clock = (d) => (d ? d.toLocaleTimeString([], { hour12: false }) : '');

/** One real frame per camera: the live MJPEG while the pipeline runs it, else the authed snapshot. */
function CameraFrame({ camera, streaming }) {
    const [snap, setSnap] = useState({ url: null, at: null, error: null });
    const [liveFailed, setLiveFailed] = useState(false);
    const [now, setNow] = useState(() => new Date());
    const urlRef = useRef(null);
    const live = streaming && !liveFailed;

    useEffect(() => { setLiveFailed(false); }, [streaming]);

    useEffect(() => {
        if (!live) return undefined;
        const t = setInterval(() => setNow(new Date()), 1000);
        return () => clearInterval(t);
    }, [live]);

    useEffect(() => {
        if (live) return undefined;
        let cancelled = false;
        zonesAPI.snapshot(camera.id)
            .then((res) => {
                if (cancelled) return;
                const next = URL.createObjectURL(res.data);
                if (urlRef.current) URL.revokeObjectURL(urlRef.current);
                urlRef.current = next;
                setSnap({ url: next, at: new Date(), error: null });
            })
            .catch(() => { if (!cancelled) setSnap({ url: null, at: null, error: 'No frame available yet' }); });
        return () => { cancelled = true; };
    }, [camera.id, live]);

    useEffect(() => () => { if (urlRef.current) URL.revokeObjectURL(urlRef.current); }, []);
    const liveImgRef = useMjpegImgRef();   // frees the stream's connection when the card leaves the page

    const name = camera.name || `Camera ${camera.id}`;
    const res = camera.resolution_w && camera.resolution_h ? `${camera.resolution_w}×${camera.resolution_h}` : null;
    return (
        <figure className="adm-cam">
            <figcaption className="adm-cam-head">
                <span className="adm-cam-name" title={name}>{name}</span>
                <span className={`pill ${streaming ? 'pill-success' : camera.is_active ? 'pill-neutral' : 'pill-warn'}`}>
                    {streaming ? 'Streaming' : camera.is_active ? 'Idle' : 'Inactive'}
                </span>
            </figcaption>
            <div className="adm-frame vf vf--on-media">
                {live ? (
                    <img ref={liveImgRef} src={liveStreamUrl(camera.id)} alt={`Live view of ${name}`} onError={() => setLiveFailed(true)} />
                ) : snap.url ? (
                    <img src={snap.url} alt={`Last frame from ${name}`} />
                ) : (
                    <span className="adm-frame-msg">{snap.error || 'Loading a frame…'}</span>
                )}
                <div className="osd-strip" aria-hidden="true">
                    <span><i className={`live-dot ${live ? 'is-live' : ''}`} />{live ? 'Rec' : 'Snapshot'}</span>
                    <span>CAM {String(camera.id).padStart(2, '0')}</span>
                    <span>{live ? clock(now) : clock(snap.at)}</span>
                </div>
            </div>
            <dl className="adm-cam-meta">
                <div><dt>Zone</dt><dd>{camera.zone || '—'}</dd></div>
                <div><dt>Type</dt><dd>{camera.camera_type || 'general'}</dd></div>
                <div><dt>Resolution</dt><dd className="mono">{res || '—'}</dd></div>
            </dl>
        </figure>
    );
}

const TABS = [
    { id: 'cameras', path: '/setup', label: 'Cameras', icon: Cctv },
    { id: 'zones', path: '/setup/zones', label: 'Zones', icon: Shapes },
    { id: 'models', path: '/setup/models', label: 'Models', icon: Cpu },
    { id: 'integrations', path: '/setup/integrations', label: 'Integrations', icon: Plug },
    { id: 'users', path: '/setup/users', label: 'Access', icon: KeyRound },
];

function activeTabFromPath(pathname) {
    const clean = pathname.replace(/\/+$/, '') || '/setup';
    if (clean === '/setup/cameras') return 'cameras';
    return TABS.find((item) => item.path === clean)?.id || 'cameras';
}

const PIPELINE_PILL = { running: 'pill-success', starting: 'pill-warn', stopping: 'pill-warn', error: 'pill-danger' };

const capitalise = (s) => (s ? `${s.charAt(0).toUpperCase()}${s.slice(1)}` : s);

function Service({ icon: Icon, name, status, children }) {
    return (
        <div className="adm-service">
            <span className="ui-cell-icon"><Icon size={16} strokeWidth={1.8} aria-hidden /></span>
            <div className="adm-service-copy">
                <span className="adm-service-name">{name}</span>
                <span className="adm-service-detail">{children}</span>
            </div>
            {status !== undefined ? <span className={`pill ${statusPill(status)}`}>{status || 'unknown'}</span> : null}
        </div>
    );
}

export default function SetupPage() {
    const location = useLocation();
    const navigate = useNavigate();
    const { canAdmin, canOperate, role } = useUserRole();
    const activeTab = activeTabFromPath(location.pathname);

    const { data: cameras } = useLivePoll(() => camerasAPI.list(), { intervalMs: 15000 });
    const { data: pipeline } = useLivePoll(() => pipelineAPI.status(), { intervalMs: 10000 });
    const { data: models } = useLivePoll(() => modelAPI.list(), { intervalMs: 30000 });
    const { data: zones } = useLivePoll(() => zonesAPI.list(), { intervalMs: 30000 });
    const { data: health } = useLivePoll(
        () => systemAPI.health(),
        { intervalMs: 12000, enabled: activeTab === 'integrations' }
    );

    const cameraRows = Array.isArray(cameras) ? cameras : [];
    const modelRows = Array.isArray(models?.models) ? models.models : [];
    const zoneCount = Array.isArray(zones?.zones) ? zones.zones.length : null;
    const streamingCount = cameraRows.filter((c) => isStreaming(pipeline, c.id)).length;
    const loadedModels = modelRows.filter((m) => m.loaded).length;
    const pipelineState = pipeline?.state || null;
    const comps = health?.components || {};
    const plugins = comps.plugins?.loaded || [];
    const camsKnown = Array.isArray(cameras);

    return (
        <div className="adm-page">
            <PageHeader
                title="Cameras & Zones"
                subtitle="The feeds OmniTrack watches, the zones analytics run inside, and the models behind them."
            />

            <section className="ui-cells adm-status-row" style={{ '--cells': 5 }} aria-label="Setup status">
                <ReadoutCell
                    icon={Cctv}
                    label="Cameras"
                    value={camsKnown ? cameraRows.length : null}
                    sub={camsKnown ? (streamingCount > 0 ? `${streamingCount} streaming now` : 'None streaming') : 'Loading'}
                    tone="accent"
                />
                <ReadoutCell icon={Activity} label="Pipeline" sub={camsKnown && pipeline ? `${streamingCount} of ${cameraRows.length} processing` : 'Waiting for status'}>
                    <span className={`pill ${PIPELINE_PILL[pipelineState] || 'pill-neutral'}`}>{capitalise(pipelineState) || 'Unknown'}</span>
                </ReadoutCell>
                <ReadoutCell icon={Shapes} label="Zones drawn" value={zoneCount} sub="All cameras" />
                <ReadoutCell
                    icon={Cpu}
                    label="Models loaded"
                    value={models == null ? null : loadedModels}
                    unit={models == null ? undefined : `/ ${modelRows.length}`}
                    sub="Weights in memory"
                />
                <ReadoutCell icon={Fingerprint} label="Re-ID scope" value={capitalise(pipeline?.reid_scope) || null} sub="Identity matching" />
            </section>

            <nav className="adm-tabs ui-keys" aria-label="Camera sections">
                {TABS.map(({ id, path, label, icon: Icon }) => (
                    <button
                        key={id}
                        type="button"
                        className="adm-tab ui-key"
                        aria-current={activeTab === id ? 'page' : undefined}
                        onClick={() => navigate(path)}
                    >
                        <Icon size={15} strokeWidth={1.8} aria-hidden /> {label}
                    </button>
                ))}
            </nav>

            {!canOperate ? <div className="alert-banner info">Read-only: your role can view cameras and zones but not change them.</div> : null}

            {activeTab === 'zones' && (
                <section className="panel adm-module">
                    <div className="panel-body">
                        <ModuleHead
                            icon={Shapes}
                            title="Analytics zones"
                            sub="Crowd, shelf, queue and footfall analytics only run inside the zones you draw on each camera."
                        />
                        <ZoneEditor cameras={cameraRows} canEdit={canAdmin} />
                    </div>
                </section>
            )}

            {activeTab === 'zones' && (
                <section className="panel adm-module">
                    <div className="panel-body">
                        <ModuleHead
                            icon={Ruler}
                            title="Floor calibration"
                            sub="Maps each camera onto one floor plan, so a person seen by two overlapping cameras is counted once."
                        />
                        <FloorCalibration cameras={cameraRows} canEdit={canAdmin} />
                    </div>
                </section>
            )}

            {activeTab === 'cameras' && (
                <section className="panel adm-module">
                    <div className="panel-body">
                        <ModuleHead icon={Cctv} title="Cameras" sub="Cameras are registered when you add a video feed.">
                            {camsKnown ? <span className="count-badge">{cameraRows.length} registered</span> : null}
                            <button type="button" className="btn btn-secondary btn-sm" onClick={() => navigate('/detection')}>
                                Open video feeds <ArrowUpRight size={15} strokeWidth={1.8} />
                            </button>
                        </ModuleHead>
                        {!camsKnown ? (
                            <div className="empty-state">
                                <span className="empty-state-title">Loading cameras…</span>
                                Reading the camera list from the backend.
                            </div>
                        ) : cameraRows.length === 0 ? (
                            <div className="empty-state">
                                <span className="empty-state-title">No cameras registered</span>
                                Add an RTSP stream or upload a clip in Video feeds. It appears here once registered.
                            </div>
                        ) : (
                            <div className="adm-cams">
                                {cameraRows.map((camera) => (
                                    <CameraFrame key={camera.id} camera={camera} streaming={isStreaming(pipeline, camera.id)} />
                                ))}
                            </div>
                        )}
                    </div>
                </section>
            )}

            {activeTab === 'models' && (
                <section className="panel adm-module">
                    <div className="panel-body">
                        <ModuleHead icon={Cpu} title="Model weights" sub="Files in the backend model directory. Each camera runs one person detector.">
                            {models != null ? <span className="count-badge">{modelRows.length} files</span> : null}
                        </ModuleHead>
                        {models == null ? (
                            <div className="empty-state">
                                <span className="empty-state-title">Loading model list…</span>
                                Reading the backend model directory.
                            </div>
                        ) : modelRows.length === 0 ? (
                            <div className="empty-state">
                                <span className="empty-state-title">No model weights found</span>
                                Run scripts/download_default_weights.py on the backend to fetch and verify them.
                            </div>
                        ) : (
                            <div className="table-scroll">
                                <table className="data-table adm-table adm-table--mid">
                                    <thead><tr><th>File</th><th>Role</th><th className="num">Size</th><th>Status</th></tr></thead>
                                    <tbody>
                                        {modelRows.map((model) => (
                                            <tr key={model.filename}>
                                                <td><span className="adm-mono adm-strong">{model.filename}</span></td>
                                                <td>{model.role || '—'}</td>
                                                <td className="num mono">{mb(model.size_bytes)}</td>
                                                <td><span className={`pill ${model.loaded ? 'pill-success' : 'pill-neutral'}`}>{model.loaded ? 'Loaded' : 'On disk'}</span></td>
                                            </tr>
                                        ))}
                                    </tbody>
                                </table>
                            </div>
                        )}
                    </div>
                </section>
            )}

            {activeTab === 'integrations' && (
                <section className="panel adm-module">
                    <div className="panel-body">
                        <ModuleHead icon={Plug} title="Services" sub="Live from the backend health check, refreshed every 12 seconds." />
                        {!health ? (
                            <div className="empty-state">
                                <span className="empty-state-title">Checking services…</span>
                                Waiting for the backend health check.
                            </div>
                        ) : (
                            <div className="adm-services">
                                <Service icon={Server} name="API" status={health.status}>
                                    {health.version ? <span className="adm-mono">v{health.version}</span> : 'Version not reported'}
                                </Service>
                                <Service icon={Database} name="Database" status={comps.database?.status}>
                                    {comps.database?.revision
                                        ? <span className="adm-mono">{comps.database.revision}{comps.database.pgvector ? ' · pgvector' : ''}</span>
                                        : 'Revision not reported'}
                                </Service>
                                <Service icon={Layers} name="Redis" status={comps.redis?.status}>
                                    {comps.redis?.latency_ms != null ? <span className="adm-mono">{comps.redis.latency_ms} ms round trip</span> : 'Latency not reported'}
                                </Service>
                                <Service icon={Activity} name="Pipeline">
                                    {comps.pipeline
                                        ? <span className="tabular">{comps.pipeline.state} · {comps.pipeline.cameras_active} of {comps.pipeline.cameras_total} cameras active</span>
                                        : '—'}
                                </Service>
                                <Service icon={Radio} name="WebSocket">
                                    {comps.websocket ? <span className="tabular">{comps.websocket.active_connections} open connections</span> : '—'}
                                </Service>
                                <Service icon={Plug} name="Plugins">
                                    {plugins.length ? plugins.join(', ') : (comps.plugins?.enabled === false ? 'Disabled' : 'None loaded')}
                                </Service>
                            </div>
                        )}
                    </div>
                </section>
            )}

            {activeTab === 'users' && (
                <section className="panel adm-module">
                    <div className="panel-body">
                        <ModuleHead icon={KeyRound} title="Access" sub="Navigation follows your role. The backend enforces the same rules on every request." />
                        <dl className="adm-kv">
                            <dt>Your role</dt><dd>{capitalise(role) || '—'}</dd>
                            <dt>User management</dt>
                            <dd><span className={`pill ${canAdmin ? 'pill-success' : 'pill-neutral'}`}>{canAdmin ? 'Allowed' : 'Admins only'}</span></dd>
                            <dt>Camera and zone changes</dt>
                            <dd><span className={`pill ${canOperate ? 'pill-success' : 'pill-neutral'}`}>{canOperate ? 'Allowed' : 'Read-only'}</span></dd>
                        </dl>
                        <div className="adm-form-actions">
                            <button type="button" className="btn btn-secondary btn-sm" onClick={() => navigate('/system/account')}>
                                {canAdmin ? 'Manage users' : 'Your account'}
                            </button>
                            {canAdmin && (
                                <button
                                    type="button"
                                    className="btn btn-ghost btn-sm"
                                    onClick={() => {
                                        const adminUrl = `${window.location.protocol}//${window.location.hostname}:8000/admin`;
                                        window.open(adminUrl, '_blank', 'noopener,noreferrer');
                                    }}
                                >
                                    Open SQLAdmin <ExternalLink size={14} strokeWidth={1.75} />
                                </button>
                            )}
                        </div>
                    </div>
                </section>
            )}
        </div>
    );
}
