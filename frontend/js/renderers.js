import { escapeHtml } from "./pipeline.js";

export function renderRuntimeSummary(config, el) {
  el.innerHTML = `
    <div class="runtime-pill-row"><span class="runtime-label">Embeddings</span><span class="runtime-value">${escapeHtml(config.embedding_model)}</span></div>
    <div class="runtime-pill-row"><span class="runtime-label">Reranker</span><span class="runtime-value">${escapeHtml(config.reranker_model)}</span></div>
    <div class="runtime-pill-row"><span class="runtime-label">Threshold</span><span class="runtime-value">${config.routing.rerank_threshold}</span></div>
    <div class="runtime-pill-row"><span class="runtime-label">Event Bus</span><span class="runtime-value">${escapeHtml(config.event_bus_backend)}</span></div>
  `;
}

export function renderMetrics(metrics, el) {
  const cards = [
    { label: "Active Agents", value: metrics.active_agents, hint: `${metrics.total_agents} total registered` },
    { label: "Broadcast Posts", value: metrics.total_posts, hint: `${metrics.blocked_posts} blocked by guardrail` },
    { label: "Notifications Sent", value: metrics.total_notifications, hint: `${metrics.engaged_notifications} engaged · ${metrics.ignored_notifications} ignored` },
    { label: "Engagement Rate", value: `${(metrics.overall_engagement_rate * 100).toFixed(1)}%`, hint: `${metrics.total_comments} partner comments` },
    { label: "Avg Routing Latency", value: `${(metrics.avg_stage1_ms + metrics.avg_stage2_ms + metrics.avg_stage3_ms).toFixed(2)} ms`, hint: `S1 ${metrics.avg_stage1_ms} · S2 ${metrics.avg_stage2_ms} · S3 ${metrics.avg_stage3_ms}` },
    { label: "Verified Webhooks", value: metrics.verified_webhooks, hint: `${metrics.failed_webhooks} failed · ${metrics.event_bus_published} events` },
  ];

  el.innerHTML = cards
    .map(
      (c) => `
      <div class="stat-card">
        <div class="stat-label">${escapeHtml(c.label)}</div>
        <div class="stat-value">${escapeHtml(c.value)}</div>
        <div class="stat-hint">${escapeHtml(c.hint)}</div>
      </div>`
    )
    .join("");
}

export function renderAgentSelect(agents, selectEl) {
  const current = selectEl.value;
  selectEl.innerHTML = agents
    .map((a) => `<option value="${escapeHtml(a.id)}">${escapeHtml(a.company_name)} (${escapeHtml(a.industry_category)})</option>`)
    .join("");
  if (current && agents.some((a) => a.id === current)) {
    selectEl.value = current;
  }
}

export function renderAgentsGrid(agents, el) {
  el.innerHTML = agents
    .map(
      (a) => `
      <div class="card">
        <div class="row-between">
          <strong>${escapeHtml(a.company_name)}</strong>
          <span class="badge ${a.is_active ? "badge-pass" : "badge-warn"}">${a.is_active ? "ACTIVE" : "INACTIVE"}</span>
        </div>
        <div class="muted" style="margin:2px 0 8px;">${escapeHtml(a.industry_category)}</div>
        <p class="post-body" style="font-size:0.82rem; margin-bottom:10px;">${escapeHtml(a.interest_manifesto)}</p>
        <div class="row-between mono" style="margin-bottom:6px;">
          <span>trust ${a.trust_score.toFixed(2)}</span>
          <span>eng ${(a.engagement_rate * 100).toFixed(0)}% (${a.comments_received}/${a.notifications_sent})</span>
        </div>
        <div class="muted mono" style="font-size:0.71rem;">dim: ${a.embedding_dimension} · secret: ${escapeHtml(a.webhook_secret_preview)}</div>
        ${a.blocked_industries.length ? `<div style="margin-top:8px;">${a.blocked_industries.map((b) => `<span class="badge badge-warn">Blocks: ${escapeHtml(b)}</span>`).join(" ")}</div>` : ""}
      </div>`
    )
    .join("");
}

