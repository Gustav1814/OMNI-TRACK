/**
 * OmniTrack AI — Floor heatmap
 * Where people actually spent time: person-seconds per grid cell from the foot points of
 * confirmed tracks (GET /api/zones/cameras/{id}/heatmap), painted over a clean frame of the
 * same camera. One warm ramp (accent → highlight → white core) from transparent to solid;
 * nothing is interpolated beyond the measured cells except display smoothing. Empty windows
 * say so.
 */
import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { Flame } from 'lucide-react';
import { camerasAPI, detectionAPI, zonesAPI } from '../services/api';
import useLivePoll from '../hooks/useLivePoll';
import { token, useTokens } from '../lib/tokens';
import {
    DASH, NoData, Panel, Seg, fmtDuration, fmtPct,
} from './zones/analyticsUi';
import '../styles/heatmap.css';

const WINDOWS = [
    { value: 15, label: '15 min' },
    { value: 60, label: '1 h' },
    { value: 480, label: '8 h' },
    { value: 1440, label: '24 h' },
];
const MAX_ALPHA = 0.9;
const GAMMA = 0.55;      // lifts quiet cells so the walkways stay visible next to the hotspot
const POLL_MS = 15000;

function useCleanFrame(cameraId, refreshKey) {
    const [frame, setFrame] = useState({ src: null, failed: false });
    useEffect(() => {
        if (cameraId == null) return undefined;
        let alive = true;
        let url = null;
        zonesAPI.snapshot(cameraId, { clean: true })
            .then((res) => {
                if (!alive) return;
                url = URL.createObjectURL(res.data);
                setFrame({ src: url, failed: false });
            })
            .catch(() => alive && setFrame({ src: null, failed: true }));
        return () => {
            alive = false;
            if (url) URL.revokeObjectURL(url);
        };
    }, [cameraId, refreshKey]);
    return frame;
}

const hexRgb = (hex) => {
    const m = /^#?([0-9a-f]{6})$/i.exec(String(hex || '').trim());
    if (!m) return null;
    const n = parseInt(m[1], 16);
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
};
const lerp = (a, b, f) => a.map((v, i) => Math.round(v + (b[i] - v) * f));

/** Thermal ramp from tokens: accent at the edges, highlight through the body, a pale core. */
function makeRamp(stops) {
    const [lo, mid, hi] = stops.map(hexRgb);
    if (!lo || !mid || !hi) return () => [255, 107, 44];
    const core = lerp(mid, hi, 0.55);
    return (n) => (n < 0.5 ? lerp(lo, mid, n / 0.5) : lerp(mid, core, (n - 0.5) / 0.5));
}

/**
 * Thermal render: every measured cell spreads as a soft Gaussian (sigma ~ one cell) and each
 * pixel keeps the strongest contribution, so a cell's own centre shows exactly its normalised
 * person-time and the hotspot stays the hottest point (display smoothing only; nothing is
 * summed or invented). Intensity is then coloured through the token ramp. Half resolution.
 */
