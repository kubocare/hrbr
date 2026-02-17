// ============================================================
// HRBR Dashboard — Main Application (MQTT Connection & Routing)
// ============================================================

// ---- Runtime Configuration (loaded from config.json) ----
let CONFIG = {
  mqtt: {
    url: `ws://${window.location.hostname || 'localhost'}:9001`,
    username: '',
    password: '',
    clientIdPrefix: 'hrbr-dashboard'
  },
  api: {
    baseUrl: `http://${window.location.hostname || 'localhost'}:8081/api`
  }
};

async function loadConfig() {
  try {
    const resp = await fetch('config.json');
    if (resp.ok) {
      const json = await resp.json();
      if (json.mqtt) CONFIG.mqtt = { ...CONFIG.mqtt, ...json.mqtt };
      if (json.api) CONFIG.api = { ...CONFIG.api, ...json.api };
      console.log('Config loaded from config.json');
    }
  } catch (e) {
    console.warn('config.json not found, using defaults');
  }
}

const TOPICS = {
  vitals: 'vitals',
  target: 'target',
  status: 'status',
  lwt: 'lwt',
  sleep: 'sleep/#',
  cmd: 'cmd/#'
};

let mqttClient = null;
let messageCount = 0;

// ---- Device Discovery & Selection ----
let discoveredDevices = {};  // { boardId: { lastSeen: Date, msgCount: 0 } }
let selectedDevice = null;   // Currently selected board ID

// ---- Device Liveness Tracking (for selected device) ----
const DEVICE_TIMEOUT_MS = 15000;
let lastVitalsTime = null;
let vitalsCount = 0;
let deviceOnline = false;

/**
 * Get the command topic for a given device ID
 * Derives from board ID pattern: KC2507V005 → cmd/V005
 */
function getCmdTopic(boardId) {
  // Try to extract the short ID (last 4 chars after "KC2507")
  if (boardId && boardId.startsWith('KC')) {
    const shortId = boardId.replace(/^KC\d{4}/, '');
    if (shortId) return 'cmd/' + shortId;
  }
  return 'cmd/' + boardId;
}

/**
 * Get sleep topics for a given device
 */
function getSleepTopic(boardId) {
  const shortId = boardId.startsWith('KC') ? boardId.replace(/^KC\d{4}/, '') : boardId;
  return 'sleep/' + shortId;
}

// ---- MQTT Connection ----
function connectMQTT() {
  const clientId = CONFIG.mqtt.clientIdPrefix + '-' + Math.random().toString(16).substr(2, 8);

  updateBrokerStatus('reconnecting');

  const mqttOptions = {
    clientId: clientId,
    clean: true,
    reconnectPeriod: 3000,
    connectTimeout: 10000
  };

  if (CONFIG.mqtt.username) {
    mqttOptions.username = CONFIG.mqtt.username;
    mqttOptions.password = CONFIG.mqtt.password;
  }

  mqttClient = mqtt.connect(CONFIG.mqtt.url, mqttOptions);

  mqttClient.on('connect', () => {
    console.log('MQTT broker connected');
    updateBrokerStatus('connected');

    // Reset state
    discoveredDevices = {};
    resetDeviceState();
    updateDeviceSelector();

    // Subscribe to all topics (wildcard for sleep and cmd)
    mqttClient.subscribe(TOPICS.vitals);
    mqttClient.subscribe(TOPICS.target);
    mqttClient.subscribe(TOPICS.status);
    mqttClient.subscribe(TOPICS.lwt);
    mqttClient.subscribe(TOPICS.sleep);
    mqttClient.subscribe(TOPICS.cmd);

    addLog('system', 'Broker connected. Discovering devices...');
  });

  mqttClient.on('message', (topic, message) => {
    const data = safeParseJSON(message.toString());
    if (!data) return;

    messageCount++;
    setText('msg-count', messageCount);

    // Auto-discover devices from any message with a "board" field
    if (data.board) {
      registerDevice(data.board);
    }

    // Route by topic prefix
    if (topic === 'vitals') {
      if (isSelectedDevice(data)) handleVitals(data);
    } else if (topic === 'target') {
      if (isSelectedDevice(data)) handleTarget(data);
    } else if (topic === 'status') {
      if (isSelectedDevice(data)) handleStatus(data);
    } else if (topic === 'lwt') {
      if (isSelectedDevice(data)) handleLWT(data);
    } else if (topic.startsWith('sleep/') && topic.endsWith('/summary')) {
      if (isSelectedSleepTopic(topic) && !(typeof playbackMode !== 'undefined' && playbackMode)) handleSleepSummary(data);
    } else if (topic.startsWith('sleep/')) {
      if (isSelectedSleepTopic(topic) && !(typeof playbackMode !== 'undefined' && playbackMode)) handleSleepStage(data);
    }
  });

  mqttClient.on('error', (err) => {
    console.error('MQTT error:', err);
    updateBrokerStatus('disconnected');
  });

  mqttClient.on('close', () => {
    updateBrokerStatus('reconnecting');
    updateDeviceStatus('unknown');
  });

  mqttClient.on('reconnect', () => {
    updateBrokerStatus('reconnecting');
  });
}

