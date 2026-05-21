/**
 * Format helpers used across screens.
 */

export function formatMmSs(totalSeconds: number): string {
  const s = Math.max(0, Math.floor(totalSeconds));
  const m = Math.floor(s / 60);
  const r = s % 60;
  return `${m}:${String(r).padStart(2, '0')}`;
}

export function formatDistance(meters: number): string {
  if (meters < 1000) {
    const rounded = meters < 500 ? Math.round(meters / 50) * 50 : Math.round(meters / 100) * 100;
    return `${rounded} m`;
  }
  return `${(meters / 1000).toFixed(1)} km`;
}

export function formatRelative(timestamp: string): string {
  const now = Date.now();
  const t = new Date(timestamp).getTime();
  const dSec = Math.max(0, Math.floor((now - t) / 1000));
  if (dSec < 5) return 'just now';
  if (dSec < 60) return `${dSec}s ago`;
  const dMin = Math.floor(dSec / 60);
  if (dMin < 60) return `${dMin}m ago`;
  return new Date(timestamp).toLocaleTimeString();
}

export function shortId(uuid: string, take = 6): string {
  return uuid.replace(/-/g, '').slice(0, take);
}
