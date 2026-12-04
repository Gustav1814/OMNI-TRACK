/**
 * OmniTrack AI — Footfall (crowd density, live)
 * Live smoothed occupancy per crowd zone (/api/crowd/status), the measured
 * history for the store or one zone (/api/crowd/history) and today's footfall
 * total (/api/peak-hours/today). The only place footfall totals are shown.
 */

import React, { useEffect, useMemo, useState } from 'react';
import {
    Activity, AlertTriangle, DoorOpen, LayoutGrid, Radio, TrendingUp,
} from 'lucide-react';
import {
    Area, CartesianGrid, ComposedChart, Line, ReferenceDot, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts';
import { camerasAPI, crowdAPI, peakHoursAPI } from '../services/api';
import useLivePoll from '../hooks/useLivePoll';
import { Gauge } from '../components/ui';
import { useTokens, withAlpha } from '../lib/tokens';
import { rechartsTheme } from '../lib/chartTheme';
import {
    AnalyticsPage, CameraModule, DASH, Deck, Definitions, GaugeRow, Led, NoData, Panel, Readout, Seg,
    fmtNum, fmtPct, fmtTime, useChartInk, useGlowId, GlowDefs,
} from '../components/zones/analyticsUi';

const LEVEL_TONE = { empty: 'idle', low: 'ok', moderate: 'ok', high: 'warn', critical: 'bad' };
const LEVEL_METER = { high: 'meter--warn', critical: 'meter--danger' };
const HOURS = [
    { value: 2, label: '2 h' },
    { value: 6, label: '6 h' },
    { value: 24, label: '24 h' },
    { value: 168, label: '7 days' },
];
const CRITICAL_AT = 90; // % of capacity, from the API's level definitions
const cap = (s) => (s ? s.charAt(0).toUpperCase() + s.slice(1) : s);

export default function CrowdPage({ embedded = false }) {
    const { data, error } = useLivePoll(() => crowdAPI.status(), { intervalMs: 3000 });
    const { data: footfall } = useLivePoll(() => peakHoursAPI.today(), { intervalMs: 60000 });
    const { data: cameraList } = useLivePoll(() => camerasAPI.list(), { intervalMs: 60000 });
    const [zoneId, setZoneId] = useState('');
    const [hours, setHours] = useState(6);
    const { data: history, refresh: refreshHistory } = useLivePoll(
        () => crowdAPI.history(zoneId === '' ? null : Number(zoneId), hours),
        { intervalMs: 30000 },
    );
    useEffect(() => { refreshHistory(); }, [zoneId, hours, refreshHistory]);
    const t = useTokens();
    const th = rechartsTheme(t);
    const ink = useChartInk(t);
    const glowId = useGlowId();
    const fadeId = `${glowId}-fade`;

    const zones = data?.zones || [];
    const live = zones.filter((z) => z.live);
    const alerts = live.filter((z) => z.alert_open);
    const series = (history?.series || []).map((p) => ({ ...p, label: fmtTime(p.ts, hours > 24) }));
    const fullest = live.filter((z) => z.occupancy_pct != null).sort((a, b) => b.occupancy_pct - a.occupancy_pct)[0];
    const peakPoint = series.reduce((best, p) => (p.max != null && (!best || p.max > best.max) ? p : best), null);
    const sparse = series.filter((p) => p.avg != null).length <= 12;
    const windowLabel = HOURS.find((h) => h.value === hours)?.label || `${hours} h`;

    const cameras = useMemo(() => {
        const m = {};
        for (const c of Array.isArray(cameraList) ? cameraList : []) m[c.id] = c;
        return m;
    }, [cameraList]);
    const camName = (id) => cameras[id]?.name || `Camera ${id}`;
    const selectedZone = zones.find((z) => String(z.zone_id) === String(zoneId));
    const frameZone = selectedZone || live[0] || zones[0];
    const frameCamera = frameZone ? (cameras[frameZone.camera_id] || { id: frameZone.camera_id }) : null;

    // Occupancy dial: people in crowd zones against the capacity configured on the live zones.
    const occupancyLive = data?.store_occupancy != null;
    const liveCapacity = live.reduce((s, z) => s + (Number(z.capacity) || 0), 0);
    const lastPoint = [...series].reverse().find((p) => p.avg != null);
    const occupancySub = occupancyLive
        ? `${data.cameras_live} camera${data.cameras_live === 1 ? '' : 's'} live${liveCapacity ? ' · zone capacity' : ''}`
        : lastPoint
            ? `Not live · last ${fmtNum(lastPoint.avg, 1)} at ${lastPoint.label}`
            : 'No camera analysed live';

    const footfallIsEntries = footfall?.metric === 'entries';
    const footfallTotal = footfall?.status === 'ok' ? (footfallIsEntries ? footfall.total_entries : footfall.total_visitors) ?? null : null;

    const historyControls = (
        <>
            <select className="form-select an-select" aria-label="Zone" value={zoneId} onChange={(e) => setZoneId(e.target.value)}>
                <option value="">Whole store</option>
                {zones.map((z) => <option key={z.zone_id} value={z.zone_id}>{z.zone_name} · {camName(z.camera_id)}</option>)}
            </select>
            <Seg value={hours} onChange={setHours} options={HOURS} label="History window" />
        </>
    );

    return (
        <AnalyticsPage
            embedded={embedded}
            title="Footfall"
            subtitle="People in the store and in each crowd zone, smoothed, against the capacity you set."
        >
            {error && <div className="alert-banner danger">Unable to reach crowd analytics.</div>}
            {alerts.map((z) => (
                <div key={z.zone_id} className="alert-banner danger" role="alert">
                    <AlertTriangle size={16} strokeWidth={1.75} />
                    <span><strong>{z.zone_name}</strong> is overcrowded: {z.count} people ({fmtPct(z.occupancy_pct)} of {z.capacity}).</span>
                </div>
            ))}

            <Deck
                label="Live crowd"
                main={frameCamera ? (
                    <CameraModule
                        camera={frameCamera}
                        live={!!frameZone?.live}
                        sub={frameZone ? `Crowd zone: ${frameZone.zone_name}` : undefined}
                    />
                ) : (
                    <Panel icon={LayoutGrid} title="Crowd camera" fill>
                        <div className="an-grow">
                            <NoData title="No crowd zone yet" setupLink>
                                Draw a crowd zone on a camera and give it a capacity. Occupancy is only measured inside zones.
                            </NoData>
                        </div>
                    </Panel>
                )}
            >
                <GaugeRow>
                    <Gauge
                        label="Occupancy"
                        value={occupancyLive ? data.store_occupancy : null}
                        max={occupancyLive && liveCapacity > 0 ? liveCapacity : undefined}
                        sub={occupancySub}
                    />
                    <Gauge
                        label="Fullest zone"
                        value={fullest ? fullest.count : null}
                        max={fullest?.capacity || undefined}
                        sub={fullest ? fullest.zone_name : 'No zone live'}
                        tone={fullest?.level === 'critical' ? 'danger' : 'accent'}
                    />
                </GaugeRow>
                <Readout
                    icon={DoorOpen}
                    label={`${footfallIsEntries ? 'Entries' : 'Visitors'} today`}
                    value={footfallTotal}
                    sub={footfallTotal != null
                        ? (footfallIsEntries ? 'Inward crossings of the entry line' : 'Distinct people across cameras')
                        : 'Nothing measured today yet'}
                />
                <Readout
                    icon={TrendingUp}
                    label={`Peak, last ${windowLabel}`}
                    value={peakPoint ? peakPoint.max : null}
                    unit={peakPoint ? 'people' : undefined}
                    sub={peakPoint ? `at ${peakPoint.label}${history?.zone_name ? ` · ${history.zone_name}` : ''}` : 'No samples in this window'}
                />
                <Readout
                    icon={Radio}
                    label="Zones live"
                    value={data ? live.length : null}
                    unit={data ? `of ${data.configured_zones ?? 0}` : undefined}
                    sub="Crowd zones on analysed cameras"
                />
                <Readout
                    icon={AlertTriangle}
                    label="Overcrowding alerts"
                    value={data ? alerts.length : null}
                    tone={alerts.length ? 'danger' : 'muted'}
                    sub={alerts.length ? 'Open now' : `Critical at ${CRITICAL_AT} % of capacity`}
                />
            </Deck>

            <section className="an-split" aria-label="Zones and history">
                <Panel
                    icon={LayoutGrid}
                    title="Crowd zones"
                    sub={zones.length ? `Count against capacity · marker at ${CRITICAL_AT} % = critical` : 'Occupancy per zone'}
                    fill
                >
                    {zones.length === 0 ? (
                        <div className="an-grow">
                            <NoData title="No crowd zones configured" setupLink>
                                Draw a crowd zone on a camera and give it a capacity. Occupancy is only measured inside zones.
                            </NoData>
                        </div>
                    ) : (
                        <div className="an-zrows">
                            {zones.map((z) => {
                                const pct = z.live && z.occupancy_pct != null ? Math.min(100, z.occupancy_pct * 100) : null;
                                return (
                                    <div key={z.zone_id} className="an-zrow">
                                        <div className="an-zrow-top">
                                            <div className="an-zrow-name">
                                                <div className="an-row-name">{z.zone_name}</div>
                                                <div className="an-row-sub">{camName(z.camera_id)} · capacity {z.capacity ?? DASH}</div>
                                            </div>
                                            <span className={`an-zrow-count${z.live ? '' : ' is-empty'}`}>
                                                {z.live ? fmtNum(z.count) : DASH}{z.live && z.capacity ? <small> / {z.capacity}</small> : null}
                                            </span>
                                            <Led tone={z.live ? (LEVEL_TONE[z.level] || 'idle') : 'idle'}>
                                                {z.live ? `${cap(z.level) || DASH} · ${fmtPct(z.occupancy_pct)}` : 'Offline'}
                                            </Led>
                                        </div>
                                        <div className={`meter ${LEVEL_METER[z.level] || ''}`.trim()}>
                                            <div className="meter-track" role="img" aria-label={pct != null ? `${z.zone_name}: ${fmtPct(z.occupancy_pct)} of capacity` : `${z.zone_name}: not live`}>
                                                {pct != null ? <div className="meter-fill" style={{ '--value': `${pct}%` }} /> : null}
                                                <span className="meter-marker" style={{ '--marker': `${CRITICAL_AT}%` }} />
                                            </div>
                                        </div>
                                    </div>
                                );
                            })}
                        </div>
                    )}
                    <Definitions items={data?.definitions} />
                </Panel>

                <Panel
                    icon={Activity}
                    title="Occupancy history"
                    sub={history?.zone_name
                        ? `${history.zone_name} · average per ${Math.round((history.bucket_s || 60) / 60)} min, peak marked`
                        : 'Average people per bucket'}
                    actions={historyControls}
                    fill
                >
                    {series.length === 0 ? (
                        <div className="an-grow">
                            <NoData title="No occupancy recorded in this window">
                                Samples are stored every few seconds while a camera is analysed. Start a session on a feed with a crowd zone.
                            </NoData>
                        </div>
                    ) : (
                        <div className="an-grow">
                            <div className="an-chart-cap">
                                <div className="legend">
                                    <span className="legend-item"><span className="an-legend-line an-legend-line--soft" />Average</span>
                                    <span className="legend-item"><span className="an-legend-line an-legend-line--dash" />Peak in bucket</span>
                                    <span className="legend-item"><span className="swatch swatch-highlight" />Highest peak</span>
                                </div>
                            </div>
                            <div className="an-chart">
                                <ResponsiveContainer>
                                    <ComposedChart data={series} margin={{ top: 18, right: 12, left: -8, bottom: 0 }}>
                                        <GlowDefs id={glowId} color={ink.highlight} glow={ink.glow} />
                                        <defs>
                                            <linearGradient id={fadeId} x1="0" y1="0" x2="0" y2="1">
                                                <stop offset="0%" stopColor={t.text2} stopOpacity={0.26} />
                                                <stop offset="100%" stopColor={t.text2} stopOpacity={0} />
                                            </linearGradient>
                                        </defs>
                                        <CartesianGrid {...th.grid} />
                                        <XAxis dataKey="label" {...th.xAxis} minTickGap={40} />
                                        <YAxis {...th.yAxis} allowDecimals={false} />
                                        <Tooltip
                                            {...th.tooltip}
                                            formatter={(v, name) => [fmtNum(v, 1), name]}
                                        />
                                        <Line
                                            type="monotone"
                                            dataKey="max"
                                            name="Peak"
                                            stroke={withAlpha(t.text3, 0.7)}
                                            strokeWidth={1.25}
                                            strokeDasharray="3 4"
                                            dot={false}
                                            activeDot={false}
                                            isAnimationActive={false}
                                        />
                                        <Area
                                            type="monotone"
                                            dataKey="avg"
                                            name="Average"
                                            stroke={t.text2}
                                            strokeWidth={2}
                                            fill={`url(#${fadeId})`}
                                            dot={sparse ? { r: 3, fill: t.text2, strokeWidth: 0 } : false}
                                            activeDot={{ r: 4, stroke: t.surface, strokeWidth: 2, fill: t.text }}
                                            connectNulls={false}
                                        />
                                        {peakPoint ? (
                                            <ReferenceDot
                                                x={peakPoint.label}
                                                y={peakPoint.max}
                                                r={5}
                                                fill={ink.highlight}
                                                stroke={t.surface}
                                                strokeWidth={2}
                                                filter={`url(#${glowId})`}
                                                label={{ value: fmtNum(peakPoint.max), position: series.indexOf(peakPoint) < 2 ? 'right' : series.indexOf(peakPoint) > series.length - 3 ? 'left' : 'top', offset: 9, fill: t.text, fontSize: 12, fontWeight: 600, fontFamily: th.xAxis.tick.fontFamily }}
                                            />
                                        ) : null}
                                    </ComposedChart>
                                </ResponsiveContainer>
                            </div>
                        </div>
                    )}
                </Panel>
            </section>
        </AnalyticsPage>
    );
}