// ---- Device Discovery ----

function registerDevice(boardId) {
  const isNew = !discoveredDevices[boardId];
  discoveredDevices[boardId] = {
    lastSeen: new Date(),
    msgCount: (discoveredDevices[boardId]?.msgCount || 0) + 1
  };
  if (isNew) {
    addLog('discovery', `New device found: ${boardId}`);
    updateDeviceSelector();

    // Auto-select the first discovered device if none selected
    if (!selectedDevice) {
      selectedDevice = boardId;
      const sel = document.getElementById('device-selector');
      if (sel) sel.value = boardId;
      onDeviceSelected();

      // Auto-ping to populate device info (WiFi SSID, firmware, etc.)
      setTimeout(() => sendPing(), 500);
    }
  }
}

function updateDeviceSelector() {
  const sel = document.getElementById('device-selector');
  if (!sel) return;

  const currentVal = sel.value;
  const devices = Object.keys(discoveredDevices).sort();

  // Clear and rebuild options
  sel.innerHTML = '<option value="">-- Select Device --</option>';
  devices.forEach(id => {
    const opt = document.createElement('option');
    opt.value = id;
    opt.textContent = id;
    sel.appendChild(opt);
  });

  // Restore selection
  if (currentVal && devices.includes(currentVal)) {
    sel.value = currentVal;
  } else if (selectedDevice && devices.includes(selectedDevice)) {
    sel.value = selectedDevice;
  }
}

function onDeviceSelected() {
  const sel = document.getElementById('device-selector');
  const newDevice = sel ? sel.value : '';

  if (newDevice === selectedDevice) return;

  selectedDevice = newDevice || null;

  // Reset liveness tracking and UI for new device
  resetDeviceState();
  clearDashboardUI();

  if (selectedDevice) {
    addLog('system', `Switched to device: ${selectedDevice}`);
  } else {
    addLog('system', 'No device selected');
    updateDeviceStatus('offline');
  }
}

function resetDeviceState() {
  vitalsCount = 0;
  deviceOnline = false;
  lastVitalsTime = null;
  updateDeviceStatus('offline');
  setStaleUI(true);
  setText('last-msg-time', '--');
  setText('data-age', '--');
}

function clearDashboardUI() {
  // Clear stat cards
  ['hr-value', 'br-value', 'dist-value', 'lux-value',
   'movement-value', 'hrv-value', 'breath-amp-value', 'breath-reg-value'].forEach(id => setText(id, '--'));
  setText('presence-text', '--');
  setText('target-count', '0');
  setText('phase-total', '--');
  setText('phase-breath', '--');
  setText('phase-heart', '--');
  setText('device-uptime', '--');

  // Clear device info
  ['info-board', 'info-fw', 'info-radar-fw', 'info-mac', 'info-ssid',
   'info-rssi', 'info-ip', 'info-vitals-int', 'info-uptime'].forEach(id => setText(id, '--'));

  const presenceDot = document.getElementById('presence-dot');
  if (presenceDot) presenceDot.classList.remove('active');

  // Clear charts
  clearAllCharts();
}

function isSelectedDevice(data) {
  if (!selectedDevice) return false;
  return data.board === selectedDevice;
}

function isSelectedSleepTopic(topic) {
  if (!selectedDevice) return false;
  const sleepTopic = getSleepTopic(selectedDevice);
  return topic.startsWith(sleepTopic);
}

// ---- Message Handlers ----

