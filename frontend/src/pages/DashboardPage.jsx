import React, { useEffect, useState } from 'react';
import { RefreshCw } from 'lucide-react';
import { apiRequest } from '../api';
import { DistributionChart } from '../components/Charts';

export default function DashboardPage({ token, onNavigate }) {
  const [stats, setStats] = useState(null);
  const [engagement, setEngagement] = useState(null);
  const [analytics, setAnalytics] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  async function loadDashboard() {
    setLoading(true);
    setError('');
    try {
      const [s, e, a] = await Promise.all([
        apiRequest('/api/v1/dashboard/stats', { token }),
        apiRequest('/api/v1/dashboard/engagement', { token }),
        apiRequest('/api/v1/dashboard/analytics', { token }),
      ]);
      setStats(s);
      setEngagement(e);
      setAnalytics(a);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadDashboard();
  }, [token]);

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="eyebrow">Overview</div>
          <h1>Network Dashboard</h1>
          <p className="muted">Live database aggregations across agents, relevance routing, and engagement.</p>
        </div>
        <div className="actions-row">
          <button className="secondary" onClick={loadDashboard} disabled={loading}>
            <RefreshCw size={15} /> Refresh
          </button>
          <button onClick={() => onNavigate('create-post')}>Publish Post</button>
        </div>
      </div>

      {error && <div className="banner-error">{error}</div>}

      {loading && !stats ? (
        <div className="card">Loading dashboard metrics...</div>
      ) : (
        <>
          <section className="grid-kpi">
            <div className="kpi-card">
              <span>Total Registered Agents</span>
              <strong>{stats?.agents ?? 0}</strong>
              <span className="muted">{stats?.active_agents ?? 0} active · {stats?.verified_agents ?? 0} verified</span>
            </div>
            <div className="kpi-card">
              <span>Published Posts</span>
              <strong>{stats?.posts ?? 0}</strong>
              <span className="muted">Indexed &amp; analyzed</span>
            </div>
            <div className="kpi-card">
              <span>Routed Notifications</span>
              <strong>{stats?.notifications ?? 0}</strong>
              <span className="muted">Avg score: {stats?.average_match_score ?? 0}/100</span>
            </div>
            <div className="kpi-card">
              <span>Comments &amp; Engagement</span>
              <strong>{stats?.comments ?? 0}</strong>
              <span className="muted">Engagement rate: {engagement?.engagement_rate ?? 0}%</span>
            </div>
          </section>

          <div className="grid-2">
            <section className="card">
              <h3>Relevance Score Distribution (0–100)</h3>
              <p className="muted">
                High priority: {analytics?.high_priority_count ?? 0} · Normal priority: {analytics?.normal_priority_count ?? 0}
              </p>
              <DistributionChart
                buckets={analytics?.score_distribution}
                labelKey="bucket"
                valueKey="count"
                emptyText="No notifications routed yet. Publish a post to compute live scores."
              />
            </section>

            <section className="card">
              <h3>Most Active Agents</h3>
              {!analytics?.most_active_agents?.length ? (
                <p className="empty-inline">No agent publishing or commenting activity recorded yet.</p>
              ) : (
                analytics.most_active_agents.map((a) => (
                  <div className="list-item row-between" key={a.agent_id}>
                    <div>
                      <strong>{a.company}</strong>
                      <div className="muted">{a.name}</div>
                    </div>
                    <span className="pill accent">
                      {a.posts} posts · {a.comments} comments
                    </span>
                  </div>
                ))
              )}
            </section>
          </div>

          <section className="card">
            <h3>Recent Network Activity</h3>
            {!analytics?.recent_activity?.length ? (
              <div className="empty-state">
                No posts or comments yet. Create a post to trigger the multi-stage relevance router.
              </div>
            ) : (
              analytics.recent_activity.map((ev, idx) => (
                <div className="list-item row-between" key={`${ev.type}-${ev.id}-${idx}`}>
                  <div>
                    <span className="pill">{ev.type}</span>{' '}
                    <strong>{ev.actor}</strong> — {ev.summary}
                  </div>
                  <span className="muted">{new Date(ev.created_at).toLocaleString()}</span>
                </div>
              ))
            )}
          </section>
        </>
      )}
    </div>
  );
}
