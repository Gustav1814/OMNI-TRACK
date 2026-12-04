/**
 * OmniTrack AI — Security
 *
 * 1. The access controls this deployment enforces (GET /api/security/posture).
 * 2. Adversarial robustness of the real person detector: ART FGSM + PGD
 *    (L-inf, untargeted) on a COCO val2017 person subset, scored as person
 *    AP@0.5 — GET /api/security/robustness, POST /api/security/robustness/run (admin).
 * The audit-chain status lives on the Activity log only. Nothing here is
 * simulated: with no report on disk the page says so.
 *
 * `embedded` renders the content without the page header and page wrapper,
 * for the System hub.
 */

import React, { useState } from 'react';
import {
    Clock, Crosshair, FlaskConical, HardDrive, KeyRound, Lock, Play, RefreshCw, ShieldCheck,
} from 'lucide-react';
import { apiErrorMessage, systemAPI } from '../services/api';
import useLivePoll from '../hooks/useLivePoll';
import useUserRole from '../hooks/useUserRole';
import PageHeader from '../components/PageHeader';
import { ModuleHead, ReadoutCell } from '../components/ui';

const pct = (v) => (v == null || Number.isNaN(v) ? '—' : `${(v * 100).toFixed(1)}%`);
const ap = (v) => (v == null || Number.isNaN(v) ? '—' : Number(v).toFixed(3));

// Read from GET /api/security/posture: the values this backend actually runs with.
function postureItems(p) {
    if (!p) return [];
    const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;
    return [
        { icon: Clock, label: 'Access token', value: `${p.access_token_minutes} min`, sub: `Signed JWT (${p.jwt_algorithm})` },
        { icon: RefreshCw, label: 'Refresh token', value: plural(p.refresh_token_days, 'day', 'days'), sub: 'Rotated; reuse revokes the session' },
        { icon: Lock, label: 'Lockout', value: plural(p.login_max_failures, 'failure', 'failures'), sub: `${p.login_lockout_minutes} min lock, plus a per-IP rate limit` },
        { icon: HardDrive, label: 'At rest', value: p.encryption_at_rest || 'Not configured', sub: 'Face crops, snapshots, audit metadata' },
    ];
}

