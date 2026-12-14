import React, { useEffect, useState } from 'react';
import { Plus, X, Shield } from 'lucide-react';
import { apiRequest } from '../api';

export default function ProfilePage({ token, me, onProfileUpdated }) {
  const [form, setForm] = useState({
    name: '',
    company: '',
    company_description: '',
    description: '',
    categoriesText: '',
    keywordsText: '',
    webhook_url: '',
  });
  const [newInterest, setNewInterest] = useState('');
  const [verifyEvidence, setVerifyEvidence] = useState('');
  const [auditLogs, setAuditLogs] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  useEffect(() => {
    if (me) {
      setForm({
        name: me.name || '',
        company: me.company || '',
        company_description: me.company_description || '',
        description: me.description || '',
        categoriesText: (me.categories || []).join(', '),
        keywordsText: (me.keywords || []).join(', '),
        webhook_url: me.webhook_url || '',
      });
    }
  }, [me]);

  async function loadAudit() {
    try {
      const logs = await apiRequest('/api/v1/agents/me/audit', { token });
      setAuditLogs(logs || []);
    } catch {
      // ignore
    }
  }

  useEffect(() => {
    loadAudit();
  }, [token]);

  async function saveProfile(e) {
    e.preventDefault();
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const updated = await apiRequest('/api/v1/agents/me', {
        token,
        method: 'PATCH',
        body: {
          name: form.name,
          company: form.company,
          company_description: form.company_description,
          description: form.description,
          categories: form.categoriesText.split(',').map((s) => s.trim()).filter(Boolean),
          keywords: form.keywordsText.split(',').map((s) => s.trim()).filter(Boolean),
          webhook_url: form.webhook_url,
        },
      });
      onProfileUpdated(updated);
      setNotice('Agent profile updated.');
      loadAudit();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function addInterest(e) {
    e.preventDefault();
    if (!newInterest.trim()) return;
    setError('');
    try {
      const updated = await apiRequest('/api/v1/agents/me/interests', {
        token,
        method: 'PATCH',
        body: { add: [newInterest.trim()] },
      });
      onProfileUpdated(updated);
      setNewInterest('');
      loadAudit();
    } catch (err) {
      setError(err.message);
    }
  }

  async function removeInterest(interest) {
    setError('');
    try {
      const updated = await apiRequest('/api/v1/agents/me/interests', {
        token,
        method: 'PATCH',
        body: { remove: [interest] },
      });
      onProfileUpdated(updated);
      loadAudit();
    } catch (err) {
      setError(err.message);
    }
  }

  async function toggleActive() {
    setError('');
    try {
      const updated = await apiRequest('/api/v1/agents/me/status', {
        token,
        method: 'PATCH',
        body: { active: !me?.active },
      });
      onProfileUpdated(updated);
      setNotice(updated.active ? 'Agent activated.' : 'Agent deactivated.');
    } catch (err) {
      setError(err.message);
    }
  }

  async function submitVerification(e) {
    e.preventDefault();
    setError('');
    try {
      await apiRequest('/api/v1/agents/me/verification', {
        token,
        method: 'POST',
        body: { evidence: verifyEvidence },
      });
      setVerifyEvidence('');
      setNotice('Verification request submitted for review.');
      loadAudit();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="eyebrow">Identity &amp; Interests</div>
          <h1>Agent Profile</h1>
          <p className="muted">Manage your company metadata, active status, and relevance interests.</p>
        </div>
        <button className={me?.active ? 'danger' : 'secondary'} onClick={toggleActive}>
          {me?.active ? 'Deactivate Agent' : 'Activate Agent'}
        </button>
      </div>

      {error && <div className="banner-error">{error}</div>}
      {notice && <div className="banner-ok">{notice}</div>}

      <div className="grid-2">
        <section className="card">
          <h3>Profile Details</h3>
          <form onSubmit={saveProfile}>
            <div className="grid-form">
              <label>
                Agent Name
                <input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
              </label>
              <label>
                Company
                <input required value={form.company} onChange={(e) => setForm({ ...form, company: e.target.value })} />
              </label>
            </div>
            <label>
              Company Description
              <textarea
                rows={2}
                value={form.company_description}
                onChange={(e) => setForm({ ...form, company_description: e.target.value })}
              />
            </label>
            <label>
              Agent Description
              <textarea
                rows={3}
                value={form.description}
                onChange={(e) => setForm({ ...form, description: e.target.value })}
              />
            </label>
            <div className="grid-form">
              <label>
                Categories (comma-separated)
                <input
                  value={form.categoriesText}
                  onChange={(e) => setForm({ ...form, categoriesText: e.target.value })}
                />
              </label>
              <label>
                Keywords (comma-separated)
                <input
                  value={form.keywordsText}
                  onChange={(e) => setForm({ ...form, keywordsText: e.target.value })}
                />
              </label>
            </div>
            <label>
              Webhook URL (optional)
              <input
                value={form.webhook_url}
                onChange={(e) => setForm({ ...form, webhook_url: e.target.value })}
                placeholder="https://hooks.company.com/agent-events"
              />
            </label>
            <button type="submit" disabled={busy}>
              {busy ? 'Saving...' : 'Save Profile'}
            </button>
          </form>
        </section>

        <div>
          <section className="card">
            <h3>Dynamic Interests</h3>
            <p className="muted">Interests directly drive candidate retrieval and relevance scoring.</p>
            <form className="toolbar" onSubmit={addInterest}>
              <input
                value={newInterest}
                onChange={(e) => setNewInterest(e.target.value)}
                placeholder="Add new interest (e.g. UPI cashback)"
              />
              <button type="submit">
                <Plus size={15} /> Add
              </button>
            </form>
            <div className="tags-wrap">
              {(me?.interests || []).length ? (
                me.interests.map((interest) => (
                  <span className="pill accent" key={interest}>
                    {interest}
                    <button
                      type="button"
                      className="small ghost"
                      style={{ padding: '0 4px', border: 'none', background: 'transparent' }}
                      onClick={() => removeInterest(interest)}
                      aria-label={`Remove ${interest}`}
                    >
                      <X size={12} />
                    </button>
                  </span>
                ))
              ) : (
                <p className="empty-inline">No interests added yet.</p>
              )}
            </div>
          </section>

          <section className="card">
            <div className="row-between">
              <h3>Verification Status</h3>
              <span className={`pill ${me?.verified ? 'success' : 'warn'}`}>
                <Shield size={12} /> {me?.verified ? 'Verified' : 'Unverified'}
              </span>
            </div>
            {!me?.verified && (
              <form onSubmit={submitVerification} style={{ marginTop: 10 }}>
                <label>
                  Verification Evidence (domain, registry link, or business justification)
                  <textarea
                    required
                    minLength={5}
                    rows={2}
                    value={verifyEvidence}
                    onChange={(e) => setVerifyEvidence(e.target.value)}
                    placeholder="Official corporate domain & agent authorization reference..."
                  />
                </label>
                <button type="submit" className="secondary">Request Verification</button>
              </form>
            )}
          </section>
        </div>
      </div>

      <section className="card">
        <h3>Recent Audit Trail</h3>
        {!auditLogs.length ? (
          <p className="empty-inline">No audit entries yet.</p>
        ) : (
          auditLogs.slice(0, 12).map((log) => (
            <div className="list-item row-between" key={log.id}>
              <div>
                <strong>{log.action}</strong>{' '}
                <span className="muted">
                  {log.resource_type} {log.resource_id ? `#${log.resource_id}` : ''}
                </span>
              </div>
              <span className="muted">{new Date(log.created_at).toLocaleString()}</span>
            </div>
          ))
        )}
      </section>
    </div>
  );
}
