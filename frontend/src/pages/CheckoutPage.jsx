/**
 * OmniTrack AI — Queues (checkout)
 * Lanes are queue + counter zones that share a lane name. Wait = queue entry
 * to counter entry, service = time at the counter, from /api/checkout/*.
 */

import React, { useEffect, useMemo, useState } from 'react';
import {
    AlertTriangle, BarChartHorizontal, ListOrdered, LogOut, Receipt, Timer, Users,
} from 'lucide-react';
import {
    Bar, BarChart, CartesianGrid, Cell, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts';
import { camerasAPI, checkoutAPI } from '../services/api';
import useLivePoll from '../hooks/useLivePoll';
import { Gauge } from '../components/ui';
import { useTokens } from '../lib/tokens';
import { rechartsTheme } from '../lib/chartTheme';
import {
    AnalyticsPage, CameraModule, DASH, Deck, Definitions, GaugeRow, GlowDefs, Led, NoData, Panel, Readout, WindowSelect,
    durationMetric, fmtDuration, fmtNum, fmtPct, isNum, nb, pctMetric, useChartInk, useGlowId,
} from '../components/zones/analyticsUi';

/** Long-queue length from the API's own definition ("Queue length >= 5 for 2 min."), or null. */
function longQueueAt(definitions) {
    const m = /(?:>=|≥)\s*(\d+)/.exec(String(definitions?.long_queue_alert || ''));
    return m ? Number(m[1]) : null;
}

export default function CheckoutPage({ embedded = false }) {
    const [win, setWin] = useState('');
    const { data: metrics, error, refresh: refreshMetrics } = useLivePoll(
        () => checkoutAPI.metrics(win || undefined), { intervalMs: 4000 },
    );
    const { data: summary, refresh: refreshSummary } = useLivePoll(
        () => checkoutAPI.summary(win || undefined), { intervalMs: 10000 },
    );
    useEffect(() => { refreshMetrics(); refreshSummary(); }, [win, refreshMetrics, refreshSummary]);
    const { data: cameraList } = useLivePoll(() => camerasAPI.list(), { intervalMs: 60000 });
    const t = useTokens();
    const th = rechartsTheme(t);
    const ink = useChartInk(t);
    const glowId = useGlowId();
    const cameras = useMemo(() => {
        const m = {};
        for (const c of Array.isArray(cameraList) ? cameraList : []) m[c.id] = c;
        return m;
    }, [cameraList]);

    const lanes = metrics?.lanes || [];
    const unpaired = lanes.filter((l) => !l.paired);
    const longQueues = lanes.filter((l) => l.long_queue_alert);
    const waitMetric = durationMetric(summary?.median_wait_s);
    const serviceMetric = durationMetric(summary?.median_service_s);
    const abandon = pctMetric(summary?.abandonment_rate);
    const windowLabel = metrics?.window?.label || summary?.window?.label;

    const waits = lanes
        .filter((l) => isNum(l.median_wait_s))
        .map((l) => ({ lane: l.lane, wait: Math.round(l.median_wait_s) }))
        .sort((a, b) => b.wait - a.wait);
    const longest = waits[0]?.lane;
    const threshold = longQueueAt(metrics?.definitions);
    const liveLanes = lanes.filter((l) => l.queue_length_now != null);
    const gaugeLanes = (liveLanes.length ? liveLanes : lanes.filter((l) => l.paired)).slice(0, 2);
    const frameLane = liveLanes[0] || lanes[0];
    const frameCamera = frameLane ? (cameras[frameLane.camera_id] || { id: frameLane.camera_id }) : null;
    const lower = (s) => (s ? s.toLowerCase() : s);

    const lanesPanel = (
        <Panel
            icon={ListOrdered}
            title="Lanes"
            sub={`A lane pairs a queue zone with its counter zone${windowLabel ? ` · ${lower(windowLabel)}` : ''}`}
        >
            {lanes.length === 0 ? (
                <NoData title="No checkout lanes configured" setupLink>
                    Draw a queue zone where customers wait and a counter zone where they are served, and give both the same lane name.
                </NoData>
            ) : (
                <>
                    {unpaired.length > 0 && (
                        <div className="alert-banner info">
                            <span>
                                {unpaired.map((l) => l.lane).join(', ')}: needs both a queue zone and a counter zone with the same lane name before wait can be measured.
                            </span>
                        </div>
                    )}
                    <div className="table-scroll">
                        <table className="data-table an-table">
                            <thead>
                                <tr>
                                    <th>Lane</th>
                                    <th className="num">Queue now</th>
                                    <th className="num">Median wait</th>
                                    <th className="num">P90 wait</th>
                                    <th className="num">Served</th>
                                    <th className="num">Median service</th>
                                    <th className="num">Per hour</th>
                                    <th className="num">Left queue</th>
                                </tr>
                            </thead>
                            <tbody>
                                {lanes.map((l) => (
                                    <tr key={`${l.camera_id}-${l.lane}`}>
                                        <td>
                                            <div className="rank-name">{l.lane}</div>
                                            <div className="rank-sub">
                                                {cameras[l.camera_id]?.name || `Camera ${l.camera_id}`} · {l.queue_zone?.name || 'no queue zone'} → {l.counter_zone?.name || 'no counter zone'}
                                            </div>
                                        </td>
                                        <td className="num">
                                            {l.queue_length_now != null ? (
                                                <span className="an-cell-led">
                                                    <Led tone={l.long_queue_alert ? 'warn' : 'ok'} title={l.long_queue_alert ? 'Long queue' : 'Live'}>{l.long_queue_alert ? 'Long' : 'Live'}</Led>
                                                    <strong>{l.queue_length_now}</strong>
                                                </span>
                                            ) : <Led tone="idle">Not live</Led>}
                                        </td>
                                        <td className="num">{fmtDuration(l.median_wait_s)}</td>
                                        <td className="num">{fmtDuration(l.p90_wait_s)}</td>
                                        <td className="num">{fmtNum(l.served)}</td>
                                        <td className="num">{fmtDuration(l.median_service_s)}</td>
                                        <td className="num">{fmtNum(l.throughput_per_hour, 1)}</td>
                                        <td className="num">{l.abandoned != null ? `${l.abandoned} (${fmtPct(l.abandonment_rate)})` : DASH}</td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                    {metrics?.status === 'no_data' && (
                        <p className="an-note">No checkout activity measured in this window yet. Start a camera that covers these lanes.</p>
                    )}
                </>
            )}
            <Definitions items={metrics?.definitions} />
        </Panel>
    );

    return (
        <AnalyticsPage
            embedded={embedded}
            title="Queues"
            subtitle="Queue length, wait and service time per lane, measured from tracked people."
            controls={<WindowSelect value={win} onChange={setWin} />}
        >
            {error && <div className="alert-banner danger">Unable to reach checkout analytics.</div>}
            {longQueues.map((l) => (
                <div key={`${l.camera_id}-${l.lane}`} className="alert-banner warning" role="alert">
                    <AlertTriangle size={16} strokeWidth={1.75} />
                    <span>Long queue at lane <strong>{l.lane}</strong>: {l.queue_length_now} waiting.</span>
                </div>
            ))}

            <Deck
                label="Checkout now"
                main={frameCamera ? (
                    <CameraModule
                        camera={frameCamera}
                        live={frameLane?.queue_length_now != null}
                        sub={`${frameLane.lane} · ${frameLane.queue_zone?.name || 'no queue zone'} → ${frameLane.counter_zone?.name || 'no counter zone'}`}
                    />
                ) : lanesPanel}
            >
                <GaugeRow>
                    {gaugeLanes.map((l) => (
                        <Gauge
                            key={`${l.camera_id}-${l.lane}`}
                            label={gaugeLanes.length > 1 ? l.lane : `Queue now · ${l.lane}`}
                            value={l.queue_length_now ?? null}
                            max={threshold || undefined}
                            unit={threshold ? undefined : 'people'}
                            tone={l.long_queue_alert ? 'danger' : 'accent'}
                            sub={l.queue_length_now == null
                                ? 'Lane not live'
                                : threshold ? `Long queue at ${threshold}` : 'People in the queue zone'}
                        />
                    ))}
                </GaugeRow>
                <Readout
                    icon={Timer}
                    label="Median wait"
                    value={waitMetric.value}
                    unit={waitMetric.unit}
                    decimals={waitMetric.decimals}
                    sub={waitMetric.value != null ? 'Joining a queue to reaching the counter' : 'Needs a queue-to-counter move'}
                />
                <Readout
                    icon={Receipt}
                    label="Median service"
                    value={serviceMetric.value}
                    unit={serviceMetric.unit}
                    decimals={serviceMetric.decimals}
                    sub="Time at the counter"
                />
                <Readout
                    icon={Users}
                    label="Customers waited"
                    value={summary?.customers_waited ?? null}
                    sub={summary?.customers_waited != null
                        ? `${fmtNum(summary.served ?? 0)} served${windowLabel ? `, ${lower(windowLabel)}` : ''}`
                        : 'Counted once someone stands in a queue zone'}
                />
                <Readout
                    icon={LogOut}
                    label="Left the queue"
                    value={abandon.value}
                    unit={abandon.unit}
                    sub={abandon.value != null ? 'Before reaching a counter' : 'No queue activity yet'}
                />
            </Deck>

            {frameCamera ? lanesPanel : null}

            {waits.length > 1 ? (
                <Panel icon={BarChartHorizontal} title="Median wait by lane" sub={`Longest wait highlighted${windowLabel ? ` · ${lower(windowLabel)}` : ''}`}>
                    <div className="an-chart" style={{ height: Math.max(150, waits.length * 52 + 40) }}>
                        <ResponsiveContainer>
                            <BarChart data={waits} layout="vertical" margin={{ top: 0, right: 56, left: 0, bottom: 0 }}>
                                <GlowDefs id={glowId} color={ink.highlight} glow={ink.glow} />
                                <CartesianGrid {...th.grid} horizontal={false} vertical />
                                <XAxis type="number" {...th.xAxis} allowDecimals={false} />
                                <YAxis type="category" dataKey="lane" {...th.yAxis} width={88} />
                                <Tooltip {...th.tooltip} cursor={{ fill: ink.cursor }} formatter={(v) => [fmtDuration(v), 'Median wait']} />
                                <Bar dataKey="wait" name="Median wait" radius={[2, 6, 6, 2]} maxBarSize={20}>
                                    {waits.map((w) => (
                                        <Cell key={w.lane} fill={w.lane === longest ? ink.highlight : ink.bar} filter={w.lane === longest ? `url(#${glowId})` : undefined} />
                                    ))}
                                    <LabelList dataKey="wait" position="right" formatter={(v) => nb(fmtDuration(v))} {...th.xAxis.tick} fill={t.text2} />
                                </Bar>
                            </BarChart>
                        </ResponsiveContainer>
                    </div>
                </Panel>
            ) : null}
        </AnalyticsPage>
    );
}
