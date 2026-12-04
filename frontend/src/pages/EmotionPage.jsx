/**
 * OmniTrack AI — Mood (customer emotion)
 * Real face classifications aggregated per zone (/api/emotion/current) and the
 * store sentiment timeline (/api/emotion/store-sentiment). Nothing is shown
 * unless the emotion model actually classified faces, and shares from fewer than
 * MIN_FACES faces are held back (stated on the page) because they mislead.
 */

import React, { useEffect, useState } from 'react';
import {
    Activity, BarChartHorizontal, LayoutGrid, ScanFace, Smile, SmilePlus, Sparkles,
} from 'lucide-react';
import {
    Area, Bar, BarChart, CartesianGrid, Cell, ComposedChart, LabelList, ReferenceDot, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts';
import { emotionAPI } from '../services/api';
import useLivePoll from '../hooks/useLivePoll';
import { useTokens } from '../lib/tokens';
import { rechartsTheme } from '../lib/chartTheme';
import {
    AnalyticsPage, DASH, Deck, Definitions, GlowDefs, Led, NoData, Panel, Readout, Seg,
    fmtNum, fmtPct, fmtTime, nb, pctMetric, useChartInk, useGlowId,
} from '../components/zones/analyticsUi';

// Fixed order and a fixed colour per emotion (never the ranking). Orange (slot 2) is kept for
// the one highlighted value, so neutral is grey and the rest use the other categorical slots.
const ORDER = ['happy', 'neutral', 'surprise', 'sad', 'angry', 'fear', 'disgust', 'contempt'];
const SLOT = { happy: '3', neutral: 'grey', surprise: '4', sad: '1', angry: '8', fear: '7', disgust: '6', contempt: '5' };
const HOURS = [
    { value: 1, label: '1 h' },
    { value: 6, label: '6 h' },
    { value: 24, label: '24 h' },
    { value: 168, label: '7 days' },
];
const MINUTES = [
    { value: 15, label: '15 min' },
    { value: 30, label: '30 min' },
    { value: 60, label: '1 h' },
    { value: 240, label: '4 h' },
];
/** Below this many classified faces, shares and sentiment are held back (stated on the page). */
const MIN_FACES = 10;

const fmtSentiment = (s) => (s == null ? DASH : `${s > 0 ? '+' : ''}${s.toFixed(2)}`);
const cap = (s) => (s ? s.charAt(0).toUpperCase() + s.slice(1) : s);

export default function EmotionPage({ embedded = false }) {
    const [minutes, setMinutes] = useState(30);
    const [hours, setHours] = useState(6);
    const { data: current, error, refresh: refreshCurrent } = useLivePoll(() => emotionAPI.current(minutes), { intervalMs: 10000 });
    const { data: store, refresh: refreshStore } = useLivePoll(() => emotionAPI.sentiment(hours), { intervalMs: 30000 });
    useEffect(() => { refreshCurrent(); }, [minutes, refreshCurrent]);
    useEffect(() => { refreshStore(); }, [hours, refreshStore]);
    const t = useTokens();
    const th = rechartsTheme(t);
    const ink = useChartInk(t);
    const glowId = useGlowId();
    const fadeId = `${glowId}-fade`;

    const modelMissing = (current && current.model_present === false) || (store && store.model_present === false);
    const zones = current?.zones || [];
    const counts = store?.counts || {};
    const total = store?.total_faces || 0;
    const hasStore = store?.status === 'ok';
    const storeHeld = hasStore && total < MIN_FACES;
    const showStore = hasStore && !storeHeld;
    const distribution = ORDER
        .filter((k) => counts[k])
        .map((k) => ({ label: cap(k), key: k, count: counts[k], share: total ? counts[k] / total : null }));
    const timeline = (store?.timeline || []).map((p) => ({ ...p, label: fmtTime(p.ts, hours > 24) }));
    const happy = pctMetric(showStore ? (counts.happy || 0) / total : null);
    const topKey = distribution.reduce((best, d) => (!best || d.count > best.count ? d : best), null)?.key;
    const topShare = distribution.find((d) => d.key === topKey)?.share;
    const measuredPoints = timeline.filter((p) => p.sentiment != null);
    const sparse = measuredPoints.length <= 12;
    const latest = measuredPoints[measuredPoints.length - 1];
    const windowLabel = HOURS.find((h) => h.value === hours)?.label || `${hours} h`;
    const heldNote = `Held back: ${fmtNum(total)} of ${MIN_FACES} faces`;

    return (
        <AnalyticsPage
            embedded={embedded}
            title="Mood"
            subtitle="Facial expressions classified by the emotion model, aggregated per zone. No individual is stored."
            controls={<Seg value={hours} onChange={setHours} options={HOURS} label="Store window" />}
        >
            {error && <div className="alert-banner danger">Unable to reach emotion analytics.</div>}
            {modelMissing && (
                <div className="alert-banner warning">
                    <span>The emotion model is not installed, so emotion recognition is off and nothing is recorded.</span>
                </div>
            )}

            <Deck
                label="Store mood"
                main={(
                    <Panel
                        icon={Activity}
                        title="Sentiment over time"
                        sub={showStore ? 'Mean valence per 5-minute bucket, −1 to +1 · latest reading marked' : 'Mean valence per 5-minute bucket'}
                        fill
                    >
                        <div className="an-grow">
                            {!hasStore ? (
                                <NoData title="No faces classified in this window">
                                    {modelMissing
                                        ? 'Install the emotion model to turn this page on.'
                                        : 'Emotion is measured when the emotion model is enabled for a running camera and faces are visible.'}
                                </NoData>
                            ) : storeHeld ? (
                                <NoData title={`${fmtNum(total)} of ${MIN_FACES} faces classified`}>
                                    Sentiment is held back until at least {MIN_FACES} faces are classified in the last {windowLabel}, because a handful of faces misleads.
                                </NoData>
                            ) : (
                                <div className="an-chart">
                                    <ResponsiveContainer>
                                        <ComposedChart data={timeline} margin={{ top: 12, right: 12, left: -8, bottom: 0 }}>
                                            <GlowDefs id={glowId} color={ink.highlight} glow={ink.glow} />
                                            <defs>
                                                <linearGradient id={fadeId} x1="0" y1="0" x2="0" y2="1">
                                                    <stop offset="0%" stopColor={t.text2} stopOpacity={0.24} />
                                                    <stop offset="50%" stopColor={t.text2} stopOpacity={0.02} />
                                                    <stop offset="100%" stopColor={t.text2} stopOpacity={0.18} />
                                                </linearGradient>
                                            </defs>
                                            <CartesianGrid {...th.grid} />
                                            <XAxis dataKey="label" {...th.xAxis} minTickGap={40} />
                                            <YAxis domain={[-1, 1]} ticks={[-1, -0.5, 0, 0.5, 1]} {...th.yAxis} />
                                            <ReferenceLine y={0} stroke={t.lineStrong} strokeWidth={1} />
                                            <Tooltip
                                                {...th.tooltip}
                                                formatter={(v, _n, p) => [`${fmtSentiment(v)}${p?.payload?.total ? ` · ${fmtNum(p.payload.total)} faces` : ''}`, 'Sentiment']}
                                            />
                                            <Area
                                                type="monotone"
                                                dataKey="sentiment"
                                                name="Sentiment"
                                                baseValue={0}
                                                stroke={t.text2}
                                                strokeWidth={2}
                                                fill={`url(#${fadeId})`}
                                                dot={sparse ? { r: 3, fill: t.text2, strokeWidth: 0 } : false}
                                                activeDot={{ r: 4, stroke: t.surface, strokeWidth: 2, fill: t.text }}
                                                connectNulls={false}
                                            />
                                            {latest ? (
                                                <ReferenceDot
                                                    x={latest.label}
                                                    y={latest.sentiment}
                                                    r={5}
                                                    fill={ink.highlight}
                                                    stroke={t.surface}
                                                    strokeWidth={2}
                                                    filter={`url(#${glowId})`}
                                                />
                                            ) : null}
                                        </ComposedChart>
                                    </ResponsiveContainer>
                                </div>
                            )}
                        </div>
                    </Panel>
                )}
            >
                <Readout
                    icon={SmilePlus}
                    label="Store sentiment"
                    value={showStore && store?.sentiment != null ? fmtSentiment(store.sentiment) : null}
                    sub={storeHeld ? heldNote : 'Mean valence, −1 negative to +1 positive'}
                />
                <Readout
                    icon={ScanFace}
                    label="Faces classified"
                    value={hasStore ? store.total_faces ?? null : null}
                    sub={hasStore ? `Last ${windowLabel}, all cameras` : 'Counted when a visible face is read'}
                />
                <Readout
                    icon={Sparkles}
                    label="Most common"
                    value={showStore && store?.dominant ? cap(store.dominant) : null}
                    sub={storeHeld ? heldNote : topShare != null ? `${fmtPct(topShare)} of classified faces` : 'No faces classified'}
                />
                <Readout
                    icon={Smile}
                    label="Happy share"
                    value={happy.value}
                    unit={happy.unit}
                    sub={storeHeld ? heldNote : 'Faces classified as happy'}
                />
                <p className="an-side-note">
                    Shares and sentiment are held back until {MIN_FACES} faces are classified, in the store and in each zone.
                </p>
            </Deck>

            <section className={showStore ? 'an-split an-split--rev' : 'an-grid an-grid--solo'} aria-label="Mood by zone">
                <Panel
                    icon={LayoutGrid}
                    title="By zone"
                    sub={`Share of each expression, last ${MINUTES.find((m) => m.value === minutes)?.label || `${minutes} min`}`}
                    actions={<Seg value={minutes} onChange={setMinutes} options={MINUTES} label="Zone window" />}
                    fill
                >
                    {zones.length === 0 ? (
                        <div className="an-grow">
                            <NoData title="No recent classifications" size="sm">
                                Nothing was classified in this window. Zones appear here once faces are seen inside them.
                            </NoData>
                        </div>
                    ) : (
                        <>
                            <div className="legend an-legend">
                                {ORDER.map((k) => (
                                    <span key={k} className="legend-item"><span className={`swatch an-swatch-${SLOT[k]}`} />{cap(k)}</span>
                                ))}
                            </div>
                            <div className="an-rows">
                                {zones.map((z) => {
                                    const held = (z.total || 0) < MIN_FACES;
                                    const parts = held ? [] : ORDER.filter((k) => z.distribution?.[k]);
                                    return (
                                        <div key={`${z.camera_id}-${z.zone_id}`} className="an-row an-row--4 an-mood-row">
                                            <div>
                                                <div className="an-row-name">{z.zone_name}</div>
                                                <div className="an-row-sub">Camera {z.camera_id} · {fmtNum(z.total)} face{z.total === 1 ? '' : 's'}</div>
                                            </div>
                                            {held ? (
                                                <Led tone="idle" title={`Shares need ${MIN_FACES} faces`}>Held back · {fmtNum(z.total)} of {MIN_FACES} faces</Led>
                                            ) : (
                                                <div
                                                    className="an-stack an-stack--tall"
                                                    role="img"
                                                    aria-label={parts.map((k) => `${k} ${fmtPct(z.distribution[k])}`).join(', ') || 'no classifications'}
                                                >
                                                    {parts.length ? parts.map((k) => (
                                                        <span
                                                            key={k}
                                                            className={`an-seg-${SLOT[k]}`}
                                                            title={`${cap(k)} ${fmtPct(z.distribution[k])}`}
                                                            style={{ '--w': z.distribution[k] }}
                                                        />
                                                    )) : <span className="an-stack-empty" />}
                                                </div>
                                            )}
                                            <span className={`an-row-val${held ? ' an-row-val--muted' : ''}`}>{!held && z.dominant ? cap(z.dominant) : DASH}</span>
                                            <span className={`an-row-val${held ? ' an-row-val--muted' : ''}`} title="Sentiment">{held ? DASH : fmtSentiment(z.sentiment)}</span>
                                        </div>
                                    );
                                })}
                            </div>
                        </>
                    )}
                    <Definitions items={current?.definitions} />
                </Panel>
                {showStore ? (
                    <Panel icon={BarChartHorizontal} title="Expression mix" sub={`${fmtNum(total)} classified faces · most common highlighted`} fill>
                        <div className="an-grow">
                            <div className="an-chart">
                                <ResponsiveContainer>
                                    <BarChart data={distribution} layout="vertical" margin={{ top: 0, right: 52, left: 0, bottom: 0 }}>
                                        <GlowDefs id={`${glowId}-mix`} color={ink.highlight} glow={ink.glow} />
                                        <CartesianGrid {...th.grid} horizontal={false} vertical />
                                        <XAxis type="number" {...th.xAxis} allowDecimals={false} />
                                        <YAxis type="category" dataKey="label" {...th.yAxis} width={76} />
                                        <Tooltip {...th.tooltip} cursor={{ fill: ink.cursor }} formatter={(v, _n, p) => [`${fmtNum(v)} (${fmtPct(p.payload.share)})`, 'Faces']} />
                                        <Bar dataKey="count" name="Faces" radius={[2, 6, 6, 2]} maxBarSize={18}>
                                            {distribution.map((d) => (
                                                <Cell key={d.key} fill={d.key === topKey ? ink.highlight : ink.bar} filter={d.key === topKey ? `url(#${glowId}-mix)` : undefined} />
                                            ))}
                                            <LabelList dataKey="share" position="right" formatter={(v) => nb(fmtPct(v))} {...th.xAxis.tick} fill={t.text2} />
                                        </Bar>
                                    </BarChart>
                                </ResponsiveContainer>
                            </div>
                        </div>
                    </Panel>
                ) : null}
            </section>
        </AnalyticsPage>
    );
}
