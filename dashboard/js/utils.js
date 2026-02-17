// ============================================================
// HRBR Dashboard — Utility Functions
// ============================================================

/**
 * Format seconds into human-readable duration string
 * e.g. 7423 → "2h 3m 43s"
 */
function formatDuration(minutes) {
  if (minutes == null || isNaN(minutes)) return '--';
  const h = Math.floor(minutes / 60);
  const m = Math.round(minutes % 60);
  if (h > 0) return `${h}h ${m}m`;
  return `${m}m`;
}

/**
 * Format uptime from seconds
 */
function formatUptime(seconds) {
  if (seconds == null) return '--';
  const d = Math.floor(seconds / 86400);
  const h = Math.floor((seconds % 86400) / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = seconds % 60;
  if (d > 0) return `${d}d ${h}h ${m}m`;
  if (h > 0) return `${h}h ${m}m ${s}s`;
  return `${m}m ${s}s`;
}

/**
 * Format timestamp to HH:MM:SS
 */
function formatTime(date) {
  return date.toLocaleTimeString('en-GB', { hour12: false });
}

/**
 * Format a Unix timestamp (seconds) to locale time
 */
function formatUnixTime(ts) {
  return new Date(ts * 1000).toLocaleTimeString('en-GB', { hour12: false });
}

/**
 * Format Unix timestamp to date + time string (e.g., "16 Feb 14:32")
 */
function formatDateTime(unixTs) {
  if (!unixTs) return '--';
  const d = new Date(unixTs * 1000);
  return d.toLocaleDateString('en-GB', { day: '2-digit', month: 'short' }) + ' ' +
         d.toLocaleTimeString('en-GB', { hour12: false, hour: '2-digit', minute: '2-digit' });
}

/**
 * Parse ISO 8601 or common date string to Unix timestamp (seconds)
 */
function parseTimestamp(str) {
  if (!str) return null;
  // Try as number first (Unix seconds or milliseconds)
  const num = Number(str);
  if (!isNaN(num)) {
    return num > 1e12 ? num / 1000 : num; // ms vs seconds
  }
  // Try as date string
  const d = new Date(str);
  return isNaN(d.getTime()) ? null : d.getTime() / 1000;
}

/**
 * Round a number to N decimal places
 */
function roundTo(val, decimals) {
  if (val == null || isNaN(val)) return '--';
  return Number(val).toFixed(decimals);
}

/**
 * Safe JSON parse with fallback
 */
function safeParseJSON(str) {
  try {
    return JSON.parse(str);
  } catch (e) {
    console.warn('JSON parse error:', e);
    return null;
  }
}

/**
 * Set text content of element by ID, with optional fallback
 */
function setText(id, value, fallback) {
  const el = document.getElementById(id);
  if (el) el.textContent = (value != null && value !== '') ? value : (fallback || '--');
}

/**
 * Add/remove CSS class based on condition
 */
function toggleClass(id, className, condition) {
  const el = document.getElementById(id);
  if (el) el.classList.toggle(className, condition);
}
