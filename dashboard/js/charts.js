// ============================================================
// HRBR Dashboard — Real-time Chart.js Charts
// ============================================================

const MAX_POINTS = 1800; // 30 minutes at 1s intervals

// Shared chart styling
const CHART_COLORS = {
  hr: '#f87171',
  br: '#6c8cff',
  distance: '#34d399',
  phase_total: '#a78bfa',
  phase_breath: '#6c8cff',
  phase_heart: '#f87171',
  grid: 'rgba(46, 51, 69, 0.6)',
  tick: '#8b8fa3'
};

const CHART_DEFAULTS = {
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
      padding: 8,
      displayColors: false
    }
  },
  scales: {
    x: {
      ticks: { color: CHART_COLORS.tick, maxTicksLimit: 8, font: { size: 10 } },
      grid: { color: CHART_COLORS.grid, drawBorder: false }
    },
    y: {
      ticks: { color: CHART_COLORS.tick, font: { size: 10 } },
      grid: { color: CHART_COLORS.grid, drawBorder: false }
    }
  }
};

// ---- Data Buffers ----
const hrBuffer = { labels: [], values: [] };
const brBuffer = { labels: [], values: [] };
const distBuffer = { labels: [], values: [] };
const breathPhaseBuffer = { labels: [], values: [] };
const heartPhaseBuffer = { labels: [], values: [] };

// ---- Chart Instances ----
let hrChart, brChart, distChart, targetChart;
let breathPhaseChart, heartPhaseChart;

function initCharts() {
  // Heart Rate Chart
  const hrCtx = document.getElementById('hr-chart').getContext('2d');
  hrChart = new Chart(hrCtx, {
    type: 'line',
    data: {
      labels: [],
      datasets: [{
          data: [],
          borderColor: CHART_COLORS.hr,
          borderWidth: 1.5,
          pointRadius: 0,
          tension: 0.3,
          fill: {
            target: 'origin',
            above: 'rgba(248, 113, 113, 0.05)'
          }
      }]
    },
    options: {
      ...CHART_DEFAULTS,
      scales: {
        ...CHART_DEFAULTS.scales,
        y: {
          ...CHART_DEFAULTS.scales.y,
          suggestedMin: 50,
          suggestedMax: 100
        }
      }
    }
  });

  // Breathing Rate Chart
  const brCtx = document.getElementById('br-chart').getContext('2d');
  brChart = new Chart(brCtx, {
    type: 'line',
    data: {
      labels: [],
      datasets: [{
          data: [],
          borderColor: CHART_COLORS.br,
          borderWidth: 1.5,
          pointRadius: 0,
          tension: 0.3,
          fill: {
            target: 'origin',
            above: 'rgba(108, 140, 255, 0.05)'
          }
      }]
    },
    options: {
      ...CHART_DEFAULTS,
      scales: {
        ...CHART_DEFAULTS.scales,
        y: {
          ...CHART_DEFAULTS.scales.y,
          suggestedMin: 8,
          suggestedMax: 25
        }
      }
    }
  });

  // Distance Chart
  const distCtx = document.getElementById('dist-chart').getContext('2d');
  distChart = new Chart(distCtx, {
    type: 'line',
    data: {
      labels: [],
      datasets: [{
        data: [],
        borderColor: CHART_COLORS.distance,
        borderWidth: 1.5,
        pointRadius: 0,
        tension: 0.2,
        fill: false
      }]
    },
    options: {
      ...CHART_DEFAULTS,
      scales: {
        ...CHART_DEFAULTS.scales,
        y: {
          ...CHART_DEFAULTS.scales.y,
          suggestedMin: 0,
          suggestedMax: 2.0,
          ticks: {
            ...CHART_DEFAULTS.scales.y.ticks,
            callback: (v) => v.toFixed(1) + 'm'
          }
        }
      }
    }
  });

  // Target XY Scatter
  const tgtCtx = document.getElementById('target-chart').getContext('2d');
  targetChart = new Chart(tgtCtx, {
    type: 'scatter',
    data: {
      datasets: [{
        data: [],
        backgroundColor: 'rgba(108, 140, 255, 0.6)',
        borderColor: CHART_COLORS.br,
        pointRadius: 6,
        pointHoverRadius: 8
      }]
    },
    options: {
      ...CHART_DEFAULTS,
      scales: {
        x: {
          ...CHART_DEFAULTS.scales.x,
          title: { display: true, text: 'X (m)', color: CHART_COLORS.tick, font: { size: 10 } },
          min: -3, max: 3
        },
        y: {
          ...CHART_DEFAULTS.scales.y,
          title: { display: true, text: 'Y (m)', color: CHART_COLORS.tick, font: { size: 10 } },
          min: 0, max: 6
        }
      }
    }
  });

  // Breath Phase Waveform Chart
  const bpCtx = document.getElementById('breath-phase-chart');
  if (bpCtx) {
    breathPhaseChart = new Chart(bpCtx.getContext('2d'), {
      type: 'line',
      data: {
        labels: [],
        datasets: [{
          data: [],
          borderColor: CHART_COLORS.phase_breath,
          borderWidth: 1.5,
          pointRadius: 0,
          tension: 0.3,
          fill: false
        }]
      },
      options: {
        ...CHART_DEFAULTS,
        scales: {
          ...CHART_DEFAULTS.scales,
          y: {
            ...CHART_DEFAULTS.scales.y,
            title: { display: true, text: 'Breath Phase (rad)', color: CHART_COLORS.tick, font: { size: 10 } }
          }
        }
      }
    });
  }

  // Heart Phase Waveform Chart
  const hpCtx = document.getElementById('heart-phase-chart');
  if (hpCtx) {
    heartPhaseChart = new Chart(hpCtx.getContext('2d'), {
      type: 'line',
      data: {
        labels: [],
        datasets: [{
          data: [],
          borderColor: CHART_COLORS.phase_heart,
          borderWidth: 1.5,
          pointRadius: 0,
          tension: 0.3,
          fill: false
        }]
      },
      options: {
        ...CHART_DEFAULTS,
        scales: {
          ...CHART_DEFAULTS.scales,
          y: {
            ...CHART_DEFAULTS.scales.y,
            title: { display: true, text: 'Heart Phase (rad)', color: CHART_COLORS.tick, font: { size: 10 } }
          }
        }
      }
    });
  }
}

