// ============================================================
// HRBR Dashboard — Logging & Playback Engine
// ============================================================

// API base URL resolved from CONFIG (loaded in app.js before DOMContentLoaded)
function getApiBase() {
  return (typeof CONFIG !== 'undefined' && CONFIG.api && CONFIG.api.baseUrl)
    ? CONFIG.api.baseUrl
    : `http://${window.location.hostname || 'localhost'}:8081/api`;
}

let playbackMode = false;
let playbackData = [];      // vitals rows from API
let playbackEpochs = [];    // epoch rows from API
let playbackIndex = 0;
let playbackTimer = null;
let playbackSpeed = 1;
let playbackPaused = true;

// ---- Session Browser ----

function openSessionBrowser() {
  const modal = document.getElementById('session-modal');
  if (!modal) return;
  modal.style.display = 'flex';
  fetchSessions();
  // Pre-fill custom range with last 2 hours
  const now = new Date();
  const twoHoursAgo = new Date(now.getTime() - 2 * 3600 * 1000);
  const startInput = document.getElementById('range-start');
  const endInput = document.getElementById('range-end');
  if (startInput) startInput.value = toLocalISOString(twoHoursAgo);
  if (endInput) endInput.value = toLocalISOString(now);
}

function closeSessionModal() {
  const modal = document.getElementById('session-modal');
  if (modal) modal.style.display = 'none';
}

function toLocalISOString(date) {
  const pad = n => String(n).padStart(2, '0');
  return `${date.getFullYear()}-${pad(date.getMonth()+1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

async function fetchSessions(retries = 2) {
  const list = document.getElementById('session-list');
  if (!list) return;
  list.innerHTML = '<div style="color:var(--text-muted);padding:0.5rem;">Loading sessions...</div>';

  for (let attempt = 0; attempt <= retries; attempt++) {
    try {
      const boardParam = selectedDevice ? `?board_id=${encodeURIComponent(selectedDevice)}` : '';
      const resp = await fetch(`${getApiBase()}/sessions${boardParam}`);
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const sessions = await resp.json();

      if (!sessions || sessions.length === 0) {
        list.innerHTML = '<div style="color:var(--text-muted);padding:0.5rem;">No sessions found. Use custom time range below to load raw data.</div>';
        return;
      }

      list.innerHTML = sessions.map(s => `
        <div class="session-item" onclick="loadSession(${s.id})">
          <div class="session-date">${formatDateTime(s.start_time)}</div>
          <div class="session-meta">
            Duration: ${formatDuration(s.sleep_time_min)} | Efficiency: ${s.efficiency ? Math.round(s.efficiency) + '%' : '--'}
            | Epochs: ${s.total_epochs || 0}
          </div>
        </div>
      `).join('');
      return; // Success
    } catch (e) {
      if (attempt < retries) {
        list.innerHTML = `<div style="color:var(--text-muted);padding:0.5rem;">Retrying... (${attempt + 1}/${retries})</div>`;
        await new Promise(r => setTimeout(r, 2000));
        continue;
      }
      list.innerHTML = `<div style="color:var(--red);padding:0.5rem;">Failed to load sessions: ${e.message}</div>`;
    }
  }
}

async function loadSession(sessionId) {
  closeSessionModal();

  try {
    // Fetch session with epochs
    const sessResp = await fetch(`${getApiBase()}/sessions/${sessionId}`);
    const session = await sessResp.json();
    if (!session) throw new Error('Session not found');

    // Fetch vitals for this session's time range
    const params = new URLSearchParams({
      start: session.start_time,
      end: session.end_time || (Date.now() / 1000),
      limit: 10000
    });
    if (session.board_id) params.set('board_id', session.board_id);

    const vitalsResp = await fetch(`${getApiBase()}/vitals?${params}`);
    playbackData = await vitalsResp.json();
    playbackEpochs = session.epochs || [];

    // Sort chronologically
    playbackData.sort((a, b) => a.timestamp - b.timestamp);
    playbackEpochs.sort((a, b) => a.timestamp - b.timestamp);

    enterPlaybackMode();
    addLog('playback', `Loaded session #${sessionId}: ${playbackData.length} vitals, ${playbackEpochs.length} epochs`);
  } catch (e) {
    addLog('playback', `Failed to load session: ${e.message}`);
  }
}

