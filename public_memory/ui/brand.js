/* RecallLeaf 0.3.0 vector brand identity and icons.
 * Built purely with DOM SVG namespace elements: zero remote assets, zero data URIs,
 * and zero literal HTML/markup injection.
 */
'use strict';
(() => {
  const NS = 'http://www.w3.org/2000/svg';

  function svgEl(tag, attrs = {}) {
    const node = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (v != null) node.setAttribute(k, String(v));
    }
    return node;
  }

  function createLogoSvg(size = 28) {
    const svg = svgEl('svg', {
      viewBox: '0 0 36 36',
      width: size,
      height: size,
      fill: 'none',
      role: 'img',
      'aria-hidden': 'true',
      class: 'rl-logo-svg',
    });
    // Warm paper rounded tile base
    svg.append(
      svgEl('rect', {
        x: '2',
        y: '2',
        width: '32',
        height: '32',
        rx: '10',
        fill: 'var(--sage-soft)',
        stroke: 'var(--sage-border)',
        'stroke-width': '1.25',
      })
    );
    // Book page body with turned top-right corner
    svg.append(
      svgEl('path', {
        d: 'M10.5 8.5 H20.8 L26.5 14.2 V26.8 C26.5 27.6 25.8 28.2 25 28.2 H10.5 C9.7 28.2 9 27.6 9 26.8 V10 C9 9.2 9.7 8.5 10.5 8.5 Z',
        fill: 'var(--sheet)',
        stroke: 'var(--forest)',
        'stroke-width': '1.5',
        'stroke-linejoin': 'round',
      })
    );
    // Turned page corner fold
    svg.append(
      svgEl('path', {
        d: 'M20.5 8.6 V13.6 C20.5 14.2 21 14.6 21.6 14.6 H26.4',
        stroke: 'var(--forest)',
        'stroke-width': '1.4',
        'stroke-linecap': 'round',
        'stroke-linejoin': 'round',
      })
    );
    // Botanical leaf emerging gracefully from the turned page
    svg.append(
      svgEl('path', {
        d: 'M13.2 23.4 C13.2 17.5 17.4 13.8 23.6 13.6 C23.2 19.6 19.6 23.7 13.2 23.4 Z',
        fill: 'var(--forest)',
        'fill-opacity': '0.92',
      })
    );
    // Fine leaf vein (continuation line)
    svg.append(
      svgEl('path', {
        d: 'M12.6 24.1 C15.4 21.4 18.2 18.7 21.3 16.1',
        stroke: 'var(--sheet)',
        'stroke-width': '1.35',
        'stroke-linecap': 'round',
      })
    );
    // Subtle bookmark ribbon accent in warm amber
    svg.append(
      svgEl('circle', {
        cx: '23.3',
        cy: '11.4',
        r: '1.3',
        fill: 'var(--amber)',
      })
    );
    return svg;
  }

  function createHeroArtwork() {
    const svg = svgEl('svg', {
      viewBox: '0 0 360 220',
      width: '360',
      height: '220',
      fill: 'none',
      'aria-hidden': 'true',
      class: 'rl-hero-svg',
    });
    // Back layered sheet
    svg.append(
      svgEl('rect', {
        x: '158',
        y: '22',
        width: '132',
        height: '164',
        rx: '14',
        transform: 'rotate(7 224 104)',
        fill: '#ffffff',
        'fill-opacity': '0.06',
        stroke: '#ffffff',
        'stroke-opacity': '0.16',
        'stroke-width': '1.2',
      })
    );
    // Front turned page
    svg.append(
      svgEl('path', {
        d: 'M144 34 H238 L278 74 V184 C278 190 273 195 267 195 H144 C138 195 133 190 133 184 V45 C133 39 138 34 144 34 Z',
        fill: '#ffffff',
        'fill-opacity': '0.09',
        stroke: '#d8ece0',
        'stroke-opacity': '0.28',
        'stroke-width': '1.3',
      })
    );
    // Page corner fold
    svg.append(
      svgEl('path', {
        d: 'M237 35 V68 C237 72 240 75 244 75 H277',
        stroke: '#e5cfab',
        'stroke-opacity': '0.55',
        'stroke-width': '1.4',
        'stroke-linejoin': 'round',
      })
    );
    // Gentle editorial text rules
    for (const [y, w] of [[68, 72], [86, 86], [104, 62]]) {
      svg.append(
        svgEl('line', {
          x1: '154',
          y1: String(y),
          x2: String(154 + w),
          y2: String(y),
          stroke: '#edf5f0',
          'stroke-opacity': '0.22',
          'stroke-width': '2',
          'stroke-linecap': 'round',
        })
      );
    }
    // Translucent forest leaf resting across the page
    svg.append(
      svgEl('path', {
        d: 'M164 166 C165 123 196 95 248 92 C245 138 214 169 164 166 Z',
        fill: '#9ad3b7',
        'fill-opacity': '0.24',
        stroke: '#b7e3cc',
        'stroke-opacity': '0.42',
        'stroke-width': '1.25',
      })
    );
    svg.append(
      svgEl('path', {
        d: 'M158 171 C182 149 208 126 235 106',
        stroke: '#f4e3c5',
        'stroke-opacity': '0.58',
        'stroke-width': '1.4',
        'stroke-linecap': 'round',
      })
    );
    // Fine secondary veins
    svg.append(
      svgEl('path', {
        d: 'M186 146 C192 135 198 127 205 121 M203 132 C212 130 220 129 227 128 M179 152 C188 151 196 149 204 146',
        stroke: '#e3f3ea',
        'stroke-opacity': '0.32',
        'stroke-width': '1.1',
        'stroke-linecap': 'round',
      })
    );
    // Concentric subtle reading ripple
    svg.append(
      svgEl('circle', {
        cx: '256',
        cy: '54',
        r: '34',
        stroke: '#e5cfab',
        'stroke-opacity': '0.16',
        'stroke-width': '1',
        'stroke-dasharray': '4 5',
      })
    );
    return svg;
  }

  function createIcon(name, size = 16) {
    const svg = svgEl('svg', {
      viewBox: '0 0 24 24',
      width: size,
      height: size,
      fill: 'none',
      stroke: 'currentColor',
      'stroke-width': '1.75',
      'stroke-linecap': 'round',
      'stroke-linejoin': 'round',
      'aria-hidden': 'true',
      class: 'rl-icon',
    });
    const paths = {
      sun: [
        ['circle', { cx: 12, cy: 12, r: 4 }],
        ['path', { d: 'M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41' }],
      ],
      moon: [
        ['path', { d: 'M20.2 14.4A8.2 8.2 0 1 1 9.6 3.8a6.5 6.5 0 0 0 10.6 10.6Z' }],
      ],
      monitor: [
        ['rect', { x: 3, y: 4, width: 18, height: 12, rx: 2 }],
        ['path', { d: 'M8 20h8M12 16v4' }],
      ],
      leaf: [
        ['path', { d: 'M5 19C5 11.5 10.5 6 19 5c-.5 8.5-6 14-14 14Z' }],
        ['path', { d: 'M4 20c4-4 7.5-7 11.5-10' }],
      ],
      shield: [
        ['path', { d: 'M12 3l7 3v5c0 4.6-2.9 8.5-7 10-4.1-1.5-7-5.4-7-10V6l7-3Z' }],
        ['path', { d: 'M9.5 12.2l1.8 1.8 3.6-3.8' }],
      ],
      book: [
        ['path', { d: 'M5 5.5A2.5 2.5 0 0 1 7.5 3H19v16.5H7.5A2.5 2.5 0 0 0 5 22V5.5Z' }],
        ['path', { d: 'M9 8h6M9 12h5' }],
      ],
      undo: [
        ['path', { d: 'M9 14L4 9l5-5' }],
        ['path', { d: 'M20 20v-5a6 6 0 0 0-6-6H4' }],
      ],
      globe: [
        ['circle', { cx: 12, cy: 12, r: 9 }],
        ['path', { d: 'M3 12h18M12 3a13 13 0 0 1 0 18M12 3a13 13 0 0 0 0 18' }],
      ],
      pin: [
        ['path', { d: 'M12 17v5M7 9l5-5 5 5M8.5 9v4.5L6.5 17h11l-2-3.5V9' }],
      ],
    };
    for (const [tag, attrs] of paths[name] || paths.leaf) {
      svg.append(svgEl(tag, attrs));
    }
    return svg;
  }

  function mountMarks() {
    const topMount = document.getElementById('brandLogoMount');
    if (topMount) {
      topMount.replaceChildren(createLogoSvg(30));
    }
    const lockMount = document.getElementById('lockLogoMount');
    if (lockMount) {
      lockMount.replaceChildren(createLogoSvg(54));
    }
    const heroMount = document.getElementById('heroArtworkMount');
    if (heroMount) {
      heroMount.replaceChildren(createHeroArtwork());
    }
  }

  window.RecallLeafBrand = {
    createLogoSvg,
    createHeroArtwork,
    createIcon,
    mountMarks,
  };
})();