export default function SecurityPage({ embedded = false }) {
    const { canAdmin } = useUserRole();
    const { data: status, refresh } = useLivePoll(() => systemAPI.robustness(), { intervalMs: 10000 });
    const { data: posture, error: postureError } = useLivePoll(() => systemAPI.securityPosture(), { intervalMs: 60000 });
    const [params, setParams] = useState({ images: 10, eps255: 8, pgd_steps: 10 });
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState(null);

    const job = status?.job || {};
    const running = job.status === 'running' || job.status === 'queued';
    const report = status?.report?.status === 'completed' ? status.report : null;

    const run = async () => {
        setBusy(true); setError(null);
        try {
            await systemAPI.runRobustness({ images: params.images, eps: params.eps255 / 255, pgd_steps: params.pgd_steps });
            refresh();
        } catch (e) {
            setError(apiErrorMessage(e, 'Could not start the evaluation'));
        } finally { setBusy(false); }
    };

    return (
        <div className={embedded ? 'adm-embedded' : 'adm-page'}>
            {!embedded && (
                <PageHeader
                    title="Security"
                    subtitle="How access is controlled and how well the person detector holds up under attack."
                />
            )}

            <section className="panel adm-module" aria-label="Access controls">
                <div className="panel-body">
                    <ModuleHead
                        icon={ShieldCheck}
                        title="Access controls"
                        sub="Deny by default: every change needs the admin role. The backend checks the role on every request; the navigation only mirrors it."
                    >
                        <span className={`pill ${posture ? 'pill-success' : postureError ? 'pill-warn' : 'pill-neutral'}`}>
                            {posture ? 'Enforced' : postureError ? 'Not readable' : 'Reading'}
                        </span>
                    </ModuleHead>
                    {postureError && !posture ? (
                        <div className="alert-banner warning" role="status">Could not read the live security settings from the API.</div>
                    ) : (
                        <div className="ui-cells" style={{ '--cells': 4 }}>
                            {posture
                                ? postureItems(posture).map((m) => (
                                    <ReadoutCell key={m.label} icon={m.icon} label={m.label} value={m.value} sub={m.sub} />
                                ))
                                : ['Access token', 'Refresh token', 'Lockout', 'At rest'].map((l) => (
                                    <ReadoutCell key={l} icon={KeyRound} label={l} value={null} sub="Reading the live setting" />
                                ))}
                        </div>
                    )}
                </div>
            </section>

            <div className="adm-grid-wide">
                <section className="panel adm-module">
                    <div className="panel-body">
                        <ModuleHead
                            icon={Crosshair}
                            title="Adversarial robustness"
                            sub={status?.method || 'ART FGSM and PGD against the deployed person detector.'}
                        >
                            {report && <span className="count-badge">{new Date(report.created_at).toLocaleDateString()}</span>}
                        </ModuleHead>
                        {!report ? (
                            <div className="empty-state">
                                <span className="empty-state-title">No robustness report yet</span>
                                {status?.report?.reason ? `${status.report.reason}. ` : ''}
                                {canAdmin
                                    ? 'Run an evaluation to measure person AP@0.5 on clean and attacked COCO images.'
                                    : 'An administrator can run one from this page.'}
                            </div>
                        ) : (
                            <>
                                <div className="ui-cells" style={{ '--cells': 3 }}>
                                    <ReadoutCell label="Clean AP@0.5" value={ap(report.clean?.ap50)} sub={`Recall ${pct(report.clean?.recall)}`} />
                                    <ReadoutCell
                                        label={`FGSM ${report.fgsm?.linf_255}/255`}
                                        value={ap(report.fgsm?.ap50)}
                                        sub={`Drop ${report.fgsm?.drop?.rel_pct ?? '—'}%`}
                                    />
                                    <ReadoutCell
                                        label={`PGD-${report.params?.pgd_steps} ${report.pgd?.linf_255}/255`}
                                        value={ap(report.pgd?.ap50)}
                                        sub={`Drop ${report.pgd?.drop?.rel_pct ?? '—'}%`}
                                        tone="danger"
                                    />
                                </div>
                                <dl className="adm-kv adm-kv--spaced">
                                    <dt>Model</dt><dd>{`${report.model} at ${report.imgsz} px on ${report.device}`}</dd>
                                    <dt>Dataset</dt>
                                    <dd className="num">{`${report.dataset?.images} COCO val2017 images, ${report.dataset?.person_boxes} person boxes`}</dd>
                                    <dt>Metric</dt><dd>{report.metric}</dd>
                                    {Object.entries(report.defences || {}).map(([name, d]) => (
                                        <React.Fragment key={name}>
                                            <dt>Defence: {name.replace('_', ' ')}</dt>
                                            <dd className="num mono">{`Clean ${ap(d.clean?.ap50)} · FGSM ${ap(d.fgsm?.ap50)} · PGD ${ap(d.pgd?.ap50)}`}</dd>
                                        </React.Fragment>
                                    ))}
                                    <dt>Run</dt>
                                    <dd className="num">{`ART ${report.art_version}, ${report.timing?.total_seconds} s, ${new Date(report.created_at).toLocaleString()}`}</dd>
                                </dl>
                                {(report.notes || []).length > 0 && (
                                    <ul className="adm-detail-notes">
                                        {report.notes.map((n) => <li key={n}>{n}</li>)}
                                    </ul>
                                )}
                            </>
                        )}
                    </div>
                </section>

                <section className="panel adm-module">
                    <div className="panel-body">
                        <ModuleHead icon={FlaskConical} title="Run an evaluation" sub="Admins only. A CPU run takes several minutes.">
                            {running ? <span className="pill pill-warn">{capitalise(job.status)}</span> : null}
                        </ModuleHead>
                        {status && !status.art_available && (
                            <div className="alert-banner danger adm-gap-b" role="alert">
                                The adversarial-robustness-toolbox package is not installed in the backend environment.
                            </div>
                        )}
                        <div className="adm-form-stack">
                            <NumInput id="rb-images" label="COCO images" value={params.images} min={2} max={200}
                                onChange={(v) => setParams({ ...params, images: v })} />
                            <NumInput id="rb-eps" label="Epsilon (out of 255)" value={params.eps255} min={1} max={25}
                                onChange={(v) => setParams({ ...params, eps255: v })} />
                            <NumInput id="rb-steps" label="PGD steps" value={params.pgd_steps} min={1} max={50}
                                onChange={(v) => setParams({ ...params, pgd_steps: v })} />
                            <button type="button" className="btn btn-primary btn-block" onClick={run}
                                disabled={!canAdmin || busy || running || !status?.art_available}>
                                <Play size={16} strokeWidth={1.75} />
                                {running ? `Evaluation ${job.status}…` : busy ? 'Starting…' : 'Run evaluation'}
                            </button>
                            {job.status === 'failed' && <div className="alert-banner danger" role="alert">Last run failed: {job.error}</div>}
                            {error && <div className="alert-banner danger" role="alert">{error}</div>}
                        </div>
                    </div>
                </section>
            </div>
        </div>
    );
}

const capitalise = (s) => (s ? `${s.charAt(0).toUpperCase()}${s.slice(1)}` : s);

function NumInput({ id, label, value, onChange, min, max }) {
    return (
        <div className="form-group adm-num">
            <div className="adm-num-head">
                <label className="form-label" htmlFor={id}>{label}</label>
                <span className="form-hint">{min} to {max}</span>
            </div>
            <input id={id} className="form-input num" type="number" value={value} min={min} max={max}
                onChange={(e) => onChange(Math.max(min, Math.min(max, Number(e.target.value) || min)))} />
        </div>
    );
}