function handleVitals(data) {
  if (typeof playbackMode !== 'undefined' && playbackMode) return;
  const now = new Date();
  vitalsCount++;

  if (vitalsCount === 1) {
    lastVitalsTime = now;
    setText('last-msg-time', formatTime(now));
    updateDeviceStatus('waiting');
    addLog('vitals', `First message from ${data.board} (may be retained). Waiting for next...`);
    populateVitalsUI(data);
    return;
  }

  lastVitalsTime = now;
  setText('last-msg-time', formatTime(now));

  if (!deviceOnline) {
    deviceOnline = true;
    updateDeviceStatus('online');
    addLog('system', `${data.board} confirmed online (live data flowing)`);
  }

  populateVitalsUI(data);
  updateVitalsCharts(data);

  addLog('vitals', `HR:${roundTo(data.hr,1)} BR:${roundTo(data.rr,1)} Dist:${roundTo(data.distance,2)} Lux:${data.lux}`);
}

function populateVitalsUI(data) {
  setText('hr-value', data.hr != null ? roundTo(data.hr, 1) : '--');
  setText('br-value', data.rr != null ? roundTo(data.rr, 1) : '--');
  setText('dist-value', data.distance != null ? roundTo(data.distance, 2) : '--');
  setText('lux-value', data.lux != null ? data.lux : '--');

  const presenceDot = document.getElementById('presence-dot');
  const presenceText = document.getElementById('presence-text');
  if (presenceDot && presenceText) {
    presenceDot.classList.toggle('active', data.presence === true);
    presenceText.textContent = data.presence ? 'Detected' : 'No one';
  }

  if (data.total_phase != null) {
    setText('phase-total', roundTo(data.total_phase, 3));
    setText('phase-breath', roundTo(data.breath_phase, 3));
    setText('phase-heart', roundTo(data.heart_phase, 3));
  }

  if (data.uptime_ms != null) {
    setText('device-uptime', formatUptime(Math.floor(data.uptime_ms / 1000)));
  }
}

function handleTarget(data) {
  if (typeof playbackMode !== 'undefined' && playbackMode) return;
  if (deviceOnline) {
    updateTargetChart(data);
  }
  if (data.target_count != null) {
    setText('target-count', data.target_count);
  }
  addLog('target', `${data.target_count} target(s)`);
}

function handleStatus(data) {
  if (data.firmware_version) setText('info-fw', data.firmware_version);
  if (data.radar_firmware) setText('info-radar-fw', data.radar_firmware);
  if (data.mac_address) setText('info-mac', data.mac_address);
  if (data.wifi_ssid) setText('info-ssid', data.wifi_ssid);
  if (data.wifi_rssi != null) setText('info-rssi', data.wifi_rssi + ' dBm');
  if (data.ip_address) setText('info-ip', data.ip_address);
  if (data.vitals_interval != null) setText('info-vitals-int', (data.vitals_interval / 1000) + 's');
  if (data.uptime_s != null) setText('device-uptime', formatUptime(data.uptime_s));
  if (data.board) setText('info-board', data.board);

  addLog('status', `FW:${data.firmware_version} RSSI:${data.wifi_rssi}dBm`);
}

function handleLWT(data) {
  const status = data.status || 'unknown';
  addLog('lwt', `LWT: ${data.board || '?'} → ${status}`);
}

// ---- Broker Connection Status ----
function updateBrokerStatus(state) {
  const dot = document.getElementById('conn-dot');
  const label = document.getElementById('conn-label');
  if (!dot || !label) return;

  dot.className = 'connection-dot';
  switch (state) {
    case 'connected':
      dot.classList.add('connected');
      label.textContent = 'Broker: Connected';
      break;
    case 'reconnecting':
      dot.classList.add('reconnecting');
      label.textContent = 'Broker: Reconnecting...';
      break;
    default:
      label.textContent = 'Broker: Disconnected';
  }
}

// ---- Device Liveness Status ----
function updateDeviceStatus(state) {
  const dot = document.getElementById('device-dot');
  const label = document.getElementById('device-label');
  if (!dot || !label) return;

  dot.className = 'connection-dot';
  switch (state) {
    case 'online':
      dot.classList.add('connected');
      label.textContent = 'Device: Online';
      break;
    case 'waiting':
      dot.classList.add('reconnecting');
      label.textContent = 'Device: Waiting...';
      break;
    case 'playback':
      dot.classList.add('reconnecting');
      label.textContent = 'Mode: Playback';
      break;
    case 'stale':
      label.textContent = 'Device: Stale';
      break;
    case 'offline':
      label.textContent = 'Device: Offline';
      break;
    default:
      label.textContent = 'Device: Unknown';
  }
}

// ---- Grey out stat cards when data is stale ----
function setStaleUI(isStale) {
  const cards = document.querySelectorAll('.stat-card');
  cards.forEach(card => {
    card.style.opacity = isStale ? '0.4' : '1';
  });
}