function paint(canvas, data, ramp) {
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    const W = Math.max(1, Math.round(rect.width * dpr));
    const H = Math.max(1, Math.round(rect.height * dpr));
    canvas.width = W;
    canvas.height = H;
    const ctx = canvas.getContext('2d');
    ctx.clearRect(0, 0, W, H);
    if (!data || data.status !== 'ok' || !data.max) return;
    const [gw, gh] = data.grid;
    const w = Math.max(1, Math.round(W / 2));
    const h = Math.max(1, Math.round(H / 2));
    const cw = w / gw;
    const ch = h / gh;
    const sigma = Math.max(cw, ch) * 0.95;
    const reach = Math.ceil(sigma * 2.4);
    const inv = 1 / (2 * sigma * sigma);
    const field = new Float32Array(w * h);
    data.values.forEach((v, i) => {
        if (v <= 0) return;
        const n = Math.pow(v / data.max, GAMMA);
        const cx = ((i % gw) + 0.5) * cw;
        const cy = (Math.floor(i / gw) + 0.5) * ch;
        const x0 = Math.max(0, Math.floor(cx - reach));
        const x1 = Math.min(w - 1, Math.ceil(cx + reach));
        const y0 = Math.max(0, Math.floor(cy - reach));
        const y1 = Math.min(h - 1, Math.ceil(cy + reach));
        for (let y = y0; y <= y1; y += 1) {
            const dy = y + 0.5 - cy;
            const row = y * w;
            for (let x = x0; x <= x1; x += 1) {
                const dx = x + 0.5 - cx;
                const f = n * Math.exp(-(dx * dx + dy * dy) * inv);
                if (f > field[row + x]) field[row + x] = f;
            }
        }
    });
    const off = document.createElement('canvas');
    off.width = w;
    off.height = h;
    const octx = off.getContext('2d');
    const img = octx.createImageData(w, h);
    const px = img.data;
    for (let p = 0; p < field.length; p += 1) {
        const n = field[p];
        if (n < 0.04) continue;
        const [cr, cg, cb] = ramp(n);
        const k = p * 4;
        px[k] = cr;
        px[k + 1] = cg;
        px[k + 2] = cb;
        px[k + 3] = Math.round(255 * MAX_ALPHA * Math.min(1, n * 2.2) * (0.55 + 0.45 * n));
    }
    octx.putImageData(img, 0, 0);
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = 'high';
    ctx.drawImage(off, 0, 0, W, H);
}

function hotspot(data) {
    if (!data || data.status !== 'ok') return null;
    const [gw, gh] = data.grid;
    const i = data.values.indexOf(data.max);
    if (i < 0) return null;
    return { x: ((i % gw) + 0.5) / gw, y: (Math.floor(i / gw) + 0.5) / gh };
}

