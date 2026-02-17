// ============================================================
// HRBR Dashboard — Apple Watch CSV Overlay & Comparison
// ============================================================

let csvData = null;           // { timestamps: [], hr: [], br: [] }
let csvOverlayEnabled = false;
let csvFileName = '';

// ---- CSV Upload & Parsing ----

function handleCSVUpload(event) {
  const file = event.target.files[0];
  if (!file) return;

  csvFileName = file.name;
  setText('csv-filename', csvFileName);

  const reader = new FileReader();
  reader.onload = function(e) {
    try {
      csvData = parseCSV(e.target.result);
      if (!csvData || csvData.timestamps.length === 0) {
        alert('No valid data found in CSV. Expected columns: timestamp/time/date + hr/heart_rate/bpm');
        csvData = null;
        return;
      }
      addLog('csv', `Loaded ${csvData.timestamps.length} rows from ${csvFileName}`
        + (csvData.br.some(v => v !== null) ? ' (HR + BR)' : ' (HR only)'));

      // Enable toggle button
      const btn = document.getElementById('csv-toggle');
      if (btn) { btn.disabled = false; btn.textContent = 'Show Overlay'; }
      const clearBtn = document.getElementById('csv-clear');
      if (clearBtn) clearBtn.style.display = 'inline-block';

      // Auto-apply overlay
      csvOverlayEnabled = true;
      if (btn) btn.textContent = 'Hide Overlay';
      applyOverlay();
    } catch (err) {
      alert('Error parsing CSV: ' + err.message);
      csvData = null;
    }
  };
  reader.readAsText(file);
}

