/**
 * OmniTrack AI — Shelf
 * Vision only: per shelf zone, passers-by, visits (>= 3 s), engaged visits
 * (> 10 s), dwell percentiles and an attention score, from
 * /api/shelf/engagement. Nothing here is about products or stock.
 */

import React, { useEffect, useState } from 'react';
import {
    BarChart3, Eye, Footprints, Hand, LayoutList, Target, Users,
} from 'lucide-react';
import {
    Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts';
import { shelfAPI } from '../services/api';
import useLivePoll from '../hooks/useLivePoll';
import { Gauge } from '../components/ui';
import { useTokens } from '../lib/tokens';
import { rechartsTheme } from '../lib/chartTheme';
import {
    AnalyticsPage, DASH, Deck, Definitions, GaugeRow, NoData, Panel, Readout, WindowSelect, fmtDuration, fmtNum, fmtPct, isNum,
    pctMetric, useChartInk,
} from '../components/zones/analyticsUi';

export default function ShelfPage({ embedded = false }) {
    const [win, setWin] = useState('');
    const { data, error, refresh } = useLivePoll(() => shelfAPI.engagement(win || undefined), { intervalMs: 10000 });
    useEffect(() => { refresh(); }, [win, refresh]);
    const t = useTokens();
    const th = rechartsTheme(t);
    const ink = useChartInk(t);

    const zones = data?.zones || [];
    const measured = zones.filter((z) => z.measured);
    const totals = data?.totals;
    const top = measured.find((z) => z.attention_score != null && (z.visits || 0) > 0);
    const dwellValues = measured.map((z) => z.median_dwell_s).filter((v) => v != null);
    const chartData = measured.slice(0, 12).map((z) => ({
        name: z.zone_name,
        passers: z.passers_by || 0,
        visits: z.visits || 0,
        engaged: z.engaged_visits || 0,
    }));
    const stopRate = totals && isNum(totals.visits) && totals.passers_by > 0 ? totals.visits / totals.passers_by : null;
    const windowLabel = data?.window?.label || 'this window';
    const stop = pctMetric(stopRate);

    return (
        <AnalyticsPage
            embedded={embedded}
            title="Shelf"
            subtitle="Who walks past, who stops, and who stays in each shelf zone."
            controls={<WindowSelect value={win} onChange={setWin} />}
        >
            {error && <div className="alert-banner danger">Unable to reach shelf analytics.</div>}

            <Deck
                label="Shelf attention"
                main={(
                    <Panel
                        icon={BarChart3}
                        title="Stops vs passers-by"
                        sub={measured.length ? `Top ${chartData.length} zone${chartData.length === 1 ? '' : 's'}, ${windowLabel}` : 'Per shelf zone'}
                        fill
                    >
                        {zones.length === 0 ? (
                            <div className="an-grow">
                                <NoData title="No shelf zones configured" setupLink>
                                    Draw a shelf zone over the floor in front of each display. Visits and dwell are measured only inside zones.
                                </NoData>
                            </div>
                        ) : measured.length === 0 ? (
                            <div className="an-grow">
                                <NoData title={`No shelf activity measured (${windowLabel})`}>
                                    {data?.configured_zones} shelf zone(s) are configured, but no camera covering them has been analysed in this window.
                                    Start a session on a feed that covers them.
                                </NoData>
                            </div>
                        ) : (
                            <div className="an-grow">
                                <div className="an-chart-cap">
                                    <div className="legend">
                                        <span className="legend-item"><span className="swatch an-swatch-soft" />Passers-by</span>
                                        <span className="legend-item"><span className="swatch an-swatch-bar" />Visits (3 s or more)</span>
                                        <span className="legend-item"><span className="swatch swatch-highlight" />Engaged (over 10 s)</span>
                                    </div>
                                </div>
                                <div className="an-chart">
                                    <ResponsiveContainer>
                                        <BarChart data={chartData} barGap={3} barCategoryGap="26%" margin={{ top: 8, right: 4, left: -8, bottom: 0 }}>
                                            <CartesianGrid {...th.grid} />
                                            <XAxis dataKey="name" {...th.xAxis} interval={0} />
                                            <YAxis {...th.yAxis} allowDecimals={false} />
                                            <Tooltip {...th.tooltip} cursor={{ fill: ink.cursor }} />
                                            <Bar dataKey="passers" name="Passers-by" fill={ink.barSoft} radius={th.bar.radius} maxBarSize={34} minPointSize={2} />
                                            <Bar dataKey="visits" name="Visits" fill={ink.bar} radius={th.bar.radius} maxBarSize={34} minPointSize={2} />
                                            <Bar dataKey="engaged" name="Engaged" fill={ink.highlight} radius={th.bar.radius} maxBarSize={34} minPointSize={2} />
                                        </BarChart>
                                    </ResponsiveContainer>
                                </div>
                            </div>
                        )}
                        {measured.length === 0 ? <Definitions items={data?.definitions} /> : null}
                    </Panel>
                )}
            >
                <GaugeRow>
                    <Gauge
                        label="Zones measured"
                        value={data ? measured.length : null}
                        max={zones.length || undefined}
                        sub={zones.length ? `Shelf zones seen by an analysed camera, ${windowLabel}` : 'No shelf zones yet'}
                    />
                </GaugeRow>
                <Readout icon={Footprints} label="Visits" value={totals ? totals.visits ?? null : null} sub="3 s or more inside a shelf zone" />
                <Readout icon={Users} label="Passers-by" value={totals ? totals.passers_by ?? null : null} sub="Walked through a shelf zone" />
                <Readout
                    icon={Eye}
                    label="Engaged visits"
                    value={totals ? totals.engaged_visits ?? null : null}
                    sub={totals && isNum(totals.engaged_visits) ? `Stayed over 10 s, ${windowLabel}` : 'A visit over 10 s'}
                />
                <Readout icon={Hand} label="Stop rate" value={stop.value} unit={stop.unit} sub={stop.value != null ? 'Passers-by who stopped 3 s or more' : 'Needs passers-by'} />
                <Readout
                    icon={Target}
                    label="Most attention"
                    value={top ? top.zone_name : null}
                    sub={top ? `Attention score ${fmtNum(top.attention_score)}` : 'No zone visited yet'}
                />
            </Deck>

            {measured.length > 0 ? (
                    <Panel
                        icon={LayoutList}
                        title="Shelf zones"
                        sub={dwellValues.length ? 'Ranked by attention score (100 = top shelf in this window)' : 'Per zone, this window'}
                    >
                        <div className="table-scroll">
                            <table className="data-table an-table">
                                <thead>
                                    <tr>
                                        <th>Zone</th>
                                        <th className="num">Passers</th>
                                        <th className="num">Visits</th>
                                        <th className="num">Engaged</th>
                                        <th className="num">Stop rate</th>
                                        <th className="num">Median dwell</th>
                                        <th className="num">P90 dwell</th>
                                        <th className="num">Attention</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {zones.map((z) => (
                                        <tr key={z.zone_id}>
                                            <td>
                                                <div className="rank-name">{z.zone_name}</div>
                                                <div className="rank-sub">
                                                    Camera {z.camera_id}{z.present_now != null ? ` · ${z.present_now} here now` : ''}
                                                </div>
                                            </td>
                                            <td className="num">{fmtNum(z.passers_by)}</td>
                                            <td className="num">{fmtNum(z.visits)}</td>
                                            <td className="num">{fmtNum(z.engaged_visits)}</td>
                                            <td className="num">{fmtPct(z.stop_rate)}</td>
                                            <td className="num">{fmtDuration(z.median_dwell_s)}</td>
                                            <td className="num">{fmtDuration(z.p90_dwell_s)}</td>
                                            <td className="num">
                                                {isNum(z.attention_score) ? (
                                                    <span className="an-cell-meter">
                                                        <span className={`meter${top && top.zone_id === z.zone_id ? ' meter--accent' : ' an-meter-quiet'}`}>
                                                            <span className="meter-track">
                                                                <span className="meter-fill" style={{ '--value': `${Math.max(0, Math.min(100, z.attention_score))}%` }} />
                                                            </span>
                                                        </span>
                                                        {fmtNum(z.attention_score)}
                                                    </span>
                                                ) : DASH}
                                            </td>
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                        </div>
                        <Definitions items={data?.definitions} />
                    </Panel>
            ) : null}
        </AnalyticsPage>
    );
}
