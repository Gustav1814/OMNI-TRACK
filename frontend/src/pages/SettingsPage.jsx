/**
 * OmniTrack — Account, user management (admin) and appearance settings.
 * `embedded` renders the content without the page header and page wrapper,
 * for the System hub.
 */

import React, { useEffect, useState } from 'react';
import { Moon, Palette, Sun } from 'lucide-react';
import { useTheme } from '../contexts/ThemeContext';
import { PasswordPanel, SessionsPanel, UserManagementPanel } from '../components/AccountPanel';
import { ModuleHead } from '../components/ui';
import { apiErrorMessage, authAPI, tokenStore } from '../services/api';
import useUserRole from '../hooks/useUserRole';
import PageHeader from '../components/PageHeader';

const THEMES = [
    { id: 'light', label: 'Light', Icon: Sun },
    { id: 'dark', label: 'Dark', Icon: Moon },
];

const ROLE_PILL = { admin: 'pill-accent', operator: 'pill-info' };
const capitalise = (s) => (s ? `${s.charAt(0).toUpperCase()}${s.slice(1)}` : s);

const initials = (u) => String(u?.full_name || u?.username || '?')
    .split(/[\s._-]+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join('');

export default function SettingsPage({ embedded = false }) {
    const { theme, setTheme } = useTheme();
    const { canAdmin } = useUserRole();
    const [me, setMe] = useState(() => tokenStore.getUser());
    const [meError, setMeError] = useState(null);

    const loadMe = () => {
        setMeError(null);
        authAPI.me()
            .then((r) => { setMe(r.data); tokenStore.setUser(r.data); })
            .catch((e) => setMeError(apiErrorMessage(e, 'Could not load your account')));
    };

    useEffect(loadMe, []);

    const handle = [me?.username ? `@${me.username}` : null, me?.email].filter(Boolean).join(' · ');

    return (
        <div className={embedded ? 'adm-embedded' : 'adm-page'}>
            {!embedded && (
                <PageHeader
                    title="Account and settings"
                    subtitle={`Your account and sessions${canAdmin ? ', user access' : ''} and appearance.`}
                />
            )}

            <section className="panel adm-module adm-identity" aria-label="Signed in as">
                <div className="panel-body">
                    <span className="adm-avatar" aria-hidden="true">{me?.username ? initials(me) : '—'}</span>
                    <div className="adm-identity-copy">
                        <span className="ui-cell-label">Signed in as</span>
                        <h2 className="adm-identity-name">{me?.full_name || me?.username || (meError ? 'Account not loaded' : 'Loading account…')}</h2>
                        {handle && <p className="adm-identity-handle">{handle}</p>}
                        {meError && !me?.username && (
                            <div className="adm-embed-bar adm-load-error">
                                <span className="form-hint">{meError}</span>
                                <button type="button" className="btn btn-secondary btn-sm" onClick={loadMe}>Try again</button>
                            </div>
                        )}
                    </div>
                    <dl className="adm-identity-facts">
                        <div>
                            <dt>Role</dt>
                            <dd><span className={`pill ${ROLE_PILL[me?.role] || 'pill-neutral'}`}>{capitalise(me?.role) || '—'}</span></dd>
                        </div>
                        <div>
                            <dt>Member since</dt>
                            <dd className="mono">{me?.created_at ? new Date(me.created_at).toLocaleDateString() : '—'}</dd>
                        </div>
                        <div>
                            <dt>Account</dt>
                            <dd>
                                {me ? (
                                    <span className={`pill ${me.is_active === false ? 'pill-danger' : 'pill-success'}`}>
                                        {me.is_active === false ? 'Disabled' : 'Active'}
                                    </span>
                                ) : '—'}
                            </dd>
                        </div>
                    </dl>
                </div>
            </section>

            <div className="adm-account-grid">
                <PasswordPanel me={me} />
                <div className="adm-col">
                    <SessionsPanel />
                    <section className="panel adm-module">
                        <div className="panel-body">
                            <ModuleHead icon={Palette} title="Appearance" sub="Saved in this browser. Video tiles stay black in both themes." />
                            <div className="adm-row">
                                <div className="adm-row-label" id="theme-label">Theme</div>
                                <div className="seg adm-seg" role="group" aria-labelledby="theme-label">
                                    {THEMES.map(({ id, label, Icon }) => (
                                        <button key={id} type="button" aria-pressed={theme === id} onClick={() => setTheme(id)}>
                                            <Icon size={14} strokeWidth={1.75} /> {label}
                                        </button>
                                    ))}
                                </div>
                            </div>
                        </div>
                    </section>
                </div>
            </div>

            {canAdmin && <UserManagementPanel />}
        </div>
    );
}
