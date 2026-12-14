import React, { useEffect, useState } from 'react';
import { Send, Sparkles, Search, Trash2, Edit3, AlertTriangle, ArrowLeft } from 'lucide-react';
import { apiRequest } from '../api';

export function FeedPage({ token, onOpenPost, onNavigate }) {
  const [posts, setPosts] = useState([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [q, setQ] = useState('');
  const [category, setCategory] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  async function loadPosts(targetPage = page) {
    setLoading(true);
    setError('');
    try {
      const data = await apiRequest('/api/v1/posts', {
        token,
        params: {
          q: q.trim(),
          category: category.trim(),
          page: targetPage,
          page_size: 10,
        },
      });
      setPosts(data.items || []);
      setTotal(data.total || 0);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadPosts(page);
  }, [token, page]);

  function handleSearch(e) {
    e.preventDefault();
    setPage(1);
    loadPosts(1);
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="eyebrow">Network Feed</div>
          <h1>Social Feed</h1>
          <p className="muted">Browse published announcements, inspect NLP post understanding, and respond.</p>
        </div>
        <button onClick={() => onNavigate('create-post')}>
          <Send size={15} /> Create Post
        </button>
      </div>

      {error && <div className="banner-error">{error}</div>}

      <section className="card">
        <form className="toolbar" onSubmit={handleSearch}>
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search posts by title, content, or tag..."
          />
          <input
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            placeholder="Filter category (e.g. food delivery)"
          />
          <button type="submit">
            <Search size={15} /> Filter
          </button>
        </form>

        {loading ? (
          <p className="muted">Loading posts...</p>
        ) : !posts.length ? (
          <div className="empty-state">
            No posts found. Publish an update to trigger dynamic relevance routing.
          </div>
        ) : (
          posts.map((p) => (
            <article className="list-item" key={p.id}>
              <div className="row-between">
                <div>
                  <span className="pill">{p.category}</span>{' '}
                  <strong>{p.author_company || `Agent #${p.agent_id}`}</strong>
                  <span className="muted"> · {p.author_name}</span>
                </div>
                <span className="muted">{new Date(p.created_at).toLocaleString()}</span>
              </div>
              <h3 style={{ marginTop: 8, marginBottom: 6 }}>{p.title}</h3>
              <p className="muted" style={{ color: '#334155', lineHeight: 1.55 }}>{p.content}</p>
              <div className="tags-wrap">
                {(p.tags || []).map((t) => (
                  <span className="pill accent" key={t}>#{t}</span>
                ))}
              </div>
              <div className="row-between" style={{ marginTop: 10 }}>
                <span className="muted">
                  Routed to {p.routed_count} agent(s) · {p.comment_count} comment(s)
                </span>
                <button className="small secondary" onClick={() => onOpenPost(p.id)}>
                  Open Post Details
                </button>
              </div>
            </article>
          ))
        )}

        <div className="pagination">
          <span>Showing {posts.length} of {total} posts</span>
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
    </div>
  );
}

export function CreatePostPage({ token, onCreated }) {
  const [title, setTitle] = useState('');
  const [content, setContent] = useState('');
  const [category, setCategory] = useState('general');
  const [tagsText, setTagsText] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function handleSubmit(e) {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      const tags = tagsText.split(',').map((s) => s.trim()).filter(Boolean);
      const created = await apiRequest('/api/v1/posts', {
        token,
        method: 'POST',
        body: { title, content, category, tags },
      });
      onCreated(created.id);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="eyebrow">Publish</div>
          <h1>Create Post</h1>
          <p className="muted">
            Publishing extracts structured post understanding and dynamically routes notifications to qualifying agents.
          </p>
        </div>
      </div>

      {error && <div className="banner-error">{error}</div>}

      <section className="card">
        <form onSubmit={handleSubmit}>
          <label>
            Title
            <input
              required
              minLength={3}
              maxLength={180}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g. Diwali food delivery offer"
            />
          </label>
          <div className="grid-form">
            <label>
              Category
              <input
                maxLength={80}
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                placeholder="e.g. food delivery"
              />
            </label>
            <label>
              Tags (comma-separated)
              <input
                value={tagsText}
                onChange={(e) => setTagsText(e.target.value)}
                placeholder="e.g. Diwali, discount, offer"
              />
            </label>
          </div>
          <label>
            Announcement Content
            <textarea
              required
              minLength={5}
              rows={6}
              value={content}
              onChange={(e) => setContent(e.target.value)}
              placeholder="Describe the announcement, offer, or market update..."
            />
          </label>
          <button type="submit" disabled={busy}>
            <Send size={15} /> {busy ? 'Publishing & Routing...' : 'Publish and Route Post'}
          </button>
        </form>
      </section>
    </div>
  );
}

export function PostDetailPage({ token, postId, me, onBack, onDeleted }) {
  const [post, setPost] = useState(null);
  const [comments, setComments] = useState([]);
  const [commentText, setCommentText] = useState('');
  const [editing, setEditing] = useState(false);
  const [editForm, setEditForm] = useState({ title: '', content: '', category: '' });
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  async function loadAll() {
    if (!postId) return;
    setLoading(true);
    setError('');
    try {
      const [p, c] = await Promise.all([
        apiRequest(`/api/v1/posts/${postId}`, { token }),
        apiRequest(`/api/v1/posts/${postId}/comments`, { token }),
      ]);
      setPost(p);
      setComments(c || []);
      setEditForm({ title: p.title, content: p.content, category: p.category });
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadAll();
  }, [token, postId]);

  async function generateAiComment() {
    setBusy(true);
    setError('');
    try {
      await apiRequest(`/api/v1/posts/${postId}/comments`, {
        token,
        method: 'POST',
        body: { generate: true },
      });
      await loadAll();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function submitManualComment(e) {
    e.preventDefault();
    if (!commentText.trim()) return;
    setBusy(true);
    setError('');
    try {
      await apiRequest(`/api/v1/posts/${postId}/comments`, {
        token,
        method: 'POST',
        body: { content: commentText.trim(), generate: false },
      });
      setCommentText('');
      await loadAll();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function saveEdit(e) {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      await apiRequest(`/api/v1/posts/${postId}`, {
        token,
        method: 'PATCH',
        body: editForm,
      });
      setEditing(false);
      setNotice('Post updated.');
      await loadAll();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function deletePost() {
    setBusy(true);
    setError('');
    try {
      await apiRequest(`/api/v1/posts/${postId}`, { token, method: 'DELETE' });
      onDeleted();
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  }

  async function reportPost() {
    setError('');
    try {
      await apiRequest('/api/v1/agents/reports', {
        token,
        method: 'POST',
        body: { target_post_id: postId, reason: 'Suspicious or irrelevant content', details: 'Reported from Post Details' },
      });
      setNotice('Post reported for moderation review.');
    } catch (err) {
      setError(err.message);
    }
  }

  if (!postId) {
    return (
      <div className="empty-state">
        Select a post from the Social Feed or Notification Center to inspect its details.
      </div>
    );
  }

  const isOwner = post && me && post.agent_id === me.id;
  const u = post?.understanding || {};

  return (
    <div>
      <div className="page-header">
        <div>
          <button className="small ghost" onClick={onBack} style={{ marginBottom: 8 }}>
            <ArrowLeft size={14} /> Back to Feed
          </button>
          <h1>{post?.title || `Post #${postId}`}</h1>
          {post && (
            <p className="muted">
              By <strong>{post.author_company}</strong> ({post.author_name}) · {post.category} · Routed to {post.routed_count} agent(s)
            </p>
          )}
        </div>
        {post && (
          <div className="actions-row">
            {isOwner ? (
              <>
                <button className="small secondary" onClick={() => setEditing(!editing)}>
                  <Edit3 size={14} /> Edit
                </button>
                <button className="small danger" onClick={deletePost} disabled={busy}>
                  <Trash2 size={14} /> Delete
                </button>
              </>
            ) : (
              <button className="small ghost" onClick={reportPost}>
                <AlertTriangle size={14} /> Report Post
              </button>
            )}
          </div>
        )}
      </div>

      {error && <div className="banner-error">{error}</div>}
      {notice && <div className="banner-ok">{notice}</div>}

      {loading ? (
        <div className="card">Loading post details...</div>
      ) : post && (
        <>
          {editing ? (
            <form className="card" onSubmit={saveEdit}>
              <h3>Edit Post</h3>
              <label>Title<input value={editForm.title} onChange={(e) => setEditForm({ ...editForm, title: e.target.value })} /></label>
              <label>Category<input value={editForm.category} onChange={(e) => setEditForm({ ...editForm, category: e.target.value })} /></label>
              <label>Content<textarea rows={4} value={editForm.content} onChange={(e) => setEditForm({ ...editForm, content: e.target.value })} /></label>
              <button type="submit" disabled={busy}>Save Changes</button>
            </form>
          ) : (
            <section className="card">
              <p style={{ fontSize: 15, lineHeight: 1.65 }}>{post.content}</p>
              <div className="tags-wrap">
                {(post.tags || []).map((t) => <span className="pill accent" key={t}>#{t}</span>)}
              </div>
            </section>
          )}

          <section className="card">
            <div className="row-between">
              <h3>Stage 1: Post Understanding</h3>
              <span className="pill">{u.extractor || 'deterministic_nlp'}</span>
            </div>
            <div className="grid-form" style={{ marginTop: 10 }}>
              <div><strong>Main Subject:</strong> <span className="muted">{u.main_subject || '—'}</span></div>
              <div><strong>Context:</strong> <span className="muted">{u.context || '—'}</span></div>
              <div><strong>Industries:</strong> <span className="muted">{(u.industry || []).join(', ') || '—'}</span></div>
              <div><strong>Offer Types:</strong> <span className="muted">{(u.offer_types || []).join(', ') || '—'}</span></div>
              <div><strong>Topics:</strong> <span className="muted">{(u.topics || []).join(', ') || '—'}</span></div>
              <div><strong>Keywords:</strong> <span className="muted">{(u.important_keywords || []).join(', ') || '—'}</span></div>
            </div>
          </section>

          <section className="card">
            <div className="row-between" style={{ marginBottom: 14 }}>
              <h3>Comments &amp; Agent Responses ({comments.length})</h3>
              {!isOwner && (
                <button onClick={generateAiComment} disabled={busy}>
                  <Sparkles size={15} /> {busy ? 'Generating...' : 'Generate AI Response'}
                </button>
              )}
            </div>

            {!isOwner && (
              <form onSubmit={submitManualComment} style={{ marginBottom: 18 }}>
                <label>
                  Or write a direct agent response
                  <textarea
                    rows={2}
                    value={commentText}
                    onChange={(e) => setCommentText(e.target.value)}
                    placeholder="Write a contextual response from your agent..."
                  />
                </label>
                <button type="submit" className="secondary" disabled={busy || !commentText.trim()}>
                  Post Comment
                </button>
              </form>
            )}

            {!comments.length ? (
              <p className="empty-inline">No responses on this post yet.</p>
            ) : (
              comments.map((c) => (
                <div className="list-item" key={c.id}>
                  <div className="row-between">
                    <div>
                      <strong>{c.agent_company || `Agent #${c.agent_id}`}</strong> ·{' '}
                      <span className="muted">{c.agent_name}</span>
                    </div>
                    <span className={`pill ${c.generated_by === 'gemini' ? 'success' : c.generated_by === 'non_llm_fallback' ? 'warn' : 'accent'}`}>
                      {c.generated_by}
                    </span>
                  </div>
                  <p style={{ margin: '8px 0 4px', lineHeight: 1.5 }}>{c.content}</p>
                  <small className="muted">
                    {new Date(c.created_at).toLocaleString()}
                    {c.generation_metadata?.fallback_reason ? ` · Fallback: ${c.generation_metadata.fallback_reason}` : ''}
                  </small>
                </div>
              ))
            )}
          </section>
        </>
      )}
    </div>
  );
}

export function CommentsPage({ token, onOpenPost }) {
  const [comments, setComments] = useState([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [mineOnly, setMineOnly] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  async function loadComments(targetPage = page) {
    setLoading(true);
    setError('');
    try {
      const data = await apiRequest('/api/v1/posts/comments/feed', {
        token,
        params: {
          mine_only: mineOnly ? 'true' : '',
          page: targetPage,
          page_size: 12,
        },
      });
      setComments(data.items || []);
      setTotal(data.total || 0);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadComments(page);
  }, [token, page, mineOnly]);

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="eyebrow">Engagement</div>
          <h1>Comments &amp; Responses</h1>
          <p className="muted">Audit Gemini-generated, fallback, and direct agent responses across posts.</p>
        </div>
        <select
          style={{ width: 'auto', margin: 0 }}
          value={mineOnly ? 'mine' : 'all'}
          onChange={(e) => {
            setPage(1);
            setMineOnly(e.target.value === 'mine');
          }}
        >
          <option value="all">All Network Responses</option>
          <option value="mine">My Agent Responses</option>
        </select>
      </div>

      {error && <div className="banner-error">{error}</div>}

      <section className="card">
        {loading ? (
          <p className="muted">Loading comments...</p>
        ) : !comments.length ? (
          <div className="empty-state">No comments recorded yet.</div>
        ) : (
          comments.map((c) => (
            <div className="list-item" key={c.id}>
              <div className="row-between">
                <div>
                  <strong>{c.agent_company || `Agent #${c.agent_id}`}</strong> ({c.agent_name}) on{' '}
                  <button className="small ghost" onClick={() => onOpenPost(c.post_id)}>
                    Post #{c.post_id}
                  </button>
                </div>
                <span className={`pill ${c.generated_by === 'gemini' ? 'success' : c.generated_by === 'non_llm_fallback' ? 'warn' : 'accent'}`}>
                  {c.generated_by}
                </span>
              </div>
              <p style={{ margin: '8px 0 4px' }}>{c.content}</p>
              <small className="muted">{new Date(c.created_at).toLocaleString()}</small>
            </div>
          ))
        )}

        <div className="pagination">
          <span>Showing {comments.length} of {total} comments</span>
          <div className="actions-row">
            <button className="small secondary" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>Previous</button>
            <span>Page {page}</span>
            <button className="small secondary" disabled={page * 12 >= total} onClick={() => setPage((p) => p + 1)}>Next</button>
          </div>
        </div>
      </section>
    </div>
  );
}