// ---- Command Functions ----
function sendPing() {
  if (!mqttClient || !mqttClient.connected || !selectedDevice) return;
  const topic = getCmdTopic(selectedDevice);
  mqttClient.publish(topic, 'ping');
  addLog('cmd', `Sent ping to ${topic}`);
}

function sendReboot() {
  if (!mqttClient || !mqttClient.connected || !selectedDevice) return;
  if (confirm(`Reboot device ${selectedDevice}?`)) {
    const topic = getCmdTopic(selectedDevice);
    mqttClient.publish(topic, 'reboot');
    addLog('cmd', `Sent reboot to ${topic}`);
  }
}

function setVitalsInterval() {
  const input = document.getElementById('interval-input');
  if (!input || !mqttClient || !mqttClient.connected || !selectedDevice) return;
  const val = parseInt(input.value, 10);
  if (isNaN(val) || val < 1) {
    alert('Enter a valid interval in seconds (min 1)');
    return;
  }
  const topic = getCmdTopic(selectedDevice);
  const payload = JSON.stringify({ set_config: { vitals_interval: val * 1000 } });
  mqttClient.publish(topic, payload);
  addLog('cmd', `Set vitals interval to ${val}s on ${topic}`);
}

function sendSetWifi() {
  if (!mqttClient || !mqttClient.connected || !selectedDevice) return;
  const ssid = document.getElementById('wifi-ssid-input');
  const pass = document.getElementById('wifi-pass-input');
  if (!ssid || !pass) return;
  const ssidVal = ssid.value.trim();
  const passVal = pass.value;
  if (!ssidVal) {
    alert('Enter a WiFi SSID');
    return;
  }
  if (!confirm(`Change WiFi to "${ssidVal}"?\n\nThe device will reboot and connect to the new network. If the new WiFi or MQTT broker is unreachable, it will auto-revert to default.`)) return;
  const topic = getCmdTopic(selectedDevice);
  const payload = JSON.stringify({ set_wifi: { ssid: ssidVal, password: passVal } });
  mqttClient.publish(topic, payload);
  addLog('cmd', `Sent WiFi config (SSID: ${ssidVal}) to ${topic} — device will reboot`);
  ssid.value = '';
  pass.value = '';
}

function sendClearWifi() {
  if (!mqttClient || !mqttClient.connected || !selectedDevice) return;
  if (!confirm(`Reset WiFi to default (Airtel_KuboCareLab)?\n\nThe device will reboot and connect to the default network.`)) return;
  const topic = getCmdTopic(selectedDevice);
  const payload = JSON.stringify({ clear_wifi: true });
  mqttClient.publish(topic, payload);
  addLog('cmd', `Sent clear WiFi to ${topic} — device will reboot to default`);
}

// ---- Activity Log ----
const MAX_LOG_ENTRIES = 50;

function addLog(topic, message) {
  const log = document.getElementById('log-container');
  if (!log) return;

  const entry = document.createElement('div');
  entry.className = 'log-entry';
  entry.innerHTML = `<span class="log-time">${formatTime(new Date())}</span><span class="log-topic">[${topic}]</span>${message}`;

  log.prepend(entry);

  while (log.children.length > MAX_LOG_ENTRIES) {
    log.removeChild(log.lastChild);
  }
}

// ---- Periodic Liveness & Stale Data Check (every 5s) ----
setInterval(() => {
  if (!selectedDevice || !lastVitalsTime) {
    setText('data-age', '--');
    setStaleUI(true);
    return;
  }

  const ageMs = Date.now() - lastVitalsTime.getTime();
  const ageSec = Math.round(ageMs / 1000);

  if (ageMs > DEVICE_TIMEOUT_MS) {
    if (deviceOnline) {
      deviceOnline = false;
      updateDeviceStatus('stale');
      addLog('system', 'Device data stale — no vitals for ' + ageSec + 's');
    }
    setText('data-age', ageSec + 's ago');
    toggleClass('data-age', 'stage-awake', true);
    setStaleUI(true);
  } else if (deviceOnline) {
    setText('data-age', 'Live');
    toggleClass('data-age', 'stage-awake', false);
    setStaleUI(false);
  } else {
    setText('data-age', 'Verifying...');
    toggleClass('data-age', 'stage-awake', false);
    setStaleUI(true);
  }
}, 5000);

// ---- Initialize Everything ----
document.addEventListener('DOMContentLoaded', async () => {
  await loadConfig();
  initCharts();
  initHypnogram();
  if (typeof initMobile === 'function') initMobile();
  connectMQTT();
  setStaleUI(true);
});
