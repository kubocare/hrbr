// ============================================================
// HRBR Dashboard — Sleep Hypnogram & Summary Display
// ============================================================

// Sleep stage mapping: visual Y-axis order (Deep at bottom, Awake at top)
const STAGE_Y_MAP = { 'DEEP': 0, 'REM': 1, 'LIGHT': 2, 'AWAKE': 3, 'UNKNOWN': 3 };
const STAGE_NUM_MAP = { 2: 0, 3: 1, 1: 2, 0: 3 }; // stage_num to Y position
const STAGE_LABELS_Y = ['Deep', 'REM', 'Light', 'Awake'];

const STAGE_COLORS = {
  DEEP: '#4338ca',
  REM: '#34d399',
  LIGHT: '#6c8cff',
  AWAKE: '#f87171',
  UNKNOWN: '#8b8fa3'
};

const MAX_HYPNOGRAM_POINTS = 480; // 4 hours at 30s intervals

// Hypnogram data buffer
const hypnogramBuffer = { labels: [], values: [], colors: [] };

let hypnogramChart;
let currentSleepStage = null;

function initHypnogram() {
  const ctx = document.getElementById('hypnogram-chart').getContext('2d');
  hypnogramChart = new Chart(ctx, {
    type: 'line',
    data: {
      labels: [],
      datasets: [{
        data: [],
        stepped: 'before',
        borderColor: '#6c8cff',
        borderWidth: 2,
        pointRadius: 0,
        fill: false,
        segment: {
          borderColor: (ctx) => {
            const yVal = ctx.p1.parsed.y;
            const stages = ['#4338ca', '#34d399', '#6c8cff', '#f87171'];
            return stages[yVal] || '#8b8fa3';
          }
        }
      }]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      interaction: { intersect: false, mode: 'index' },
      plugins: {
        legend: { display: false },
        tooltip: {
          backgroundColor: '#1a1d27',
          borderColor: '#2e3345',
          borderWidth: 1,
          titleColor: '#e4e6ef',
          bodyColor: '#8b8fa3',
          callbacks: {
            label: (ctx) => STAGE_LABELS_Y[ctx.parsed.y] || 'Unknown'
          }
        }
      },
      scales: {
        x: {
          ticks: { color: '#8b8fa3', maxTicksLimit: 10, font: { size: 10 } },
          grid: { color: 'rgba(46, 51, 69, 0.6)', drawBorder: false }
        },
        y: {
          min: -0.5,
          max: 3.5,
          ticks: {
            color: '#8b8fa3',
            font: { size: 10 },
            stepSize: 1,
            callback: (val) => STAGE_LABELS_Y[val] || ''
          },
          grid: { color: 'rgba(46, 51, 69, 0.6)', drawBorder: false }
        }
      }
    }
  });
}

/**
 * Handle incoming sleep stage message from sleep/V005 topic
 */
function handleSleepStage(data) {
  currentSleepStage = data;

  // Update current stage display
  setText('current-stage', data.stage || '--');
  setText('stage-confidence', data.confidence != null ? Math.round(data.confidence * 100) + '%' : '--');
  setText('stage-hr', data.hr_mean != null ? roundTo(data.hr_mean, 1) : '--');
  setText('stage-br', data.br_mean != null ? roundTo(data.br_mean, 1) : '--');

  // Update stage indicator color
  const stageEl = document.getElementById('current-stage');
  if (stageEl && data.stage) {
    stageEl.style.color = STAGE_COLORS[data.stage] || STAGE_COLORS.UNKNOWN;
  }

  // Update derived metrics stat cards
  setText('movement-value', data.phase_movement != null ? roundTo(data.phase_movement, 3) : '--');
  setText('hrv-value', data.hrv != null ? roundTo(data.hrv, 2) : '--');
  setText('breath-amp-value', data.breath_amplitude != null ? roundTo(data.breath_amplitude, 2) : '--');
  setText('breath-reg-value', data.breath_regularity != null ? roundTo(data.breath_regularity, 2) : '--');

  // Add to hypnogram
  const timeLabel = data.timestamp ? formatUnixTime(data.timestamp) : formatTime(new Date());
  const yVal = data.stage_num != null ? (STAGE_NUM_MAP[data.stage_num] ?? 3) : STAGE_Y_MAP[data.stage] ?? 3;

  hypnogramBuffer.labels.push(timeLabel);
  hypnogramBuffer.values.push(yVal);

  if (hypnogramBuffer.labels.length > MAX_HYPNOGRAM_POINTS) {
    hypnogramBuffer.labels.shift();
    hypnogramBuffer.values.shift();
  }

  hypnogramChart.data.labels = hypnogramBuffer.labels;
  hypnogramChart.data.datasets[0].data = hypnogramBuffer.values;
  hypnogramChart.update('none');
}

/**
 * Handle incoming sleep session summary from sleep/V005/summary topic
 */
function handleSleepSummary(data) {
  setText('summary-total-sleep', formatDuration(data.sleep_time_min));
  setText('summary-efficiency', data.efficiency != null ? Math.round(data.efficiency) + '%' : '--');
  setText('summary-deep', formatDuration(data.deep_min));
  setText('summary-rem', formatDuration(data.rem_min));
  setText('summary-light', formatDuration(data.light_min));
  setText('summary-awake', formatDuration(data.awake_min));

  // Update stage distribution bar
  const total = (data.deep_min || 0) + (data.rem_min || 0) + (data.light_min || 0) + (data.awake_min || 0);
  if (total > 0) {
    setBarSegment('bar-deep', (data.deep_min / total) * 100, '#4338ca');
    setBarSegment('bar-rem', (data.rem_min / total) * 100, '#34d399');
    setBarSegment('bar-light', (data.light_min / total) * 100, '#6c8cff');
    setBarSegment('bar-awake', (data.awake_min / total) * 100, '#f87171');
  }
}

/**
 * Clear hypnogram chart and buffer (called from clearAllCharts)
 */
function clearHypnogram() {
  hypnogramBuffer.labels.length = 0;
  hypnogramBuffer.values.length = 0;
  currentSleepStage = null;

  if (hypnogramChart) {
    hypnogramChart.data.labels = [];
    hypnogramChart.data.datasets[0].data = [];
    hypnogramChart.update('none');
  }

  // Reset sleep summary UI
  ['summary-total-sleep', 'summary-efficiency', 'summary-deep',
   'summary-rem', 'summary-light', 'summary-awake'].forEach(id => setText(id, '--'));

  // Reset stage bar
  ['bar-deep', 'bar-rem', 'bar-light', 'bar-awake'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.style.width = '0%';
  });

  // Reset current stage display
  setText('current-stage', '--');
  setText('stage-confidence', '--');

  // Reset derived metrics
  ['movement-value', 'hrv-value', 'breath-amp-value', 'breath-reg-value'].forEach(id => setText(id, '--'));
}

function setBarSegment(id, pct, color) {
  const el = document.getElementById(id);
  if (el) {
    el.style.width = pct + '%';
    el.style.backgroundColor = color;
  }
}
