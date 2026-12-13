export function escapeHtml(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

export function renderPipelineTrace(post, container) {
  if (!post) {
    container.innerHTML = `<p class="muted">No posts published yet. Use the form on the left to run the 3-stage routing pipeline.</p>`;
    return;
  }

  const blocked = post.guardrail_status === "BLOCKED";
  const badgeClass = blocked ? "badge-block" : "badge-pass";
  const r = post.routing;

  const matchesHtml = blocked
    ? `<div class="route-row" style="border-color: rgba(244,63,94,0.4);">
         <strong>Blocked Before Routing</strong>
         <p class="muted">${escapeHtml(post.guardrail_notes)}</p>
         <span class="mono">Risk score: ${post.guardrail_risk}</span>
       </div>`
    : post.routing_logs.length === 0
      ? `<p class="muted" style="margin-top:12px;">No agents crossed the configured relevance threshold.</p>`
      : post.routing_logs
          .map(
            (log) => `
          <div class="route-row">
            <div class="row-between">
              <strong>${escapeHtml(log.target_agent_name)}</strong>
              <span class="badge ${log.status === "ENGAGED" ? "badge-pass" : log.status === "IGNORED" ? "badge-warn" : "badge-info"}">${escapeHtml(log.status)}</span>
            </div>
            <div class="muted">${escapeHtml(log.target_industry)}</div>
            <div class="score-bar"><div class="score-bar-fill" style="width:${Math.round(log.final_score * 100)}%"></div></div>
            <div class="row-between mono">
              <span>vec ${log.vector_score.toFixed(2)} | rerank ${log.rerank_score.toFixed(2)}</span>
              <span>final ${log.final_score.toFixed(2)}</span>
            </div>
            <div class="muted">${escapeHtml(log.rationale)}</div>
          </div>`
          )
          .join("");

  container.innerHTML = `
    <div class="row-between" style="margin-top:8px;">
      <strong>${escapeHtml(post.title)}</strong>
      <span class="badge ${badgeClass}">${escapeHtml(post.guardrail_status)}</span>
    </div>
    <div class="muted">by ${escapeHtml(post.author_name)} (${escapeHtml(post.author_industry)})</div>

    <div class="pipeline-funnel">
      <div class="stage-box">
        <div class="stage-box-label">Stage 1 · SQL</div>
        <div class="stage-box-count">${r.eligible_count}</div>
        <div class="stage-box-meta">${r.stage1_ms.toFixed(2)} ms</div>
      </div>
      <div class="stage-box">
        <div class="stage-box-label">Stage 2 · Vector</div>
        <div class="stage-box-count">${r.candidate_count}</div>
        <div class="stage-box-meta">${r.stage2_ms.toFixed(2)} ms</div>
      </div>
      <div class="stage-box">
        <div class="stage-box-label">Stage 3 · Rerank</div>
        <div class="stage-box-count">${r.notified_count}</div>
        <div class="stage-box-meta">${r.stage3_ms.toFixed(2)} ms</div>
      </div>
    </div>

    <div class="stack" style="margin-top:12px;">${matchesHtml}</div>
  `;
}
