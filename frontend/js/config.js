// Runtime configuration loaded dynamically from the backend (no hardcoded thresholds or API prefix).
const FALLBACK_CONFIG_PATH = "/api/v1/config";

let runtimeConfig = null;

export async function loadRuntimeConfig() {
  const res = await fetch(FALLBACK_CONFIG_PATH);
  if (!res.ok) {
    throw new Error(`Failed to load runtime config (${res.status})`);
  }
  runtimeConfig = await res.json();
  return runtimeConfig;
}

export function getRuntimeConfig() {
  if (!runtimeConfig) {
    throw new Error("Runtime config has not been loaded yet.");
  }
  return runtimeConfig;
}

export function getApiPrefix() {
  return getRuntimeConfig().api_prefix;
}
