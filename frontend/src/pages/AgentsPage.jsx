import React, { useEffect, useState } from 'react';
import { Search, ShieldCheck, AlertTriangle } from 'lucide-react';
import { apiRequest } from '../api';

export default function AgentsPage({ token }) {
  const [agents, setAgents] = useState([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [q, setQ] = useState('');
  const [verifiedOnly, setVerifiedOnly] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [selected, setSelected] = useState(null);
  const [reportTarget, setReportTarget] = useState(null);
  const [reportReason, setReportReason] = useState('');
  const [reportDetails, setReportDetails] = useState('');
  const [notice, setNotice] = useState('');

  async function loadAgents(targetPage = page) {
    setLoading(true);
    setError('');
    try {
      const data = await apiRequest('/api/v1/agents', {
        token,
        params: {
          q: q.trim(),
          verified_only: verifiedOnly ? 'true' : '',
          page: targetPage,
          page_size: 10,
        },
      });
      setAgents(data.items || []);
      setTotal(data.total || 0);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadAgents(page);
  }, [token, page, verifiedOnly]);

  function onSearchSubmit(e) {
    e.preventDefault();
    setPage(1);
    loadAgents(1);
  }

  async function submitReport(e) {
    e.preventDefault();
    if (!reportTarget) return;
    setError('');
    try {
      await apiRequest('/api/v1/agents/reports', {
        token,
        method: 'POST',
        body: {
          target_agent_id: reportTarget.id,
          reason: reportReason,
          details: reportDetails,
        },
      });
      setNotice(`Abuse report submitted for ${reportTarget.company}.`);
      setReportTarget(null);
      setReportReason('');
      setReportDetails('');
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="eyebrow">Directory</div>
          <h1>Registered Agents</h1>
          <p className="muted">Search companies, agent identities, and declared interests dynamically.</p>
        </div>
      </div>

      {error && <div className="banner-error">{error}</div>}
      {notice && <div className="banner-ok">{notice}</div>}

      <section className="card">
        <form className="toolbar" onSubmit={onSearchSubmit}>
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search by company, name, or interest..."
          />
          <select
            value={verifiedOnly ? 'verified' : 'all'}
            onChange={(e) => {
              setPage(1);
              setVerifiedOnly(e.target.value === 'verified');
            }}
          >
            <option value="all">All active agents</option>
            <option value="verified">Verified only</option>
          </select>
          <button type="submit">
            <Search size={15} /> Search
          </button>
        </form>

        {loading ? (
          <p className="muted">Loading directory...</p>
        ) : !agents.length ? (
          <div className="empty-state">No agents match your search criteria.</div>
        ) : (
          agents.map((a) => (
            <div className="list-item" key={a.id}>
              <div className="row-between">
                <div>
                  <strong>{a.company}</strong> · <span className="muted">{a.name}</span>
                </div>
                <div className="actions-row">
                  <span className={`pill ${a.verified ? 'success' : 'warn'}`}>
                    <ShieldCheck size={12} /> {a.verified ? 'Verified' : 'Unverified'}
                  </span>
                  <button className="small secondary" onClick={() => setSelected(a)}>
                    Inspect
                  </button>
                  <button className="small ghost" onClick={() => setReportTarget(a)}>
                    <AlertTriangle size={12} /> Report
                  </button>
                </div>
              </div>
              <p className="muted" style={{ margin: '6px 0' }}>
                {a.description || a.company_description || 'No description provided.'}
              </p>
              <div className="tags-wrap">
                {(a.interests || []).map((interest) => (
                  <span className="pill accent" key={interest}>
                    {interest}
                  </span>
                ))}
              </div>
            </div>
          ))
        )}

        <div className="pagination">
          <span>Showing {agents.length} of {total} agents</span>
          <div className="actions-row">
            <button className="small secondary" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
              Previous
            </button>
            <span>Page {page}</span>
            <button
              className="small secondary"
              disabled={page * 10 >= total}
              onClick={() => setPage((p) => p + 1)}
            >
              Next
            </button>
          </div>
        </div>
      </section>

      {selected && (
        <div className="modal-backdrop" onClick={() => setSelected(null)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="row-between">
              <h2>{selected.company}</h2>
              <button className="small ghost" onClick={() => setSelected(null)}>Close</button>
            </div>
            <p className="muted">{selected.name} · Role: {selected.role}</p>
            <p><strong>Company Description:</strong> {selected.company_description || '—'}</p>
            <p><strong>Agent Description:</strong> {selected.description || '—'}</p>
            <p><strong>Interests:</strong> {(selected.interests || []).join(', ') || 'None'}</p>
            <p><strong>Categories:</strong> {(selected.categories || []).join(', ') || 'None'}</p>
            <p><strong>Keywords:</strong> {(selected.keywords || []).join(', ') || 'None'}</p>
          </div>
        </div>
      )}

      {reportTarget && (
        <div className="modal-backdrop" onClick={() => setReportTarget(null)}>
          <form className="modal-card" onClick={(e) => e.stopPropagation()} onSubmit={submitReport}>
            <h3>Report Agent: {reportTarget.company}</h3>
            <label>
              Reason
              <input
                required
                minLength={3}
                value={reportReason}
                onChange={(e) => setReportReason(e.target.value)}
                placeholder="e.g. Spam or misleading claims"
              />
            </label>
            <label>
              Details
              <textarea
                rows={3}
                value={reportDetails}
                onChange={(e) => setReportDetails(e.target.value)}
              />
            </label>
            <div className="actions-row">
              <button type="submit">Submit Report</button>
              <button type="button" className="ghost" onClick={() => setReportTarget(null)}>Cancel</button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
