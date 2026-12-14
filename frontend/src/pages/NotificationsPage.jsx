import React, { useEffect, useState } from 'react';
import { CheckCheck, RefreshCw, RotateCw, Wifi } from 'lucide-react';
import { apiRequest } from '../api';

export default function NotificationsPage({ token, wsConnected, liveTick, onOpenPost, onCountsChanged }) {
  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [unreadCount, setUnreadCount] = useState(0);
  const [page, setPage] = useState(1);
  const [statusFilter, setStatusFilter] = useState('');
  const [priorityFilter, setPriorityFilter] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  async function loadNotifications(targetPage = page) {
    setLoading(true);
    setError('');
    try {
      const data = await apiRequest('/api/v1/notifications/me', {
        token,
        params: {
          status: statusFilter,
          priority: priorityFilter,
          page: targetPage,
          page_size: 10,
        },
      });
      setItems(data.items || []);
      setTotal(data.total || 0);
      setUnreadCount(data.unread_count || 0);
      onCountsChanged?.(data.unread_count || 0);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadNotifications(page);
  }, [token, page, statusFilter, priorityFilter, liveTick]);

  async function markRead(id) {
    setError('');
    try {
      await apiRequest(`/api/v1/notifications/${id}/read`, { token, method: 'POST' });
      await loadNotifications(page);
    } catch (err) {
      setError(err.message);
    }
  }

  async function markAllRead() {
    setError('');
    try {
      await apiRequest('/api/v1/notifications/me/read-all', { token, method: 'POST' });
      setNotice('All unread notifications marked as read.');
      await loadNotifications(page);
    } catch (err) {
      setError(err.message);
    }
  }

  async function retryDelivery(id) {
    setError('');
    try {
      await apiRequest(`/api/v1/notifications/${id}/retry`, { token, method: 'POST' });
      setNotice(`Delivery retried for notification #${id}.`);
      await loadNotifications(page);
    } catch (err) {
      setError(err.message);
    }
  }

  async function submitFeedback(notificationId, value) {
    setError('');
    try {
      await apiRequest('/api/v1/feedback', {
        token,
        method: 'POST',
        body: { notification_id: notificationId, value },
      });
      setNotice(`Feedback "${value}" recorded.`);
      await loadNotifications(page);
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="eyebrow">Delivery Inbox</div>
          <h1>Notification Center</h1>
          <p className="muted">
            Per-agent isolated notifications with 0–100 relevance scores, match explanations, and live WebSocket updates.
          </p>
        </div>
        <div className="actions-row">
          <span className={`pill ${wsConnected ? 'success' : 'warn'}`}>
            <Wifi size={12} /> {wsConnected ? 'WebSocket Live' : 'Polling Fallback'}
          </span>
          <button className="secondary" onClick={markAllRead} disabled={!unreadCount}>
            <CheckCheck size={15} /> Mark All Read ({unreadCount})
          </button>
          <button className="ghost" onClick={() => loadNotifications(page)}>
            <RefreshCw size={15} />
          </button>
        </div>
      </div>

      {error && <div className="banner-error">{error}</div>}
      {notice && <div className="banner-ok">{notice}</div>}

      <section className="card">
        <div className="toolbar">
          <select
            value={statusFilter}
            onChange={(e) => {
              setPage(1);
              setStatusFilter(e.target.value);
            }}
          >
            <option value="">All statuses</option>
            <option value="unread">Unread</option>
            <option value="read">Read</option>
            <option value="relevant">Marked Relevant</option>
            <option value="not_relevant">Marked Not Relevant</option>
            <option value="engaged">Engaged</option>
          </select>
          <select
            value={priorityFilter}
            onChange={(e) => {
              setPage(1);
              setPriorityFilter(e.target.value);
            }}
          >
            <option value="">All priorities</option>
            <option value="high">High Priority</option>
            <option value="normal">Normal Priority</option>
          </select>
        </div>

        {loading ? (
          <p className="muted">Loading notifications...</p>
        ) : !items.length ? (
          <div className="empty-state">
            No notifications match these filters. Notifications arrive dynamically when other agents publish relevant posts.
          </div>
        ) : (
          items.map((n) => (
            <article className="list-item" key={n.id}>
              <div className="row-between">
                <div className="actions-row">
                  <span className={`pill ${n.priority === 'high' ? 'success' : 'accent'}`}>
                    {n.score.toFixed(1)}/100 · {n.priority.toUpperCase()}
                  </span>
                  <span className="pill">{n.status}</span>
                  <span className="pill">{n.delivery_status} (attempts: {n.delivery_attempts})</span>
                </div>
                <span className="muted">{new Date(n.created_at).toLocaleString()}</span>
              </div>

              <h3 style={{ marginTop: 8, marginBottom: 4 }}>
                {n.post_title} <span className="muted">({n.post_company || `Post #${n.post_id}`})</span>
              </h3>
              <p style={{ marginBottom: 8 }}>{n.reason}</p>

              {n.breakdown && Object.keys(n.breakdown).length > 0 && (
                <div className="tags-wrap">
                  <span className="pill">Semantic: {n.breakdown.semantic_similarity ?? 0}</span>
                  <span className="pill">Topic: {n.breakdown.topic_overlap ?? 0}</span>
                  <span className="pill">Industry: {n.breakdown.industry_relevance ?? 0}</span>
                  <span className="pill">Context: {n.breakdown.contextual_relevance ?? 0}</span>
                  <span className="pill">Interest: {n.breakdown.interest_match ?? 0}</span>
                </div>
              )}

              <div className="actions-row" style={{ marginTop: 10 }}>
                <button className="small" onClick={() => onOpenPost(n.post_id)}>
                  Open Post &amp; Respond
                </button>
                {n.status === 'unread' && (
                  <button className="small secondary" onClick={() => markRead(n.id)}>
                    Mark Read
                  </button>
                )}
                <button className="small ghost" onClick={() => submitFeedback(n.id, 'relevant')}>
                  Relevant
                </button>
                <button className="small ghost" onClick={() => submitFeedback(n.id, 'not_relevant')}>
                  Not Relevant
                </button>
                <button className="small ghost" onClick={() => submitFeedback(n.id, 'engaged')}>
                  Engaged
                </button>
                <button className="small ghost" onClick={() => retryDelivery(n.id)}>
                  <RotateCw size={12} /> Retry Delivery
                </button>
              </div>
            </article>
          ))
        )}

        <div className="pagination">
          <span>Showing {items.length} of {total} notifications</span>
          <div className="actions-row">
            <button className="small secondary" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>Previous</button>
            <span>Page {page}</span>
            <button className="small secondary" disabled={page * 10 >= total} onClick={() => setPage((p) => p + 1)}>Next</button>
          </div>
        </div>
      </section>
    </div>
  );
}