async function loadCustomRange() {
  const startInput = document.getElementById('range-start');
  const endInput = document.getElementById('range-end');
  if (!startInput || !endInput) return;

  const startTs = new Date(startInput.value).getTime() / 1000;
  const endTs = new Date(endInput.value).getTime() / 1000;
  if (isNaN(startTs) || isNaN(endTs) || endTs <= startTs) {
    alert('Invalid time range');
    return;
  }

  closeSessionModal();

  try {
    const params = new URLSearchParams({ start: startTs, end: endTs, limit: 10000 });
    if (selectedDevice) params.set('board_id', selectedDevice);

    const [vitalsResp, epochsResp] = await Promise.all([
      fetch(`${getApiBase()}/vitals?${params}`),
      fetch(`${getApiBase()}/epochs?${params}`)
    ]);

    if (!vitalsResp.ok) throw new Error(`Vitals API returned HTTP ${vitalsResp.status}`);
    playbackData = await vitalsResp.json();
    playbackEpochs = epochsResp.ok ? await epochsResp.json() : [];

    playbackData.sort((a, b) => a.timestamp - b.timestamp);
    playbackEpochs.sort((a, b) => a.timestamp - b.timestamp);

    if (playbackData.length === 0) {
      addLog('playback', 'No vitals data found in the selected range');
      return;
    }

    enterPlaybackMode();
    addLog('playback', `Loaded ${playbackData.length} vitals, ${playbackEpochs.length} epochs`);
  } catch (e) {
    addLog('playback', `Failed to load data: ${e.message}`);
  }
}

// ---- CSV Download ----

