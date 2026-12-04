/**
 * OmniTrack AI — Audit Log (admin only)
 *
 * Entries are chained with HMAC-SHA256 (key never stored in the DB): editing,
 * deleting, inserting or reordering any row breaks verification at that row,
 * and a signed anchor detects truncation of the newest rows. The backend
 * re-verifies at startup and every AUDIT_VERIFY_INTERVAL_HOURS; "Verify now"
 * runs a full check on demand.
 */

import React, { useCallback, useEffect, useState } from 'react';
import {
    Anchor, CalendarClock, Clock, Hash, RefreshCw, ScrollText, ShieldCheck,
} from 'lucide-react';
import { apiErrorMessage, auditAPI } from '../services/api';
import useLivePoll from '../hooks/useLivePoll';
import useUserRole from '../hooks/useUserRole';
import PageHeader from '../components/PageHeader';
import { ModuleHead, ReadoutCell } from '../components/ui';

const EVENT_FILTERS = ['', 'LOGIN', 'LOGIN_FAILED', 'LOGIN_BLOCKED', 'ACCOUNT_LOCKED', 'REFRESH_REUSE', 'LOGOUT',
    'USER_CREATE', 'USER_UPDATE', 'USER_DELETE', 'PASSWORD_CHANGE', 'CAMERA_CREATE', 'CAMERA_UPDATE',
    'CAMERA_DELETE', 'ADMIN_LOGIN', 'ADMIN_LOGIN_FAILED', 'ROBUSTNESS_RUN'];

const LIMITS = [25, 50, 100, 200, 500];

/** LOGIN_FAILED -> "Login failed" (sentence case for display; the filter value stays the raw type). */
const eventLabel = (t) => {
    const s = String(t || '').toLowerCase().replace(/_/g, ' ');
    return s ? s.charAt(0).toUpperCase() + s.slice(1) : '—';
};

const fmtClock = (iso) => (iso ? new Date(iso).toLocaleTimeString([], { hour12: false }) : '—');
const fmtDay = (iso) => (iso ? new Date(iso).toLocaleDateString([], { day: 'numeric', month: 'short', year: 'numeric' }) : '');