/**
 * Push a new vitals data point to all time-series charts
 * @param {object} data - vitals data with hr, rr, distance fields
 * @param {number} [timestamp] - Unix timestamp (seconds) for playback mode; omit for live
 */
function updateVitalsCharts(data, timestamp) {
  const timeLabel = timestamp ? formatUnixTime(timestamp) : formatTime(new Date());

  // Heart Rate
  if (data.hr != null) {
    hrBuffer.labels.push(timeLabel);
    hrBuffer.values.push(data.hr);
    if (hrBuffer.labels.length > MAX_POINTS) {
      hrBuffer.labels.shift();
      hrBuffer.values.shift();
    }
    hrChart.data.labels = hrBuffer.labels;
    hrChart.data.datasets[0].data = hrBuffer.values;
    hrChart.update('none');
  }

  // Breathing Rate
  if (data.rr != null) {
    brBuffer.labels.push(timeLabel);
    brBuffer.values.push(data.rr);
    if (brBuffer.labels.length > MAX_POINTS) {
      brBuffer.labels.shift();
      brBuffer.values.shift();
    }
    brChart.data.labels = brBuffer.labels;
    brChart.data.datasets[0].data = brBuffer.values;
    brChart.update('none');
  }

  // Distance
  if (data.distance != null) {
    distBuffer.labels.push(timeLabel);
    distBuffer.values.push(data.distance);
    if (distBuffer.labels.length > MAX_POINTS) {
      distBuffer.labels.shift();
      distBuffer.values.shift();
    }
    distChart.data.labels = distBuffer.labels;
    distChart.data.datasets[0].data = distBuffer.values;
    distChart.update('none');
  }

  // Breath Phase
  if (data.breath_phase != null && breathPhaseChart) {
    breathPhaseBuffer.labels.push(timeLabel);
    breathPhaseBuffer.values.push(data.breath_phase);
    if (breathPhaseBuffer.labels.length > MAX_POINTS) {
      breathPhaseBuffer.labels.shift();
      breathPhaseBuffer.values.shift();
    }
    breathPhaseChart.data.labels = breathPhaseBuffer.labels;
    breathPhaseChart.data.datasets[0].data = breathPhaseBuffer.values;
    breathPhaseChart.update('none');
  }

  // Heart Phase
  if (data.heart_phase != null && heartPhaseChart) {
    heartPhaseBuffer.labels.push(timeLabel);
    heartPhaseBuffer.values.push(data.heart_phase);
    if (heartPhaseBuffer.labels.length > MAX_POINTS) {
      heartPhaseBuffer.labels.shift();
      heartPhaseBuffer.values.shift();
    }
    heartPhaseChart.data.labels = heartPhaseBuffer.labels;
    heartPhaseChart.data.datasets[0].data = heartPhaseBuffer.values;
    heartPhaseChart.update('none');
  }

}

/**
 * Clear all chart data and reset buffers (used when switching devices or modes)
 */
function clearAllCharts() {
  // Clear buffers
  hrBuffer.labels.length = 0;
  hrBuffer.values.length = 0;
  brBuffer.labels.length = 0;
  brBuffer.values.length = 0;
  distBuffer.labels.length = 0;
  distBuffer.values.length = 0;
  breathPhaseBuffer.labels.length = 0;
  breathPhaseBuffer.values.length = 0;
  heartPhaseBuffer.labels.length = 0;
  heartPhaseBuffer.values.length = 0;

  // Reset chart data and redraw
  [hrChart, brChart].forEach(chart => {
    if (chart) {
      chart.data.labels = [];
      chart.data.datasets[0].data = [];
      chart.update('none');
    }
  });

  if (distChart) {
    distChart.data.labels = [];
    distChart.data.datasets[0].data = [];
    distChart.update('none');
  }

  // Clear scatter plot
  if (targetChart) {
    targetChart.data.datasets[0].data = [];
    targetChart.update('none');
  }

  // Clear phase charts
  [breathPhaseChart, heartPhaseChart].forEach(chart => {
    if (chart) {
      chart.data.labels = [];
      chart.data.datasets[0].data = [];
      chart.update('none');
    }
  });

  // Clear hypnogram (defined in sleep-display.js)
  if (typeof clearHypnogram === 'function') clearHypnogram();
}

/**
 * Update the target XY scatter plot
 */
function updateTargetChart(data) {
  if (!data.targets || data.targets.length === 0) return;

  const points = data.targets.map(t => ({ x: t.x, y: t.y }));
  targetChart.data.datasets[0].data = points;
  targetChart.update('none');
}