function downloadCSV() {
  if (playbackData.length === 0) {
    alert('No data loaded. Use History to load data first.');
    return;
  }

  const headers = ['timestamp', 'datetime', 'board_id', 'hr', 'br', 'distance', 'presence', 'lux',
                   'total_phase', 'breath_phase', 'heart_phase', 'uptime_ms'];
  const rows = playbackData.map(row => {
    const dt = new Date(row.timestamp * 1000).toISOString();
    return [
      row.timestamp, dt, row.board_id || '',
      row.hr != null ? row.hr : '', row.br != null ? row.br : '',
      row.distance != null ? row.distance : '',
      row.presence != null ? (row.presence ? 1 : 0) : '',
      row.lux != null ? row.lux : '',
      row.total_phase != null ? row.total_phase : '',
      row.breath_phase != null ? row.breath_phase : '',
      row.heart_phase != null ? row.heart_phase : '',
      row.uptime_ms != null ? row.uptime_ms : ''
    ].join(',');
  });

  const csv = [headers.join(','), ...rows].join('\n');
  const blob = new Blob([csv], { type: 'text/csv' });
  const url = URL.createObjectURL(blob);

  const startDt = new Date(playbackData[0].timestamp * 1000);
  const dateStr = startDt.toISOString().slice(0, 10);
  const filename = `hrbr_vitals_${dateStr}.csv`;

  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

async function downloadRangeCSV() {
  const startInput = document.getElementById('range-start');
  const endInput = document.getElementById('range-end');
  if (!startInput || !endInput) return;

  const startTs = new Date(startInput.value).getTime() / 1000;
  const endTs = new Date(endInput.value).getTime() / 1000;
  if (isNaN(startTs) || isNaN(endTs) || endTs <= startTs) {
    alert('Invalid time range');
    return;
  }

  try {
    const params = new URLSearchParams({ start: startTs, end: endTs, limit: 10000 });
    if (selectedDevice) params.set('board_id', selectedDevice);

    const resp = await fetch(`${getApiBase()}/vitals?${params}`);
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    const data = await resp.json();

    if (data.length === 0) {
      alert('No data found in the selected range');
      return;
    }

    data.sort((a, b) => a.timestamp - b.timestamp);

    const headers = ['timestamp', 'datetime', 'board_id', 'hr', 'br', 'distance', 'presence', 'lux',
                     'total_phase', 'breath_phase', 'heart_phase', 'uptime_ms'];
    const rows = data.map(row => {
      const dt = new Date(row.timestamp * 1000).toISOString();
      return [
        row.timestamp, dt, row.board_id || '',
        row.hr != null ? row.hr : '', row.br != null ? row.br : '',
        row.distance != null ? row.distance : '',
        row.presence != null ? (row.presence ? 1 : 0) : '',
        row.lux != null ? row.lux : '',
        row.total_phase != null ? row.total_phase : '',
        row.breath_phase != null ? row.breath_phase : '',
        row.heart_phase != null ? row.heart_phase : '',
        row.uptime_ms != null ? row.uptime_ms : ''
      ].join(',');
    });

    const csv = [headers.join(','), ...rows].join('\n');
    const blob = new Blob([csv], { type: 'text/csv' });
    const url = URL.createObjectURL(blob);

    const dateStr = new Date(startTs * 1000).toISOString().slice(0, 10);
    const filename = `hrbr_vitals_${dateStr}.csv`;

    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  } catch (e) {
    alert(`Failed to download: ${e.message}`);
  }
}

// ---- Playback Mode Control ----

function enterPlaybackMode() {
  playbackMode = true;
  playbackIndex = 0;
  playbackPaused = true;
  playbackSpeed = 1;

  // Clear live charts
  clearAllCharts();
  clearDashboardUI();

  // Show playback bar
  const bar = document.getElementById('playback-bar');
  if (bar) bar.style.display = 'block';

  // Update scrubber range
  const scrubber = document.getElementById('pb-scrubber');
  if (scrubber) {
    scrubber.min = 0;
    scrubber.max = Math.max(0, playbackData.length - 1);
    scrubber.value = 0;
  }

  // Show time labels
  if (playbackData.length > 0) {
    setText('pb-start-time', formatUnixTime(playbackData[0].timestamp));
    setText('pb-end-time', formatUnixTime(playbackData[playbackData.length - 1].timestamp));
    setText('pb-current-time', formatUnixTime(playbackData[0].timestamp));
  }

  // Update speed selector
  const speedSel = document.getElementById('pb-speed');
  if (speedSel) speedSel.value = '1';

  updatePlaybackStatus();

  // Update header to show playback mode
  const badge = document.getElementById('device-badge');
  if (badge) badge.title = 'PLAYBACK MODE';
  updateDeviceStatus('playback');
}

function exitPlaybackMode() {
  playbackMode = false;
  stopPlaybackTimer();
  playbackData = [];
  playbackEpochs = [];
  playbackIndex = 0;

  // Hide playback bar
  const bar = document.getElementById('playback-bar');
  if (bar) bar.style.display = 'none';

  // Clear and restore live mode
  clearAllCharts();
  clearDashboardUI();
  resetDeviceState();

  addLog('playback', 'Exited playback — back to live mode');
}

function playPause() {
  if (playbackData.length === 0) return;

  if (playbackPaused) {
    // If at end, restart from beginning
    if (playbackIndex >= playbackData.length) {
      playbackIndex = 0;
      clearAllCharts();
    }
    playbackPaused = false;
    startPlaybackTimer();
  } else {
    playbackPaused = true;
    stopPlaybackTimer();
  }
  updatePlaybackStatus();
}

function setPlaybackSpeed(speed) {
  playbackSpeed = speed;
  if (!playbackPaused) {
    stopPlaybackTimer();
    startPlaybackTimer();
  }
}

function startPlaybackTimer() {
  stopPlaybackTimer();
  // Base interval: detect from data or default to 5s
  let baseIntervalMs = 5000;
  if (playbackData.length > 1) {
    const gap = (playbackData[1].timestamp - playbackData[0].timestamp) * 1000;
    if (gap > 0 && gap < 60000) baseIntervalMs = gap;
  }
  const intervalMs = Math.max(50, baseIntervalMs / playbackSpeed);
  playbackTimer = setInterval(playbackTick, intervalMs);
}

function stopPlaybackTimer() {
  if (playbackTimer) {
    clearInterval(playbackTimer);
    playbackTimer = null;
  }
}

function playbackTick() {
  if (playbackIndex >= playbackData.length) {
    playbackPaused = true;
    stopPlaybackTimer();
    updatePlaybackStatus();
    return;
  }

  const row = playbackData[playbackIndex];

  // Shape data like MQTT vitals message
  const data = {
    board: row.board_id,
    hr: row.hr,
    rr: row.br,
    distance: row.distance,
    presence: row.presence,
    lux: row.lux,
    total_phase: row.total_phase,
    breath_phase: row.breath_phase,
    heart_phase: row.heart_phase,
    uptime_ms: row.uptime_ms
  };

  // Update UI
  populateVitalsUI(data);
  updateVitalsCharts(data, row.timestamp);

  // Check for matching epoch
  const epoch = findEpochForTimestamp(row.timestamp);
  if (epoch) {
    handleSleepStage(epoch);
  }

  // Update scrubber and time display
  const scrubber = document.getElementById('pb-scrubber');
  if (scrubber) scrubber.value = playbackIndex;
  setText('pb-current-time', formatUnixTime(row.timestamp));

  playbackIndex++;
}

function scrubTo(index) {
  playbackPaused = true;
  stopPlaybackTimer();
  playbackIndex = Math.max(0, Math.min(index, playbackData.length - 1));

  // Clear charts and replay from start to index
  clearAllCharts();

  // Batch push all data points up to index
  for (let i = 0; i <= playbackIndex; i++) {
    const row = playbackData[i];
    const timeLabel = formatUnixTime(row.timestamp);

    if (row.hr != null) {
      hrBuffer.labels.push(timeLabel);
      hrBuffer.values.push(row.hr);
      if (hrBuffer.labels.length > MAX_POINTS) { hrBuffer.labels.shift(); hrBuffer.values.shift(); }
    }
    if (row.br != null) {
      brBuffer.labels.push(timeLabel);
      brBuffer.values.push(row.br);
      if (brBuffer.labels.length > MAX_POINTS) { brBuffer.labels.shift(); brBuffer.values.shift(); }
    }
    if (row.distance != null) {
      distBuffer.labels.push(timeLabel);
      distBuffer.values.push(row.distance);
      if (distBuffer.labels.length > MAX_POINTS) { distBuffer.labels.shift(); distBuffer.values.shift(); }
    }
  }

  // Batch update charts (single render)
  hrChart.data.labels = hrBuffer.labels;
  hrChart.data.datasets[0].data = hrBuffer.values;
  hrChart.update('none');

  brChart.data.labels = brBuffer.labels;
  brChart.data.datasets[0].data = brBuffer.values;
  brChart.update('none');

  distChart.data.labels = distBuffer.labels;
  distChart.data.datasets[0].data = distBuffer.values;
  distChart.update('none');

  // Update current vitals display
  if (playbackData[playbackIndex]) {
    const row = playbackData[playbackIndex];
    populateVitalsUI({
      board: row.board_id, hr: row.hr, rr: row.br, distance: row.distance,
      presence: row.presence, lux: row.lux, total_phase: row.total_phase,
      breath_phase: row.breath_phase, heart_phase: row.heart_phase, uptime_ms: row.uptime_ms
    });
    setText('pb-current-time', formatUnixTime(row.timestamp));
  }

  updatePlaybackStatus();
}

function findEpochForTimestamp(ts) {
  // Find epoch closest to this timestamp (within 30s)
  for (let i = 0; i < playbackEpochs.length; i++) {
    const diff = Math.abs(playbackEpochs[i].timestamp - ts);
    if (diff < 15) return playbackEpochs[i];
  }
  return null;
}

function updatePlaybackStatus() {
  const btn = document.getElementById('pb-play');
  if (btn) btn.innerHTML = playbackPaused ? '&#x25B6;' : '&#x23F8;';

  const label = document.getElementById('pb-status');
  if (label) {
    if (playbackIndex >= playbackData.length) {
      label.textContent = 'Finished';
    } else {
      label.textContent = playbackPaused ? 'Paused' : `Playing ${playbackSpeed}x`;
    }
  }
}
