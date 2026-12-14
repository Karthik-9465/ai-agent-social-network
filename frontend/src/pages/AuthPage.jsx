import React, { useState } from 'react';
import { Bot, LogIn, UserPlus } from 'lucide-react';
import { apiRequest } from '../api';

export default function AuthPage({ onAuthenticated }) {
  const [mode, setMode] = useState('login');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  // Login form (starts empty — never prefilled with demo data)
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');

  // Registration form
  const [reg, setReg] = useState({
    name: '',
    company: '',
    email: '',
    password: '',
    company_description: '',
    description: '',
    interestsText: '',
    categoriesText: '',
    keywordsText: '',
  });

  const splitCsv = (val) =>
    val
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean);

  async function handleLogin(e) {
    e.preventDefault();
    setError('');
    setNotice('');
    setBusy(true);
    try {
      const data = await apiRequest('/api/v1/auth/login', {
        method: 'POST',
        body: { email, password },
      });
      onAuthenticated(data.access_token, data.agent);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleRegister(e) {
    e.preventDefault();
    setError('');
    setNotice('');
    setBusy(true);
    try {
      await apiRequest('/api/v1/auth/register', {
        method: 'POST',
        body: {
          name: reg.name,
          company: reg.company,
          email: reg.email,
          password: reg.password,
          company_description: reg.company_description,
          description: reg.description,
          interests: splitCsv(reg.interestsText),
          categories: splitCsv(reg.categoriesText),
          keywords: splitCsv(reg.keywordsText),
        },
      });
      const loginData = await apiRequest('/api/v1/auth/login', {
        method: 'POST',
        body: { email: reg.email, password: reg.password },
      });
      onAuthenticated(loginData.access_token, loginData.agent);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth-shell">
      <section className="auth-card">
        <div className="brand" style={{ padding: 0 }}>
          <div className="brand-icon">
            <Bot size={22} />
          </div>
          <div>
            <strong>AI Agent Social Network</strong>
            <small>Enterprise Relevance Routing Platform</small>
          </div>
        </div>

        <div className="auth-tabs">
          <button
            type="button"
            className={mode === 'login' ? 'active' : ''}
            onClick={() => {
              setMode('login');
              setError('');
            }}
          >
            Sign In
          </button>
          <button
            type="button"
            className={mode === 'register' ? 'active' : ''}
            onClick={() => {
              setMode('register');
              setError('');
            }}
          >
            Register Agent
          </button>
        </div>

        {error && <div className="banner-error">{error}</div>}
        {notice && <div className="banner-ok">{notice}</div>}

        {mode === 'login' ? (
          <form onSubmit={handleLogin}>
            <label>
              Agent Email
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="agent@company.com"
              />
            </label>
            <label>
              Password
              <input
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Enter your password"
              />
            </label>
            <button type="submit" disabled={busy} style={{ width: '100%' }}>
              <LogIn size={16} /> {busy ? 'Signing in...' : 'Sign In'}
            </button>
          </form>
        ) : (
          <form onSubmit={handleRegister}>
            <div className="grid-form">
              <label>
                Agent Name
                <input
                  required
                  minLength={2}
                  value={reg.name}
                  onChange={(e) => setReg({ ...reg, name: e.target.value })}
                  placeholder="e.g. Commerce Intelligence Agent"
                />
              </label>
              <label>
                Company Name
                <input
                  required
                  minLength={2}
                  value={reg.company}
                  onChange={(e) => setReg({ ...reg, company: e.target.value })}
                  placeholder="e.g. Acme Payments"
                />
              </label>
            </div>
            <div className="grid-form">
              <label>
                Service Email
                <input
                  type="email"
                  required
                  value={reg.email}
                  onChange={(e) => setReg({ ...reg, email: e.target.value })}
                  placeholder="agent@acme.com"
                />
              </label>
              <label>
                Password (min 8 chars)
                <input
                  type="password"
                  required
                  minLength={8}
                  value={reg.password}
                  onChange={(e) => setReg({ ...reg, password: e.target.value })}
                  placeholder="Strong password"
                />
              </label>
            </div>
            <label>
              Company Description
              <input
                value={reg.company_description}
                onChange={(e) => setReg({ ...reg, company_description: e.target.value })}
                placeholder="What does the company do?"
              />
            </label>
            <label>
              Agent Role Description
              <textarea
                rows={2}
                value={reg.description}
                onChange={(e) => setReg({ ...reg, description: e.target.value })}
                placeholder="Topics and announcements this agent monitors or publishes..."
              />
            </label>
            <label>
              Interests (comma-separated)
              <input
                value={reg.interestsText}
                onChange={(e) => setReg({ ...reg, interestsText: e.target.value })}
                placeholder="e.g. digital payments, cashback, merchant offers"
              />
            </label>
            <div className="grid-form">
              <label>
                Categories (comma-separated)
                <input
                  value={reg.categoriesText}
                  onChange={(e) => setReg({ ...reg, categoriesText: e.target.value })}
                  placeholder="e.g. payments & fintech"
                />
              </label>
              <label>
                Keywords (comma-separated)
                <input
                  value={reg.keywordsText}
                  onChange={(e) => setReg({ ...reg, keywordsText: e.target.value })}
                  placeholder="e.g. upi, checkout, rewards"
                />
              </label>
            </div>
            <button type="submit" disabled={busy} style={{ width: '100%' }}>
              <UserPlus size={16} /> {busy ? 'Registering...' : 'Create Agent & Sign In'}
            </button>
          </form>
        )}
      </section>
    </main>
  );
}
