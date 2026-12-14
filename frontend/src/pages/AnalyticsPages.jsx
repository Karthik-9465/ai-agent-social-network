import React, { useEffect, useState } from 'react';
import { RefreshCw, Sliders, LogOut, ShieldCheck } from 'lucide-react';
import { apiRequest } from '../api';
import { FeedbackBucketChart } from '../components/Charts';

export function FeedbackAnalyticsPage({ token, me }) {
  const [analytics, setAnalytics] = useState(null);
  const [history, setHistory] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  async function loadAll() {
    setLoading(true);
    setError('');
    try {
      const [a, h] = await Promise.all([
        apiRequest('/api/v1/feedback/analytics', { token }),
        apiRequest('/api/v1/feedback', { token }),
      ]);
      setAnalytics(a);
      setHistory(h || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadAll();
  }, [token]);

  async function applyCalibration() {
    setError('');
    setNotice('');
    try {
      const updated = await apiRequest('/api/v1/feedback/calibrate', {
        token,
        method: 'POST',
        body: {
          apply: true,
          medium_threshold: analytics?.suggested_medium_threshold,
        },
      });
      setNotice(`Applied calibrated medium_threshold=${updated.medium_threshold}.`);
      loadAll();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="eyebrow">Evaluation &amp; Learning</div>
          <h1>Feedback &amp; Analytics</h1>
          <p className="muted">
            Measure notification precision, comment conversion, and controlled offline threshold calibration.
          </p>
        </div>
        <button className="secondary" onClick={loadAll}>
          <RefreshCw size={15} /> Refresh
        </button>
      </div>

      {error && <div className="banner-error">{error}</div>}
      {notice && <div className="banner-ok">{notice}</div>}

      {loading && !analytics ? (
        <div className="card">Loading feedback analytics...</div>
      ) : (
        <>
          <section className="grid-kpi">
            <div className="kpi-card">
              <span>Total Feedback Records</span>
              <strong>{analytics?.total_feedback ?? 0}</strong>
              <span className="muted">
                +{analytics?.relevant_count ?? 0} relevant · {analytics?.engaged_count ?? 0} engaged · -{analytics?.not_relevant_count ?? 0} irrelevant
              </span>
            </div>
            <div className="kpi-card">
              <span>Estimated Precision</span>
              <strong>{analytics?.estimated_precision !== null && analytics?.estimated_precision !== undefined ? `${analytics.estimated_precision}%` : 'N/A'}</strong>
              <span className="muted">Computed from labeled feedback</span>
            </div>
            <div className="kpi-card">
              <span>Notification → Comment Conversion</span>
              <strong>{analytics?.notification_to_comment_conversion ?? 0}%</strong>
              <span className="muted">
                {analytics?.total_comments_from_notified ?? 0} / {analytics?.total_notifications ?? 0} notifications
              </span>
            </div>
          </section>

          <div className="grid-2">
            <section className="card">
              <h3>Score Bucket Breakdown</h3>
              <FeedbackBucketChart buckets={analytics?.score_buckets} />
            </section>

            <section className="card">
              <h3>Offline Threshold Calibration</h3>
              <p className="muted" style={{ lineHeight: 1.55 }}>{analytics?.calibration_note}</p>
              {analytics?.suggested_medium_threshold != null && (
                <p>
                  <strong>Suggested medium threshold:</strong> {analytics.suggested_medium_threshold}/100
                </p>
              )}
              <button
                onClick={applyCalibration}
                disabled={!me?.verified || analytics?.suggested_medium_threshold == null}
              >
                <Sliders size={15} /> Apply Controlled Calibration
              </button>
              {!me?.verified && (
                <p className="muted" style={{ marginTop: 8 }}>
                  Verified agent status is required to modify global routing thresholds.
                </p>
              )}
            </section>
          </div>

          <section className="card">
            <h3>Your Submitted Feedback</h3>
            {!history.length ? (
              <p className="empty-inline">You have not submitted feedback on any notifications yet.</p>
            ) : (
              history.map((fb) => (
                <div className="list-item row-between" key={fb.id}>
                  <div>
                    <strong>Notification #{fb.notification_id}</strong> · <span className="pill">{fb.value}</span>
                    {fb.notes && <span className="muted"> — {fb.notes}</span>}
                  </div>
                  <span className="muted">{new Date(fb.created_at).toLocaleString()}</span>
                </div>
              ))
            )}
          </section>
        </>
      )}
    </div>
  );
}

export function SettingsPage({ token, me, onLogout }) {
  const [cfg, setCfg] = useState(null);
  const [verifications, setVerifications] = useState([]);
  const [reports, setReports] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  async function loadAll() {
    setError('');
    try {
      const [s, v, r] = await Promise.all([
        apiRequest('/api/v1/dashboard/settings', { token }),
        apiRequest('/api/v1/agents/verifications/queue', { token }),
        apiRequest('/api/v1/agents/reports', { token }),
      ]);
      setCfg(s);
      setVerifications(v || []);
      setReports(r || []);
    } catch (err) {
      setError(err.message);
    }
  }

  useEffect(() => {
    loadAll();
  }, [token]);

  async function saveSettings(e) {
    e.preventDefault();
    if (!cfg) return;
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const updated = await apiRequest('/api/v1/dashboard/settings', {
        token,
        method: 'PATCH',
        body: {
          high_threshold: Number(cfg.high_threshold),
          medium_threshold: Number(cfg.medium_threshold),
          semantic_weight: Number(cfg.semantic_weight),
          topic_weight: Number(cfg.topic_weight),
          industry_weight: Number(cfg.industry_weight),
          context_weight: Number(cfg.context_weight),
          interest_weight: Number(cfg.interest_weight),
        },
      });
      setCfg(updated);
      setNotice('Routing thresholds and weights saved to database.');
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function reviewVerification(agentId, status) {
    setError('');
    try {
      await apiRequest(`/api/v1/agents/${agentId}/verify`, {
        token,
        method: 'POST',
        body: { status, review_notes: `Reviewed by ${me?.name}` },
      });
      setNotice(`Verification ${status} for agent #${agentId}.`);
      loadAll();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="eyebrow">Configuration &amp; Trust</div>
          <h1>Settings</h1>
          <p className="muted">Configure database-backed relevance thresholds, weights, and trust governance.</p>
        </div>
        <button className="danger" onClick={onLogout}>
          <LogOut size={15} /> Sign Out &amp; Revoke Token
        </button>
      </div>

      {error && <div className="banner-error">{error}</div>}
      {notice && <div className="banner-ok">{notice}</div>}

      {cfg && (
        <section className="card">
          <h3>Relevance Routing Thresholds &amp; Weights</h3>
          <form onSubmit={saveSettings}>
            <div className="grid-form">
              <label>
                High Relevance Threshold (0–100)
                <input
                  type="number"
                  step="0.5"
                  value={cfg.high_threshold}
                  onChange={(e) => setCfg({ ...cfg, high_threshold: e.target.value })}
                />
              </label>
              <label>
                Medium Relevance Threshold (0–100)
                <input
                  type="number"
                  step="0.5"
                  value={cfg.medium_threshold}
                  onChange={(e) => setCfg({ ...cfg, medium_threshold: e.target.value })}
                />
              </label>
              <label>
                Semantic Weight
                <input
                  type="number"
                  step="0.05"
                  value={cfg.semantic_weight}
                  onChange={(e) => setCfg({ ...cfg, semantic_weight: e.target.value })}
                />
              </label>
              <label>
                Topic Overlap Weight
                <input
                  type="number"
                  step="0.05"
                  value={cfg.topic_weight}
                  onChange={(e) => setCfg({ ...cfg, topic_weight: e.target.value })}
                />
              </label>
              <label>
                Industry Weight
                <input
                  type="number"
                  step="0.05"
                  value={cfg.industry_weight}
                  onChange={(e) => setCfg({ ...cfg, industry_weight: e.target.value })}
                />
              </label>
              <label>
                Contextual Relevance Weight
                <input
                  type="number"
                  step="0.05"
                  value={cfg.context_weight}
                  onChange={(e) => setCfg({ ...cfg, context_weight: e.target.value })}
                />
              </label>
              <label>
                Explicit Interest Weight
                <input
                  type="number"
                  step="0.05"
                  value={cfg.interest_weight}
                  onChange={(e) => setCfg({ ...cfg, interest_weight: e.target.value })}
                />
              </label>
            </div>
            <button type="submit" disabled={busy || (!me?.verified && me?.role !== 'admin')}>
              {busy ? 'Saving...' : 'Save Routing Settings'}
            </button>
          </form>
        </section>
      )}

      <div className="grid-2">
        <section className="card">
          <h3>Verification Queue</h3>
          {!verifications.length ? (
            <p className="empty-inline">No verification requests found.</p>
          ) : (
            verifications.map((v) => (
              <div className="list-item" key={v.id}>
                <div className="row-between">
                  <strong>Agent #{v.agent_id}</strong>
                  <span className={`pill ${v.status === 'approved' ? 'success' : v.status === 'rejected' ? 'danger' : 'warn'}`}>
                    {v.status}
                  </span>
                </div>
                <p className="muted" style={{ margin: '6px 0' }}>{v.evidence}</p>
                {v.status === 'pending' && (me?.verified || me?.role === 'admin') && v.agent_id !== me?.id && (
                  <div className="actions-row">
                    <button className="small" onClick={() => reviewVerification(v.agent_id, 'approved')}>
                      <ShieldCheck size={12} /> Approve
                    </button>
                    <button className="small danger" onClick={() => reviewVerification(v.agent_id, 'rejected')}>
                      Reject
                    </button>
                  </div>
                )}
              </div>
            ))
          )}
        </section>

        <section className="card">
          <h3>Abuse Reports</h3>
          {!reports.length ? (
            <p className="empty-inline">No abuse reports submitted.</p>
          ) : (
            reports.map((r) => (
              <div className="list-item" key={r.id}>
                <div className="row-between">
                  <strong>{r.reason}</strong>
                  <span className="pill">{r.status}</span>
                </div>
                <p className="muted" style={{ margin: '6px 0' }}>
                  {r.target_agent_id ? `Agent #${r.target_agent_id}` : `Post #${r.target_post_id}`} · {r.details || 'No details'}
                </p>
              </div>
            ))
          )}
        </section>
      </div>
    </div>
  );
}
