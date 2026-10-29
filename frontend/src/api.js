/** Shared GET cache so moving between pages does not refetch the same data. */
import { API } from "./config";

const cache = new Map(); // url -> { at, promise }
const TTL_MS = 10 * 60 * 1000; // forecasts change with model runs every few hours; 10 min keeps pages instant and fresh

export function getJSON(path, { ttl = TTL_MS } = {}) {
  const url = path.startsWith("http") ? path : `${API}${path}`;
  const hit = cache.get(url);
  if (hit && Date.now() - hit.at < ttl) return hit.promise;
  const promise = fetch(url).then(async (r) => {
    if (r.ok) return r.json();
    const detail = (await r.json().catch(() => ({}))).detail;
    throw new Error(detail || `Server returned ${r.status}`);
  });
  cache.set(url, { at: Date.now(), promise });
  promise.catch(() => cache.delete(url)); // never cache failures
  return promise;
}