function parseCSV(text) {
  const lines = text.trim().split(/\r?\n/);
  if (lines.length < 2) return null;

  // Parse header
  const headers = lines[0].split(',').map(h => h.trim().toLowerCase().replace(/['"]/g, ''));
  const cols = detectColumns(headers);
  if (!cols.timestampCol || !cols.hrCol) return null;

  const tsIdx = headers.indexOf(cols.timestampCol);
  const hrIdx = headers.indexOf(cols.hrCol);
  const brIdx = cols.brCol ? headers.indexOf(cols.brCol) : -1;

  const result = { timestamps: [], hr: [], br: [] };

  for (let i = 1; i < lines.length; i++) {
    const fields = splitCSVLine(lines[i]);
    if (fields.length <= Math.max(tsIdx, hrIdx)) continue;

    const ts = parseTimestamp(fields[tsIdx].trim().replace(/['"]/g, ''));
    const hr = parseFloat(fields[hrIdx]);
    if (ts === null || isNaN(hr)) continue;

    result.timestamps.push(ts);
    result.hr.push(hr);
    result.br.push(brIdx >= 0 && fields[brIdx] ? parseFloat(fields[brIdx]) || null : null);
  }

  return result;
}

function splitCSVLine(line) {
  const fields = [];
  let current = '';
  let inQuotes = false;
  for (let i = 0; i < line.length; i++) {
    const ch = line[i];
    if (ch === '"') { inQuotes = !inQuotes; continue; }
    if (ch === ',' && !inQuotes) { fields.push(current); current = ''; continue; }
    current += ch;
  }
  fields.push(current);
  return fields;
}

function detectColumns(headers) {
  const result = { timestampCol: null, hrCol: null, brCol: null };

  const tsPatterns = ['timestamp', 'time', 'date', 'datetime', 'created', 'startdate'];
  const hrPatterns = ['hr', 'heart_rate', 'heartrate', 'heart rate', 'bpm', 'pulse', 'value'];
  const brPatterns = ['br', 'breath_rate', 'breathrate', 'breathing_rate', 'resp', 'respiratory', 'rr'];

  for (const h of headers) {
    if (!result.timestampCol && tsPatterns.some(p => h.includes(p))) result.timestampCol = h;
    if (!result.hrCol && hrPatterns.some(p => h.includes(p))) result.hrCol = h;
    if (!result.brCol && brPatterns.some(p => h.includes(p))) result.brCol = h;
  }

  return result;
}

// ---- Overlay Application ----

function applyOverlay() {
  if (!csvData || !hrChart) return;

  const hrAligned = alignCSVToBuffer(csvData.timestamps, csvData.hr, hrBuffer);
  hrChart.data.datasets[1].data = hrAligned;
  hrChart.data.datasets[1].hidden = false;
  hrChart.data.datasets[0].label = 'Radar';
  hrChart.options.plugins.legend.display = true;
  hrChart.update('none');

  // Apply BR overlay if data exists
  if (csvData.br.some(v => v !== null) && brChart) {
    const brAligned = alignCSVToBuffer(csvData.timestamps, csvData.br, brBuffer);
    brChart.data.datasets[1].data = brAligned;
    brChart.data.datasets[1].hidden = false;
    brChart.data.datasets[0].label = 'Radar';
    brChart.options.plugins.legend.display = true;
    brChart.update('none');
  }

  computeAndRenderStats();

  const statsPanel = document.getElementById('csv-stats');
  if (statsPanel) statsPanel.style.display = 'block';
}

function removeOverlay() {
  if (hrChart) {
    hrChart.data.datasets[1].data = [];
    hrChart.data.datasets[1].hidden = true;
    hrChart.options.plugins.legend.display = false;
    hrChart.update('none');
  }
  if (brChart) {
    brChart.data.datasets[1].data = [];
    brChart.data.datasets[1].hidden = true;
    brChart.options.plugins.legend.display = false;
    brChart.update('none');
  }

  const statsPanel = document.getElementById('csv-stats');
  if (statsPanel) statsPanel.style.display = 'none';
}

function toggleOverlay() {
  if (!csvData) return;
  csvOverlayEnabled = !csvOverlayEnabled;

  const btn = document.getElementById('csv-toggle');
  if (btn) btn.textContent = csvOverlayEnabled ? 'Hide Overlay' : 'Show Overlay';

  if (csvOverlayEnabled) {
    applyOverlay();
  } else {
    removeOverlay();
  }
}

function clearCSV() {
  csvData = null;
  csvOverlayEnabled = false;
  csvFileName = '';
  removeOverlay();

  setText('csv-filename', 'No file loaded');
  const btn = document.getElementById('csv-toggle');
  if (btn) { btn.disabled = true; btn.textContent = 'Show Overlay'; }
  const clearBtn = document.getElementById('csv-clear');
  if (clearBtn) clearBtn.style.display = 'none';
  const statsPanel = document.getElementById('csv-stats');
  if (statsPanel) statsPanel.style.display = 'none';

  // Reset file input
  const input = document.getElementById('csv-file-input');
  if (input) input.value = '';

  addLog('csv', 'CSV overlay cleared');
}

// ---- Time Alignment ----

function alignCSVToBuffer(csvTimestamps, csvValues, chartBuffer) {
  const TOLERANCE = 30; // seconds
  const result = [];

  for (let i = 0; i < chartBuffer.labels.length; i++) {
    // Parse the chart label back to a timestamp
    const chartTs = labelToTimestamp(chartBuffer.labels[i]);
    if (chartTs === null) {
      result.push(null);
      continue;
    }

    // Find nearest CSV point within tolerance
    let bestIdx = -1;
    let bestDiff = Infinity;
    for (let j = 0; j < csvTimestamps.length; j++) {
      const diff = Math.abs(csvTimestamps[j] - chartTs);
      if (diff < bestDiff) {
        bestDiff = diff;
        bestIdx = j;
      }
      // Early exit since CSV is sorted
      if (csvTimestamps[j] > chartTs + TOLERANCE) break;
    }

    result.push(bestIdx >= 0 && bestDiff <= TOLERANCE ? csvValues[bestIdx] : null);
  }

  return result;
}

function labelToTimestamp(label) {
  // Label format is "HH:MM:SS" — construct today's date with this time
  // In playback mode, labels come from formatUnixTime which also gives HH:MM:SS
  const parts = label.split(':');
  if (parts.length < 2) return null;
  const now = new Date();
  now.setHours(parseInt(parts[0]), parseInt(parts[1]), parseInt(parts[2] || 0), 0);
  return now.getTime() / 1000;
}

// ---- Statistics ----

function computeAndRenderStats() {
  if (!csvData || !hrChart) return;

  const hrAligned = hrChart.data.datasets[1].data;
  const hrRadar = hrChart.data.datasets[0].data;

  const hrStats = computeStats(hrRadar, hrAligned);
  setText('stat-n', hrStats.n);
  setText('stat-r2', hrStats.r2 !== null ? hrStats.r2.toFixed(3) : '--');
  setText('stat-mae', hrStats.mae !== null ? hrStats.mae.toFixed(1) + ' BPM' : '--');
  setText('stat-bias', hrStats.bias !== null ? (hrStats.bias >= 0 ? '+' : '') + hrStats.bias.toFixed(1) : '--');
  setText('stat-loa-low', hrStats.loaLow !== null ? hrStats.loaLow.toFixed(1) : '--');
  setText('stat-loa-high', hrStats.loaHigh !== null ? hrStats.loaHigh.toFixed(1) : '--');
}

function computeStats(radarValues, csvValues) {
  // Filter to paired non-null values
  const pairs = [];
  for (let i = 0; i < Math.min(radarValues.length, csvValues.length); i++) {
    if (radarValues[i] != null && csvValues[i] != null) {
      pairs.push({ r: radarValues[i], c: csvValues[i] });
    }
  }

  if (pairs.length < 3) {
    return { n: pairs.length, r2: null, mae: null, bias: null, loaLow: null, loaHigh: null };
  }

  const n = pairs.length;
  const rVals = pairs.map(p => p.r);
  const cVals = pairs.map(p => p.c);

  // MAE
  let sumAbsErr = 0;
  for (let i = 0; i < n; i++) sumAbsErr += Math.abs(rVals[i] - cVals[i]);
  const mae = sumAbsErr / n;

  // Pearson R
  const meanR = rVals.reduce((a, b) => a + b, 0) / n;
  const meanC = cVals.reduce((a, b) => a + b, 0) / n;
  let num = 0, denR = 0, denC = 0;
  for (let i = 0; i < n; i++) {
    const dr = rVals[i] - meanR;
    const dc = cVals[i] - meanC;
    num += dr * dc;
    denR += dr * dr;
    denC += dc * dc;
  }
  const denom = Math.sqrt(denR * denC);
  const r = denom > 0 ? num / denom : 0;
  const r2 = r * r;

  // Bland-Altman: bias and limits of agreement
  const diffs = pairs.map(p => p.r - p.c);
  const bias = diffs.reduce((a, b) => a + b, 0) / n;
  const diffSq = diffs.map(d => (d - bias) * (d - bias));
  const sd = Math.sqrt(diffSq.reduce((a, b) => a + b, 0) / (n - 1));
  const loaLow = bias - 1.96 * sd;
  const loaHigh = bias + 1.96 * sd;

  return { n, r2, mae, bias, loaLow, loaHigh };
}

// ---- Live mode overlay extension ----
// Called from updateVitalsCharts when overlay is active in live mode
function extendOverlay() {
  if (!csvData || !csvOverlayEnabled) return;

  // Extend HR overlay
  if (hrChart && hrBuffer.labels.length > 0) {
    const lastLabel = hrBuffer.labels[hrBuffer.labels.length - 1];
    const chartTs = labelToTimestamp(lastLabel);
    let val = null;
    if (chartTs !== null) {
      for (let j = 0; j < csvData.timestamps.length; j++) {
        if (Math.abs(csvData.timestamps[j] - chartTs) <= 30) {
          val = csvData.hr[j];
          break;
        }
      }
    }
    const overlayData = hrChart.data.datasets[1].data;
    overlayData.push(val);
    if (overlayData.length > MAX_POINTS) overlayData.shift();
  }

  // Extend BR overlay
  if (brChart && csvData.br.some(v => v !== null) && brBuffer.labels.length > 0) {
    const lastLabel = brBuffer.labels[brBuffer.labels.length - 1];
    const chartTs = labelToTimestamp(lastLabel);
    let val = null;
    if (chartTs !== null) {
      for (let j = 0; j < csvData.timestamps.length; j++) {
        if (Math.abs(csvData.timestamps[j] - chartTs) <= 30) {
          val = csvData.br[j];
          break;
        }
      }
    }
    const overlayData = brChart.data.datasets[1].data;
    overlayData.push(val);
    if (overlayData.length > MAX_POINTS) overlayData.shift();
  }
}