export default function FloorHeatmap() {
    const tokens = useTokens();
    const [cameraId, setCameraId] = useState(null);
    const [minutes, setMinutes] = useState(60);
    const [hover, setHover] = useState(null);
    const canvasRef = useRef(null);

    const { data: camData, loading: camLoading } = useLivePoll(() => camerasAPI.list(), { intervalMs: 60000 });
    const { data: detStatus, loading: detLoading } = useLivePoll(() => detectionAPI.status(), { intervalMs: 10000 });
    const cameras = useMemo(() => (Array.isArray(camData) ? camData : camData?.cameras || []), [camData]);
    const liveIds = useMemo(() => new Set((Array.isArray(detStatus?.active_cameras) ? detStatus.active_cameras : []).map(String)), [detStatus]);
    // First pick: a camera analysed now; otherwise the one with the most stored person-time in
    // the last hour (one probe per camera, once); otherwise the first active camera.
    const probed = useRef(false);
    const alive = useRef(true);
    useEffect(() => {
        alive.current = true;
        return () => { alive.current = false; };
    }, []);
    useEffect(() => {
        if (cameraId != null || !cameras.length || (detStatus == null && detLoading)) return;
        const analysed = cameras.find((c) => liveIds.has(String(c.id)));
        if (analysed) { setCameraId(analysed.id); return; }
        if (probed.current) return;
        probed.current = true;
        const list = cameras.slice();
        Promise.all(list.map((c) => zonesAPI.heatmap(c.id, 60).then((r) => (r?.data ?? r)).catch(() => null)))
            .then((rows) => {
                if (!alive.current) return;
                let best = null;
                rows.forEach((r, i) => {
                    if (r?.status === 'ok' && (!best || r.total > best.total)) best = { id: list[i].id, total: r.total };
                });
                setCameraId((cid) => cid ?? (best ? best.id : (list.find((c) => c.is_active) || list[0]).id));
            });
    }, [cameras, cameraId, liveIds, detStatus, detLoading]);

    const { data, error, refresh } = useLivePoll(
        () => (cameraId == null ? Promise.resolve(null) : zonesAPI.heatmap(cameraId, minutes)),
        { intervalMs: POLL_MS, enabled: cameraId != null },
    );
    useEffect(() => { if (cameraId != null) refresh(); }, [cameraId, minutes, refresh]);

    const [frameKey, setFrameKey] = useState(0);
    useEffect(() => {
        const t = setInterval(() => setFrameKey((k) => k + 1), 60000);
        return () => clearInterval(t);
    }, []);
    const frame = useCleanFrame(cameraId, frameKey);

    const heat = data && data.camera_id === cameraId && data.minutes === minutes ? data : null;
    const ramp = useMemo(
        () => makeRamp([tokens.accentFill, tokens.highlight, token('--on-media') || '#ffffff']),
        [tokens],
    );

    useEffect(() => {
        const canvas = canvasRef.current;
        paint(canvas, heat, ramp);
        if (!canvas || typeof ResizeObserver === 'undefined') return undefined;
        const ro = new ResizeObserver(() => paint(canvas, heat, ramp));
        ro.observe(canvas);
        return () => ro.disconnect();
    }, [heat, ramp]);

    const ok = heat?.status === 'ok';
    const peak = hotspot(heat);
    const coverage = ok && heat.values?.length ? heat.values.filter((v) => v > 0).length / heat.values.length : null;
    const aspect = heat?.frame_wh?.[0] && heat?.frame_wh?.[1] ? `${heat.frame_wh[0]} / ${heat.frame_wh[1]}` : '16 / 9';
    const camera = cameras.find((c) => c.id === cameraId);
    const isLive = camera != null && liveIds.has(String(camera.id));

    const onMove = (e) => {
        if (!ok) return;
        const r = e.currentTarget.getBoundingClientRect();
        const fx = (e.clientX - r.left) / r.width;
        const fy = (e.clientY - r.top) / r.height;
        const [gw, gh] = heat.grid;
        const cx = Math.min(gw - 1, Math.max(0, Math.floor(fx * gw)));
        const cy = Math.min(gh - 1, Math.max(0, Math.floor(fy * gh)));
        setHover({ x: fx, y: fy, v: heat.values[cy * gw + cx] || 0 });
    };

    if (!camLoading && !cameras.length) {
        return (
            <Panel icon={Flame} title="Floor heatmap">
                <NoData title="No cameras yet">
                    Add a camera and run it; the heatmap fills from where tracked people walk and stop.
                </NoData>
                <Link to="/setup" className="btn btn-secondary btn-sm">Add a camera</Link>
            </Panel>
        );
    }

    const windowLabel = WINDOWS.find((w) => w.value === minutes)?.label;
    const pick = (id) => { setHover(null); setCameraId(Number(id)); };

    const liveCount = cameras.filter((c) => liveIds.has(String(c.id))).length;
    const readings = [
        { label: 'Time on floor', value: ok ? fmtDuration(heat.total) : null, sub: `Person-time, last ${windowLabel}` },
        { label: 'Hotspot dwell', value: ok ? fmtDuration(heat.max) : null, sub: 'Most time in one cell' },
        { label: 'Floor covered', value: coverage != null ? fmtPct(coverage) : null, sub: 'Cells where someone stood' },
        { label: 'Minutes recorded', value: ok && heat.buckets != null ? String(heat.buckets) : null, sub: 'Minute buckets with data' },
    ];

    return (
        <Panel
            className="hm"
            icon={Flame}
            title="Floor heatmap"
            sub="Where people spent time: tracked foot points, weighted by seconds present"
            actions={<Seg value={minutes} onChange={(v) => setMinutes(Number(v))} options={WINDOWS} label="Heatmap window" />}
        >
            <div className="hm-body">
                <figure
                    className="hm-stage vf vf--on-media"
                    style={{ aspectRatio: aspect }}
                    onMouseMove={onMove}
                    onMouseLeave={() => setHover(null)}
                >
                    {frame.src ? (
                        <img className="hm-frame" src={frame.src} alt={`Frame from ${camera?.name || 'the camera'}`} />
                    ) : (
                        <div className="hm-noframe">{frame.failed ? 'No frame readable from this camera' : 'Reading a frame'}</div>
                    )}
                    <canvas ref={canvasRef} className="hm-canvas" aria-hidden />
                    {peak ? (
                        <span className="hm-peak" style={{ left: `${peak.x * 100}%`, top: `${peak.y * 100}%` }}>
                            <span className={`hm-peak-label${peak.x > 0.72 ? ' is-left' : ''}`}>
                                Hotspot <strong>{fmtDuration(heat.max)}</strong>
                            </span>
                        </span>
                    ) : null}
                    {hover ? (
                        <span
                            className="hm-tip"
                            role="status"
                            style={{ left: `${hover.x * 100}%`, top: `${hover.y * 100}%` }}
                            data-flip={hover.x > 0.7 ? 'left' : undefined}
                        >
                            <strong>{hover.v > 0 ? fmtDuration(hover.v) : 'No one'}</strong>
                            {hover.v > 0 && heat?.max ? <span>{Math.round((hover.v / heat.max) * 100)} % of hotspot</span> : null}
                        </span>
                    ) : null}
                    {heat && heat.status === 'no_data' ? (
                        <div className="hm-empty">
                            <strong>No foot traffic in the last {windowLabel}</strong>
                            <span>{isLive ? 'Cells fill as tracked people move through the frame.' : 'Run this camera from Live feeds; cells fill as tracked people move through the frame.'}</span>
                        </div>
                    ) : null}
                    {error ? <div className="hm-empty"><strong>Heatmap unavailable</strong><span>The API did not answer; retrying.</span></div> : null}
                    <figcaption className="hm-osd">
                        <span className="hm-osd-tag">
                            <span className={`live-dot${isLive ? ' is-live' : ''}`} aria-hidden />
                            {isLive ? 'Live' : 'Stored'}
                        </span>
                        <span className="hm-osd-tag"><strong>{camera?.name || DASH}</strong></span>
                        <span className="hm-osd-tag">Last {windowLabel}</span>
                    </figcaption>
                    <div className="hm-scale" aria-label="Colour scale: transparent is no time, the pale core is the hotspot">
                        <span>0</span>
                        <span className="hm-scale-bar" />
                        <span>{ok ? fmtDuration(heat.max) : 'max'}</span>
                    </div>
                </figure>

                <div className="hm-rail">
                    <div className="hm-rail-block">
                        <div className="hm-rail-head">
                            <span>Camera</span>
                            <span>{liveCount ? `${liveCount} analysed now` : 'None analysed now'}</span>
                        </div>
                        <div className="hm-cam-keys" role="group" aria-label="Camera">
                            {cameras.map((c) => {
                                const live = liveIds.has(String(c.id));
                                return (
                                    <button
                                        key={c.id}
                                        type="button"
                                        className="hm-cam-key"
                                        aria-pressed={c.id === cameraId}
                                        onClick={() => pick(c.id)}
                                        title={c.name || `Camera ${c.id}`}
                                    >
                                        <span className={`live-dot${live ? ' is-ok' : ''}`} aria-hidden />
                                        <span className="hm-cam-name">{c.name || `Camera ${c.id}`}</span>
                                        <span className="hm-cam-state">{live ? 'Live' : 'Idle'}</span>
                                    </button>
                                );
                            })}
                        </div>
                    </div>
                    <div className="hm-rail-block">
                        <div className="hm-rail-head"><span>Readings</span><span>Last {windowLabel}</span></div>
                        <dl className="hm-readings">
                            {readings.map((r) => (
                                <div key={r.label} className="hm-reading" title={r.sub}>
                                    <dt>{r.label}</dt>
                                    <dd className={r.value == null ? 'is-empty' : ''}>{r.value ?? DASH}</dd>
                                </div>
                            ))}
                        </dl>
                    </div>
                </div>
            </div>
        </Panel>
    );
}