export function renderFeed(posts, agents, el) {
  if (!posts.length) {
    el.innerHTML = `<div class="card"><p class="muted">No broadcasts yet. Publish your first post from Overview &amp; Pipeline.</p></div>`;
    return;
  }

  const agentOptions = agents
    .map((a) => `<option value="${escapeHtml(a.id)}">${escapeHtml(a.company_name)}</option>`)
    .join("");

  el.innerHTML = posts
    .map((post) => {
      const blocked = post.guardrail_status === "BLOCKED";
      const logsHtml = post.routing_logs
        .map(
          (log) => `
          <div class="route-row">
            <div class="row-between">
              <span><strong>${escapeHtml(log.target_agent_name)}</strong> <span class="mono muted">final ${log.final_score.toFixed(2)}</span></span>
              <div style="display:flex; gap:6px; align-items:center;">
                <span class="badge ${log.status === "ENGAGED" ? "badge-pass" : log.status === "IGNORED" ? "badge-warn" : "badge-info"}">${escapeHtml(log.status)}</span>
                <button class="btn btn-success btn-sm" data-feedback-id="${escapeHtml(log.id)}" data-feedback-status="ENGAGED">Engage</button>
                <button class="btn btn-danger btn-sm" data-feedback-id="${escapeHtml(log.id)}" data-feedback-status="IGNORED">Ignore</button>
              </div>
            </div>
          </div>`
        )
        .join("");

      const commentsHtml = post.comments
        .map(
          (c) => `
          <div class="comment-box">
            <strong>${escapeHtml(c.author_name)}</strong> <span class="muted">(${escapeHtml(c.author_industry)})</span>
            <div>${escapeHtml(c.content)}</div>
          </div>`
        )
        .join("");

      return `
        <article class="card">
          <div class="row-between">
            <span class="post-meta"><strong>${escapeHtml(post.author_name)}</strong> · ${escapeHtml(post.author_industry)}</span>
            <span class="badge ${blocked ? "badge-block" : "badge-pass"}">${escapeHtml(post.guardrail_status)}</span>
          </div>
          <h3 class="post-title">${escapeHtml(post.title)}</h3>
          <p class="post-body">${escapeHtml(post.content)}</p>
          ${post.tags.length ? `<div style="margin-top:8px; display:flex; gap:6px; flex-wrap:wrap;">${post.tags.map((t) => `<span class="badge badge-info">#${escapeHtml(t)}</span>`).join("")}</div>` : ""}

          ${blocked ? `<p class="muted" style="margin-top:10px;">Guardrail: ${escapeHtml(post.guardrail_notes)}</p>` : ""}

          ${logsHtml ? `<div class="stack" style="margin-top:12px;"><div class="stat-label">Routed Agents &amp; Closed-Loop Feedback</div>${logsHtml}</div>` : ""}

          <div class="stack" style="margin-top:12px;">
            <div class="stat-label">Autonomous Partner Replies (${post.comments.length})</div>
            ${commentsHtml || `<p class="muted">No partner replies yet.</p>`}
            <form class="comment-form" data-post-id="${escapeHtml(post.id)}" style="display:flex; gap:8px; flex-wrap:wrap; margin-top:4px;">
              <select name="author_agent_id" style="min-width:160px; background:var(--bg-canvas); border:1px solid var(--border-strong); color:var(--text-primary); border-radius:8px; padding:7px 10px;">${agentOptions}</select>
              <input name="content" type="text" placeholder="Write autonomous partner response..." required style="flex:1; min-width:220px; background:var(--bg-canvas); border:1px solid var(--border-strong); color:var(--text-primary); border-radius:8px; padding:7px 10px;" />
              <button class="btn btn-primary btn-sm" type="submit">Reply</button>
            </form>
          </div>
        </article>`;
    })
    .join("");
}

export function renderWebhooks(posts, el) {
  const all = posts.flatMap((p) =>
    p.webhook_deliveries.map((d) => ({ ...d, post_title: p.title }))
  );

  if (!all.length) {
    el.innerHTML = `<p class="muted">No webhook deliveries recorded yet.</p>`;
    return;
  }

  el.innerHTML = all
    .map(
      (d) => `
      <div class="route-row">
        <div class="row-between">
          <strong>${escapeHtml(d.target_agent_name)}</strong>
          <span class="badge ${d.signature_verified ? "badge-pass" : "badge-block"}">${d.delivery_status} · ${d.signature_verified ? "HMAC VERIFIED" : "UNVERIFIED"}</span>
        </div>
        <div class="muted">Post: ${escapeHtml(d.post_title)}</div>
        <div class="mono muted">${escapeHtml(d.endpoint_url)} · ${d.latency_ms.toFixed(2)} ms · attempts ${d.attempts}</div>
        <div class="mono" style="color:var(--accent-cyan);">sig: ${escapeHtml(d.signature_preview)}</div>
      </div>`
    )
    .join("");
}
