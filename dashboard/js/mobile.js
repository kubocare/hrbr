// ============================================================
// HRBR Dashboard — Mobile Responsive Enhancements
// ============================================================

const MOBILE_BREAKPOINT = 768;

// Sections that start collapsed on mobile (everything except stat cards and HR/BR)
const MOBILE_COLLAPSED = [
  'section-dist-target', 'section-phase-charts', 'section-phase', 'section-sleep',
  'section-device-cmd', 'section-log'
];

function initMobile() {
  initAccordions();
  adjustChartHeights();

  // Listen for viewport changes
  const mq = window.matchMedia(`(max-width: ${MOBILE_BREAKPOINT}px)`);
  mq.addEventListener('change', () => adjustChartHeights());
}

function toggleMobileNav() {
  const nav = document.getElementById('mobile-nav');
  const btn = document.getElementById('hamburger-btn');
  if (!nav || !btn) return;
  const isOpen = nav.classList.toggle('open');
  btn.classList.toggle('open', isOpen);
}

function closeMobileNav() {
  const nav = document.getElementById('mobile-nav');
  const btn = document.getElementById('hamburger-btn');
  if (nav) nav.classList.remove('open');
  if (btn) btn.classList.remove('open');
}

function toggleSection(sectionId) {
  const el = document.getElementById(sectionId);
  if (!el) return;
  const collapsed = el.classList.toggle('collapsed');

  // Store state
  try { sessionStorage.setItem('section_' + sectionId, collapsed ? '1' : '0'); } catch (e) {}

  // Trigger chart resize after transition completes
  if (!collapsed) {
    setTimeout(() => {
      const canvases = el.querySelectorAll('canvas');
      canvases.forEach(c => {
        const chart = Chart.getChart(c);
        if (chart) chart.resize();
      });
    }, 350);
  }
}

function initAccordions() {
  const isMobile = window.innerWidth <= MOBILE_BREAKPOINT;

  document.querySelectorAll('.section-collapsible').forEach(section => {
    const id = section.id;
    if (!id) return;

    // Check sessionStorage for saved state
    let stored = null;
    try { stored = sessionStorage.getItem('section_' + id); } catch (e) {}

    if (stored !== null) {
      section.classList.toggle('collapsed', stored === '1');
    } else if (isMobile && MOBILE_COLLAPSED.includes(id)) {
      section.classList.add('collapsed');
    }
  });
}

function adjustChartHeights() {
  // Handled via CSS media queries — this function triggers chart resize
  // after any viewport change
  setTimeout(() => {
    [typeof hrChart !== 'undefined' ? hrChart : null,
     typeof brChart !== 'undefined' ? brChart : null,
     typeof distChart !== 'undefined' ? distChart : null,
     typeof targetChart !== 'undefined' ? targetChart : null].forEach(chart => {
      if (chart) chart.resize();
    });
    if (typeof hypnogramChart !== 'undefined' && hypnogramChart) {
      hypnogramChart.resize();
    }
    if (typeof breathPhaseChart !== 'undefined' && breathPhaseChart) {
      breathPhaseChart.resize();
    }
    if (typeof heartPhaseChart !== 'undefined' && heartPhaseChart) {
      heartPhaseChart.resize();
    }
  }, 100);
}

function scrollToSection(id) {
  const el = document.getElementById(id);
  if (!el) return;
  // Expand if collapsed
  if (el.classList.contains('collapsed')) {
    el.classList.remove('collapsed');
    try { sessionStorage.setItem('section_' + id, '0'); } catch (e) {}
  }
  el.scrollIntoView({ behavior: 'smooth', block: 'start' });
}
