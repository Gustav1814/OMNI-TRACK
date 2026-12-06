/**
 * ShopperFlow: cameras as nodes in a row; every measured camera-to-camera movement (Re-ID linked
 * visits, GET /api/reid/flows) is a ribbon whose width and label show how many shoppers made it.
 * Forward moves (left to right) arc above, return moves below. Nothing is estimated.
 */
import React from 'react';

const NODE_H = 62;

const short = (s, n = 16) => (s.length > n ? `${s.slice(0, n - 1)}…` : s);

export default function ShopperFlow({ data, liveIds = [], maxNodes = 5, compact = false }) {
    // compact: a narrower drawing for a one-third-width panel, so labels are not scaled down to nothing
    const W = compact ? 520 : 1000;
    const H = compact ? 250 : 280;
    const NODE_W = compact ? 156 : 168;
    const CY = H / 2;
    if (compact) maxNodes = Math.min(maxNodes, 3);
    const flows = Array.isArray(data?.flows) ? data.flows : [];
    const cams = Array.isArray(data?.cameras) ? data.cameras : [];
    const live = new Set(liveIds.map(String));

    // Nodes: cameras that appear in a flow (busiest first), else the first cameras registered.
    const weight = new Map();
    flows.forEach((f) => {
        weight.set(f.from, (weight.get(f.from) || 0) + f.count);
        weight.set(f.to, (weight.get(f.to) || 0) + f.count);
    });
    const ids = (weight.size ? [...weight.keys()].sort((a, b) => weight.get(b) - weight.get(a)) : cams.map((c) => c.id))
        .slice(0, maxNodes)
        .sort((a, b) => a - b);
    const name = (id) => cams.find((c) => c.id === id)?.name || `Camera ${id}`;

    if (!ids.length) return null;
    const gap = ids.length > 1 ? (W - 40 - NODE_W) / (ids.length - 1) : 0;
    const x = (i) => (ids.length > 1 ? 20 + NODE_W / 2 + i * gap : W / 2);
    const idx = new Map(ids.map((id, i) => [id, i]));
    const shown = flows.filter((f) => idx.has(f.from) && idx.has(f.to));
    const peak = Math.max(1, ...shown.map((f) => f.count));

    const ribbons = shown.map((f) => {
        const a = idx.get(f.from);
        const b = idx.get(f.to);
        const fwd = a < b;
        const span = Math.abs(b - a);
        const sx = x(a) + (fwd ? NODE_W / 2 : -NODE_W / 2);
        const ex = x(b) + (fwd ? -NODE_W / 2 : NODE_W / 2);
        const y = fwd ? CY - 14 : CY + 14;
        const bulge = (fwd ? -1 : 1) * (26 + 34 * (span - 1));
        const mx = (sx + ex) / 2;
        const w = 3 + 15 * (f.count / peak);
        return {
            key: `${f.from}-${f.to}`,
            d: `M${sx} ${y} C${sx + (ex - sx) * 0.35} ${y + bulge} ${sx + (ex - sx) * 0.65} ${y + bulge} ${ex} ${y}`,
            w,
            hot: f.count === peak,
            lx: mx,
            ly: y + bulge * 0.75 + (fwd ? -w / 2 - 6 : w / 2 + 16),
            count: f.count,
            label: `${name(f.from)} to ${name(f.to)}: ${f.count}`,
        };
    });

    return (
        <svg className="flow" viewBox={`0 0 ${W} ${H}`} role="img"
            aria-label={ribbons.length ? `Shopper flow. ${ribbons.map((r) => r.label).join('; ')}` : 'Shopper flow: no movement between cameras yet'}>
            {ribbons.map((r) => (
                <g key={r.key} className={`flow-ribbon${r.hot ? ' is-hot' : ''}`}>
                    <path d={r.d} strokeWidth={r.w} />
                    <text x={r.lx} y={r.ly} textAnchor="middle">{r.count.toLocaleString()}</text>
                </g>
            ))}
            {ids.map((id, i) => (
                <g key={id} className="flow-node" transform={`translate(${x(i) - NODE_W / 2} ${CY - NODE_H / 2})`}>
                    <rect width={NODE_W} height={NODE_H} rx="10" />
                    <text className="flow-node-name" x="16" y="27">{short(name(id))}</text>
                    <circle className={`flow-led${live.has(String(id)) ? ' is-live' : ''}`} cx="22" cy="44" r="4" />
                    <text className="flow-node-sub" x="34" y="48">{live.has(String(id)) ? 'Live' : `Camera ${id}`}</text>
                </g>
            ))}
        </svg>
    );
}
