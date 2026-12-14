import React from 'react';

export function DistributionChart({ buckets, labelKey = 'bucket', valueKey = 'count', emptyText = 'No routing data yet.' }) {
  const total = (buckets || []).reduce((acc, b) => acc + (b[valueKey] || 0), 0);
  if (!buckets || !buckets.length || total === 0) {
    return <p className="empty-inline">{emptyText}</p>;
  }
  const maxVal = Math.max(...buckets.map((b) => b[valueKey] || 0), 1);

  return (
    <div className="bar-chart" role="img" aria-label="Score distribution chart">
      {buckets.map((item) => {
        const val = item[valueKey] || 0;
        const pct = Math.round((val / maxVal) * 100);
        return (
          <div className="bar-row" key={item[labelKey]}>
            <span className="bar-label">{item[labelKey]}</span>
            <div className="bar-track">
              <div className="bar-fill" style={{ width: `${pct}%` }} />
            </div>
            <span className="bar-value">{val}</span>
          </div>
        );
      })}
    </div>
  );
}

export function FeedbackBucketChart({ buckets }) {
  const hasAny = (buckets || []).some((b) => (b.notifications || 0) > 0);
  if (!buckets || !buckets.length || !hasAny) {
    return <p className="empty-inline">No routed notifications in score buckets yet.</p>;
  }
  const maxVal = Math.max(...buckets.map((b) => b.notifications || 0), 1);

  return (
    <div className="bar-chart" role="img" aria-label="Feedback by score bucket chart">
      {buckets.map((b) => {
        const total = b.notifications || 0;
        const pos = b.positive_feedback || 0;
        const neg = b.negative_feedback || 0;
        return (
          <div className="bar-row" key={b.label}>
            <span className="bar-label">{b.label}</span>
            <div className="bar-track">
              <div className="bar-fill" style={{ width: `${Math.round((total / maxVal) * 100)}%` }} />
            </div>
            <span className="bar-value-wide">
              {total} notif · +{pos} / -{neg}
            </span>
          </div>
        );
      })}
    </div>
  );
}
