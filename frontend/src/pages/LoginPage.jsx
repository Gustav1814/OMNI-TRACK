/**
 * OmniTrack AI — Login Page
 * Calls POST /api/auth/login, persists access+refresh JWT, caches /auth/me.
 */

import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { apiErrorMessage, authAPI, tokenStore } from '../services/api';
import { ArrowRight, Lock, User } from 'lucide-react';
import BrandMark from '../components/BrandMark';

const FACTS = ['JWT sessions', 'AES-256-GCM at rest', 'HMAC audit chain'];

/** Static brand panel shared by sign-in and sign-up: a camera viewfinder. No live data. */
export function AuthBrand() {
    return (
        <aside className="auth-brand vf vf--on-media" aria-label="OmniTrack">
            <div className="auth-thirds" aria-hidden="true"><i /><i /><i /><i /></div>
            <svg className="auth-reticle" viewBox="0 0 120 120" aria-hidden="true" focusable="false">
                <path
                    d="M110.46 72.58A52 52 0 0 1 72.58 110.46 M47.42 110.46A52 52 0 0 1 9.54 72.58 M9.54 47.42A52 52 0 0 1 47.42 9.54 M72.58 9.54A52 52 0 0 1 110.46 47.42"
                    fill="none" stroke="currentColor" strokeWidth="1.2"
                />
                <circle cx="60" cy="60" r="36" fill="none" stroke="currentColor" strokeOpacity="0.6" strokeWidth="0.4" strokeDasharray="1 2" />
                <path d="M60 50v-6M60 70v6M50 60h-6M70 60h6" stroke="currentColor" strokeWidth="0.6" />
            </svg>
            <div className="osd-strip auth-osd" aria-hidden="true">
                <span><i className="auth-osd-mark" /><strong>OmniTrack</strong></span>
                <span>Retail video analytics</span>
            </div>

            <div className="auth-hero">
                <BrandMark className="auth-mark" />
                <p className="auth-wordmark">OmniTrack</p>
                <p className="auth-tagline">
                    Store analytics from the cameras you already run: who comes in, where they go, how long they wait.
                </p>
            </div>

            <ul className="auth-facts" aria-label="Security">
                {FACTS.map((f) => <li key={f}><i aria-hidden="true" />{f}</li>)}
            </ul>
        </aside>
    );
}

/** Text input with a leading icon, in the auth card. */
export function AuthField({ id, label, icon: Icon, hint, hintId, children }) {
    return (
        <div className="form-group">
            <label className="form-label" htmlFor={id}>{label}</label>
            <div className="auth-field">
                {Icon ? <Icon size={16} strokeWidth={1.8} aria-hidden /> : null}
                {children}
            </div>
            {hint ? <span className="form-hint" id={hintId}>{hint}</span> : null}
        </div>
    );
}

export default function LoginPage({ onLogin }) {
    const [username, setUsername] = useState('');
    const [password, setPassword] = useState('');
    const [error, setError] = useState('');
    const [loading, setLoading] = useState(false);
    const navigate = useNavigate();

    const handleSubmit = async (e) => {
        e.preventDefault();
        setError('');
        setLoading(true);
        try {
            const res = await authAPI.login(username.trim(), password);
            const { access_token, refresh_token } = res.data || {};
            if (!access_token) throw new Error('No access token returned');
            tokenStore.set(access_token, refresh_token);
            // Best-effort: cache the profile so the UI can show username/role.
            try {
                const me = await authAPI.me();
                tokenStore.setUser(me.data);
            } catch { /* profile cache is optional */ }
            onLogin && onLogin();
            navigate('/');
        } catch (err) {
            const status = err?.response?.status;
            if (status === 401) setError('Invalid username or password.');
            else if (status === 403) setError('Account is inactive.');
            else setError(apiErrorMessage(err, 'Login failed — is the backend reachable?'));
        } finally {
            setLoading(false);
        }
    };

    return (
        <div className="auth">
            <AuthBrand />
            <main className="auth-main">
                <div className="auth-card">
                    <div className="auth-card-head">
                        <BrandMark className="auth-card-mark" />
                        <div>
                            <h1 className="auth-title">Sign in</h1>
                            <p className="auth-sub">Use the account your administrator gave you.</p>
                        </div>
                    </div>

                    {error && <div className="alert-banner danger" role="alert">{error}</div>}

                    <form className="auth-form" onSubmit={handleSubmit}>
                        <AuthField id="login-username" label="Username" icon={User}>
                            <input
                                id="login-username"
                                className="form-input"
                                type="text"
                                autoComplete="username"
                                value={username}
                                onChange={(e) => setUsername(e.target.value)}
                                required
                            />
                        </AuthField>
                        <AuthField id="login-password" label="Password" icon={Lock}>
                            <input
                                id="login-password"
                                className="form-input"
                                type="password"
                                autoComplete="current-password"
                                value={password}
                                onChange={(e) => setPassword(e.target.value)}
                                required
                            />
                        </AuthField>
                        <button
                            className="btn btn-primary btn-lg btn-block auth-submit"
                            type="submit"
                            disabled={loading || !username || !password}
                        >
                            {loading ? 'Signing in…' : <>Sign in <ArrowRight size={16} strokeWidth={2} aria-hidden /></>}
                        </button>
                    </form>

                    <p className="auth-foot">
                        No account yet? <Link to="/register">Create one</Link>
                    </p>
                </div>
            </main>
        </div>
    );
}