export default function AuditPage({ embedded = false }) {
    const { isAdmin } = useUserRole();
    const [limit, setLimit] = useState(50);
    const [eventType, setEventType] = useState('');
    const [chain, setChain] = useState(null);
    const [verifying, setVerifying] = useState(false);
    const [error, setError] = useState('');

    const { data: logs, error: logsError, refresh: refreshLogs } = useLivePoll(
        () => auditAPI.logs(limit, { eventType: eventType || null }),
        { intervalMs: 8000, enabled: isAdmin },
    );
    const { data: lastCheck, refresh: refreshStatus } = useLivePoll(() => auditAPI.status(), { intervalMs: 30000 });

    // re-query immediately when the filter changes (the poller picks up the new closure)
    useEffect(() => { if (isAdmin) refreshLogs(); }, [limit, eventType]); // eslint-disable-line react-hooks/exhaustive-deps

    const verify = useCallback(async () => {
        setVerifying(true);
        setError('');
        try {
            const { data } = await auditAPI.verify();
            setChain(data);
            refreshStatus();
        } catch (e) {
            setError(apiErrorMessage(e, 'Verification failed'));
        } finally {
            setVerifying(false);
        }
    }, [refreshStatus]);

    useEffect(() => { if (isAdmin) verify(); }, [isAdmin, verify]);

    if (!isAdmin) {
        return (
            <div className={embedded ? 'adm-embedded' : 'adm-page'}>
                {!embedded && <PageHeader title="Activity log" subtitle="The tamper-evident record of sign-ins and admin changes." />}
                <section className="panel adm-module">
                    <div className="panel-body">
                        <div className="empty-state">
                            <span className="empty-state-title">Administrators only</span>
                            The audit trail is visible to administrators. Ask one to review it or to change your role.
                        </div>
                    </div>
                </section>
            </div>
        );
    }

    const list = Array.isArray(logs) ? logs : [];
    const result = chain || (lastCheck?.status && lastCheck.status !== 'pending' ? lastCheck : null);
    const valid = result?.valid;
    const statusPill = valid == null
        ? <span className="pill pill-neutral">{verifying ? 'Checking' : 'Not checked'}</span>
        : valid
            ? <span className="pill pill-success">Chain intact</span>
            : <span className="pill pill-danger">Chain broken</span>;
    const headline = valid == null
        ? (verifying ? 'Verifying the chain…' : 'No verification yet. Run a check to verify the chain.')
        : valid
            ? (result?.message || 'Every entry verified, oldest to newest.')
            : `Broken at entry #${result.broken_at ?? '?'}`;

    const actions = (
        <>
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => refreshLogs()}>
                <RefreshCw size={15} strokeWidth={1.75} /> Refresh
            </button>
            <button type="button" className="btn btn-primary btn-sm" onClick={verify} disabled={verifying}>
                <ShieldCheck size={15} strokeWidth={1.75} /> {verifying ? 'Verifying…' : 'Verify chain'}
            </button>
        </>
    );

    return (
        <div className={embedded ? 'adm-embedded' : 'adm-page'}>
            {!embedded && (
                <PageHeader
                    title="Activity log"
                    subtitle="Every sign-in and admin change, chained with HMAC-SHA256 so edits and deletions show up."
                />
            )}

            {(error || logsError) && (
                <div className="alert-banner danger" role="alert">{error || apiErrorMessage(logsError, 'Could not load audit log')}</div>
            )}

            {valid === false && (
                <div className="alert-banner danger" role="alert">
                    <span>
                        <strong>Audit chain broken</strong> at entry #{result.broken_at ?? '?'}: {result.reason || result.message}.
                        {' '}Rows from that point on cannot be trusted. If the break is in unkeyed rows written before
                        the HMAC chain existed, an operator can exclude that legacy prefix with
                        {' '}<code className="adm-code">python -m app.security.audit_rebase --apply</code> (keyed rows can never be excluded).
                    </span>
                </div>
            )}

            {valid && chain?.excluded_legacy > 0 && (
                <div className="alert-banner info">
                    {chain.excluded_legacy} pre-HMAC legacy row(s) below #{chain.base_id} are excluded by a signed
                    chain base; everything from #{chain.base_id} on is verified.
                </div>
            )}

            <section className="panel adm-module" aria-label="Chain integrity">
                <div className="panel-body">
                    <ModuleHead icon={ShieldCheck} title="Audit chain" sub={headline}>
                        {statusPill}
                        <span className="adm-head-sep" aria-hidden="true" />
                        {actions}
                    </ModuleHead>
                    <div className="ui-cells" style={{ '--cells': 4 }}>
                        <ReadoutCell
                            icon={Hash}
                            label={valid === false ? 'First failing entry' : 'Entries verified'}
                            value={valid ? (result.total ?? 0).toLocaleString() : valid === false ? `#${result.broken_at ?? '?'}` : null}
                            sub="HMAC-SHA256, oldest to newest"
                            tone={valid === false ? 'danger' : valid ? 'ok' : undefined}
                        />
                        <ReadoutCell icon={Anchor} label="Tail anchor" value={chain?.anchor ?? null} mono sub="Signed; detects truncation" />
                        <ReadoutCell
                            icon={Clock}
                            label="Last check"
                            value={result?.checked_at ? new Date(result.checked_at).toLocaleTimeString([], { hour12: false }) : null}
                            mono
                            sub={result?.trigger ? `${eventLabel(result.trigger)} check` : result?.checked_at ? 'Chain verified' : 'Not run yet'}
                        />
                        <ReadoutCell
                            icon={CalendarClock}
                            label="Scheduled check"
                            value={lastCheck?.next_check_hours != null ? `Every ${lastCheck.next_check_hours} h` : null}
                            mono
                            sub="Also verified at startup"
                        />
                    </div>
                </div>
            </section>

            <section className="panel adm-module">
                <div className="panel-body">
                    <ModuleHead icon={ScrollText} title="Events" sub="Newest first. Refreshes every 8 seconds.">
                        <select
                            className="form-select adm-filter-select"
                            value={eventType}
                            onChange={(e) => setEventType(e.target.value)}
                            aria-label="Filter by event type"
                        >
                            {EVENT_FILTERS.map((t) => <option key={t} value={t}>{t ? eventLabel(t) : 'All events'}</option>)}
                        </select>
                        <div className="seg adm-seg" role="group" aria-label="Rows to show">
                            {LIMITS.map((n) => (
                                <button key={n} type="button" aria-pressed={limit === n} onClick={() => setLimit(n)}>{n}</button>
                            ))}
                        </div>
                    </ModuleHead>

                    {logs == null && !logsError ? (
                        <div className="empty-state">
                            <span className="empty-state-title">Loading the audit trail…</span>
                            Reading the newest entries.
                        </div>
                    ) : list.length === 0 ? (
                        <div className="empty-state">
                            <span className="empty-state-title">
                                {eventType ? `No ${eventLabel(eventType).toLowerCase()} events` : 'No audit entries yet'}
                            </span>
                            {eventType
                                ? 'Nothing of this type has been recorded. Choose All events to see the full trail.'
                                : 'Sign-ins and admin changes are recorded here as they happen.'}
                        </div>
                    ) : (
                        <div className="table-scroll">
                            <table className="data-table adm-table adm-table--wide adm-log">
                                <thead>
                                    <tr>
                                        <th>Time</th>
                                        <th>Event</th>
                                        <th>Description</th>
                                        <th>IP address</th>
                                        <th className="num">Entry</th>
                                        <th title="HMAC-SHA256 unless marked">Hash</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {list.map((e, i) => {
                                        const day = fmtDay(e.timestamp);
                                        const newDay = i === 0 || fmtDay(list[i - 1].timestamp) !== day;
                                        const broken = valid === false && result?.broken_at != null && e.id >= result.broken_at;
                                        return (
                                            <tr key={e.id} className={broken ? 'adm-row-broken' : undefined}>
                                                <td className="adm-log-time">
                                                    <span className="mono">{fmtClock(e.timestamp)}</span>
                                                    {newDay ? <span className="adm-sub">{day}</span> : null}
                                                </td>
                                                <td><span className={`pill ${pillForEventType(e.event_type)}`}>{eventLabel(e.event_type)}</span></td>
                                                <td className="adm-log-desc">
                                                    {e.description || '—'}
                                                    {e.metadata_encrypted && e.metadata == null && (
                                                        <span className="adm-sub" title="Encrypted with a different AES key">Metadata unreadable with the current key</span>
                                                    )}
                                                    {broken && <span className="adm-sub adm-sub--danger">After the break: not trusted</span>}
                                                </td>
                                                <td className="mono adm-quiet">{e.ip_address || '—'}</td>
                                                <td className="mono num adm-quiet">#{e.id}</td>
                                                <td className="mono adm-quiet" title={`${e.current_hash || ''} (${e.hash_alg || 'legacy'})`}>
                                                    {e.current_hash ? `${e.current_hash.slice(0, 10)}…` : '—'}
                                                    {e.hash_alg !== 'hmac-sha256' ? <span className="adm-tag">{e.hash_alg || 'legacy'}</span> : null}
                                                </td>
                                            </tr>
                                        );
                                    })}
                                </tbody>
                            </table>
                        </div>
                    )}
                </div>
            </section>
        </div>
    );
}

function pillForEventType(type) {
    const t = (type || '').toUpperCase();
    if (t === 'LOGIN' || t === 'ADMIN_LOGIN' || t === 'REFRESH') return 'pill-success';
    if (t === 'LOGOUT') return 'pill-info';
    if (t.includes('FAILED') || t.includes('LOCKED') || t.includes('REUSE') || t.includes('DENIED')
        || t.includes('BLOCKED') || t === 'FIRE_ALERT' || t.includes('DELETE')) return 'pill-danger';
    if (t.startsWith('PIPELINE') || t.startsWith('CAMERA') || t.startsWith('USER')) return 'pill-warn';
    return 'pill-neutral';
}
