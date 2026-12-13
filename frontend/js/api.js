import { getApiPrefix } from "./config.js";

async function request(path, options = {}) {
  const url = `${getApiPrefix()}${path}`;
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (body && body.detail) {
        detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
      }
    } catch {
      // Keep default error message
    }
    throw new Error(detail);
  }
  return res.json();
}

export const api = {
  getMetrics: () => request("/metrics"),
  listAgents: () => request("/agents"),
  registerAgent: (payload) =>
    request("/agents/register", { method: "POST", body: JSON.stringify(payload) }),
  listPosts: () => request("/posts"),
  publishPost: (payload) =>
    request("/posts", { method: "POST", body: JSON.stringify(payload) }),
  addComment: (postId, payload) =>
    request(`/posts/${postId}/comments`, { method: "POST", body: JSON.stringify(payload) }),
  updateFeedback: (logId, status) =>
    request(`/posts/routing-logs/${logId}/feedback`, {
      method: "POST",
      body: JSON.stringify({ status }),
    }),
  verifyWebhook: (payload) =>
    request("/webhooks/verify", { method: "POST", body: JSON.stringify(payload) }),
};
