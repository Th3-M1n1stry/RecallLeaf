/* RecallLeaf 0.6.1 vector brand identity, panoramic scenes, and icons.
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
      }),
      svgEl('path', {
        d: 'M10.5 8.5 H20.8 L26.5 14.2 V26.8 C26.5 27.6 25.8 28.2 25 28.2 H10.5 C9.7 28.2 9 27.6 9 26.8 V10 C9 9.2 9.7 8.5 10.5 8.5 Z',
        fill: 'var(--sheet)',
        stroke: 'var(--forest)',
        'stroke-width': '1.5',
        'stroke-linejoin': 'round',
      }),
      svgEl('path', {
        d: 'M20.5 8.6 V13.6 C20.5 14.2 21 14.6 21.6 14.6 H26.4',
        stroke: 'var(--forest)',
        'stroke-width': '1.4',
        'stroke-linecap': 'round',
        'stroke-linejoin': 'round',
      }),
      svgEl('path', {
        d: 'M13.2 23.4 C13.2 17.5 17.4 13.8 23.6 13.6 C23.2 19.6 19.6 23.7 13.2 23.4 Z',
        fill: 'var(--forest)',
        'fill-opacity': '0.92',
      }),
      svgEl('path', {
        d: 'M12.6 24.1 C15.4 21.4 18.2 18.7 21.3 16.1',
        stroke: 'var(--sheet)',
        'stroke-width': '1.35',
        'stroke-linecap': 'round',
      }),
      svgEl('circle', {
        cx: '23.3',
        cy: '11.4',
        r: '1.3',
        fill: 'var(--amber)',
      })
    );
    return svg;
  }

  function createHeroScene(sceneKey = 'forest_desk') {
    const key = ['forest_desk', 'cedar_mist', 'pine_night', 'paper_minimal'].includes(sceneKey)
      ? sceneKey
      : 'forest_desk';
    const svg = svgEl('svg', {
      viewBox: '0 0 1200 280',
      preserveAspectRatio: 'xMidYMid slice',
      fill: 'none',
      'aria-hidden': 'true',
      class: 'rl-hero-scene rl-scene-' + key,
    });

    if (key === 'paper_minimal') {
      // Quiet archival paper lines + subtle central leaf watermark
      for (let y = 36; y < 270; y += 28) {
        svg.append(svgEl('line', {
          x1: '0', y1: String(y), x2: '1200', y2: String(y),
          stroke: 'currentColor', 'stroke-opacity': '0.07', 'stroke-width': '1',
        }));
      }
      svg.append(
        svgEl('line', { x1: '86', y1: '0', x2: '86', y2: '280', stroke: '#9A6B2F', 'stroke-opacity': '0.18', 'stroke-width': '1.5' }),
        svgEl('path', {
          d: 'M820 225 C824 128 898 66 1018 58 C1008 158 938 228 820 225 Z',
          fill: '#1F4E3D', 'fill-opacity': '0.08', stroke: '#1F4E3D', 'stroke-opacity': '0.22', 'stroke-width': '1.4',
        }),
        svgEl('path', {
          d: 'M806 236 C862 184 920 134 988 90',
          stroke: '#9A6B2F', 'stroke-opacity': '0.32', 'stroke-width': '1.5', 'stroke-linecap': 'round',
        }),
        svgEl('circle', { cx: '1040', cy: '76', r: '46', stroke: '#9A6B2F', 'stroke-opacity': '0.15', 'stroke-dasharray': '5 6' })
      );
      return svg;
    }

    if (key === 'cedar_mist') {
      // Panoramic misty cedar hills with morning sunlight halo and drifting turned pages
      svg.append(
        svgEl('circle', { cx: '930', cy: '76', r: '92', fill: '#F0DFBA', 'fill-opacity': '0.14' }),
        svgEl('circle', { cx: '930', cy: '76', r: '46', fill: '#F8ECD0', 'fill-opacity': '0.22' }),
        svgEl('path', {
          d: 'M0 205 Q210 120 430 170 T860 155 T1200 185 V280 H0 Z',
          fill: '#9CD3B8', 'fill-opacity': '0.11',
        }),
        svgEl('path', {
          d: 'M0 232 Q280 164 560 205 T1040 184 L1200 204 V280 H0 Z',
          fill: '#7BB89B', 'fill-opacity': '0.16',
        }),
        svgEl('path', {
          d: 'M0 256 Q340 204 680 238 T1200 226 V280 H0 Z',
          fill: '#0E241C', 'fill-opacity': '0.28',
        })
      );
      // Tall stylized cedar silhouettes right-of-center
      for (const [cx, baseY, h, op] of [
        [740, 250, 96, 0.24], [790, 255, 126, 0.3], [842, 252, 86, 0.22],
        [1025, 256, 134, 0.28], [1082, 254, 102, 0.22], [1132, 258, 78, 0.18],
      ]) {
        svg.append(svgEl('path', {
          d: `M${cx} ${baseY - h} L${cx - h * 0.24} ${baseY} L${cx + h * 0.24} ${baseY} Z`,
          fill: '#0D251C', 'fill-opacity': String(op),
        }));
      }
      // Floating leaf-page motif clearly visible in upper-right clearing
      svg.append(
        svgEl('path', {
          d: 'M868 148 C876 96 924 64 988 64 C982 118 934 152 868 148 Z',
          fill: '#DDF1E5', 'fill-opacity': '0.2', stroke: '#F4E3C5', 'stroke-opacity': '0.45', 'stroke-width': '1.4',
        }),
        svgEl('path', {
          d: 'M860 155 C892 128 930 102 968 82',
          stroke: '#F4E3C5', 'stroke-opacity': '0.58', 'stroke-width': '1.4', 'stroke-linecap': 'round',
        })
      );
      return svg;
    }

    if (key === 'pine_night') {
      // Quiet evening study window with crescent moon, lantern glow & pine needles
      svg.append(
        svgEl('circle', { cx: '975', cy: '78', r: '78', fill: '#E8C589', 'fill-opacity': '0.11' }),
        svgEl('path', {
          d: 'M982 42 A34 34 0 1 0 1010 94 A26 26 0 1 1 982 42 Z',
          fill: '#F6E2BC', 'fill-opacity': '0.55',
        }),
        // Distant pine horizon
        svgEl('path', {
          d: 'M0 226 Q300 176 620 212 T1200 198 V280 H0 Z',
          fill: '#0A1712', 'fill-opacity': '0.36',
        }),
        // Window mullion lines framing the right study area
        svgEl('rect', {
          x: '760', y: '24', width: '360', height: '230', rx: '18',
          stroke: '#D5E9DD', 'stroke-opacity': '0.16', 'stroke-width': '1.5',
        }),
        svgEl('line', { x1: '940', y1: '24', x2: '940', y2: '254', stroke: '#D5E9DD', 'stroke-opacity': '0.12', 'stroke-width': '1.2' }),
        svgEl('line', { x1: '760', y1: '146', x2: '1120', y2: '146', stroke: '#D5E9DD', 'stroke-opacity': '0.12', 'stroke-width': '1.2' }),
        // Warm open book silhouette on sill
        svgEl('path', {
          d: 'M815 212 Q868 194 920 212 Q972 194 1025 212 L1018 238 Q970 224 920 238 Q870 224 822 238 Z',
          fill: '#FAF5EA', 'fill-opacity': '0.14', stroke: '#F0DAB4', 'stroke-opacity': '0.38', 'stroke-width': '1.3',
        })
      );
      for (const [cx, cy, r] of [[798, 58, 1.5], [848, 86, 1.8], [912, 52, 1.3], [1052, 62, 1.6], [1088, 108, 1.4]]) {
        svg.append(svgEl('circle', { cx: String(cx), cy: String(cy), r: String(r), fill: '#F7E7C4', 'fill-opacity': '0.52' }));
      }
      return svg;
    }

    // Default: forest_desk — wide sunlit study desk, open journal spread, botanical leaf & warm amber halo
    svg.append(
      // Warm sunlight sweep across wide canvas
      svgEl('ellipse', { cx: '890', cy: '115', rx: '340', ry: '175', fill: '#EED9AE', 'fill-opacity': '0.09' }),
      svgEl('circle', { cx: '975', cy: '84', r: '62', fill: '#F6E5C1', 'fill-opacity': '0.13' }),
      // Soft rolling cedar silhouettes across full width
      svgEl('path', {
        d: 'M0 222 Q260 156 540 198 T1040 176 L1200 192 V280 H0 Z',
        fill: '#9AD3B7', 'fill-opacity': '0.09',
      }),
      svgEl('path', {
        d: 'M0 248 Q340 202 690 232 T1200 218 V280 H0 Z',
        fill: '#0D241B', 'fill-opacity': '0.24',
      }),
      // Open archival journal spread (clear visible central-right subject)
      svgEl('path', {
        d: 'M712 66 Q800 50 886 74 V228 Q800 208 712 224 Z',
        fill: '#FFFEFA', 'fill-opacity': '0.12', stroke: '#E4F1E9', 'stroke-opacity': '0.32', 'stroke-width': '1.4',
      }),
      svgEl('path', {
        d: 'M886 74 Q972 50 1062 66 V224 Q972 208 886 228 Z',
        fill: '#FFFEFA', 'fill-opacity': '0.15', stroke: '#E4F1E9', 'stroke-opacity': '0.36', 'stroke-width': '1.4',
      }),
      // Turned corner fold on right page
      svgEl('path', {
        d: 'M1022 62 V96 C1022 101 1026 105 1031 105 H1062',
        stroke: '#F2D8A7', 'stroke-opacity': '0.68', 'stroke-width': '1.6', 'stroke-linejoin': 'round',
      }),
      // Bookmark ribbon
      svgEl('path', {
        d: 'M886 74 V246 L878 237 L870 246 V74',
        fill: '#D9AF77', 'fill-opacity': '0.42',
      })
    );
    // Editorial ruled lines on left journal page
    for (const [y, x2] of [[104, 845], [124, 862], [144, 830], [164, 850]]) {
      svg.append(svgEl('line', {
        x1: '738', y1: String(y), x2: String(x2), y2: String(y),
        stroke: '#EDF5F0', 'stroke-opacity': '0.24', 'stroke-width': '2', 'stroke-linecap': 'round',
      }));
    }
    // Signature botanical leaf resting gracefully across the right page
    svg.append(
      svgEl('path', {
        d: 'M918 198 C922 138 966 96 1038 92 C1032 154 988 202 918 198 Z',
        fill: '#8ED0AE', 'fill-opacity': '0.28', stroke: '#C8EBDA', 'stroke-opacity': '0.52', 'stroke-width': '1.35',
      }),
      svgEl('path', {
        d: 'M910 206 C944 174 982 142 1020 112',
        stroke: '#F6E4C2', 'stroke-opacity': '0.68', 'stroke-width': '1.5', 'stroke-linecap': 'round',
      }),
      svgEl('path', {
        d: 'M948 172 C956 158 964 148 974 140 M972 154 C984 152 996 150 1006 149 M940 180 C954 179 966 176 978 172',
        stroke: '#E4F4EB', 'stroke-opacity': '0.38', 'stroke-width': '1.15', 'stroke-linecap': 'round',
      }),
      svgEl('circle', {
        cx: '1044', cy: '76', r: '38',
        stroke: '#F0D7A6', 'stroke-opacity': '0.2', 'stroke-width': '1.1', 'stroke-dasharray': '4 6',
      })
    );
    return svg;
  }

  function createHeroArtwork(sceneKey = 'forest_desk') {
    return createHeroScene(sceneKey);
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
      pen: [
        ['path', { d: 'M12 20h9M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z' }],
      ],
      clock: [
        ['circle', { cx: 12, cy: 12, r: 9 }],
        ['path', { d: 'M12 7v5l3 2' }],
      ],
      folder: [
        ['path', { d: 'M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z' }],
      ],
      bridge: [
        ['circle', { cx: 6, cy: 12, r: 3 }],
        ['circle', { cx: 18, cy: 12, r: 3 }],
        ['path', { d: 'M9 12h6M6 9V6M18 18v-3' }],
      ],
      sliders: [
        ['path', { d: 'M4 6h16M4 12h16M4 18h16' }],
        ['circle', { cx: 9, cy: 6, r: 2, fill: 'var(--sheet)' }],
        ['circle', { cx: 15, cy: 12, r: 2, fill: 'var(--sheet)' }],
        ['circle', { cx: 10, cy: 18, r: 2, fill: 'var(--sheet)' }],
      ],
      upload: [
        ['path', { d: 'M12 16V5M7 10l5-5 5 5M4 19h16' }],
      ],
      check: [
        ['circle', { cx: 12, cy: 12, r: 9 }],
        ['path', { d: 'M8.5 12.2l2.3 2.3 4.8-5' }],
      ],
      alert: [
        ['path', { d: 'M12 9v4M12 17h.01' }],
        ['path', { d: 'M10.3 3.9L2.8 17.2A2 2 0 0 0 4.5 20h15a2 2 0 0 0 1.7-2.8L13.7 3.9a2 2 0 0 0-3.4 0Z' }],
      ],
      refresh: [
        ['path', { d: 'M20 11a8 8 0 1 0 2 5.3M20 4v7h-7' }],
      ],
      image: [
        ['rect', { x: 3, y: 4, width: 18, height: 16, rx: 2 }],
        ['circle', { cx: 8.5, cy: 9.5, r: 1.5 }],
        ['path', { d: 'M21 15l-5-5L5 20' }],
      ],
      file: [
        ['path', { d: 'M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8Z' }],
        ['path', { d: 'M14 3v5h5M9 13h6M9 17h4' }],
      ],
    };
    for (const [tag, attrs] of paths[name] || paths.leaf) {
      svg.append(svgEl(tag, attrs));
    }
    return svg;
  }

  function mountHeroScene(sceneKey = 'forest_desk') {
    const heroMount = document.getElementById('heroArtworkMount');
    if (heroMount) {
      heroMount.replaceChildren(createHeroScene(sceneKey));
    }
  }

  function mountMarks(sceneKey = 'forest_desk') {
    const topMount = document.getElementById('brandLogoMount');
    if (topMount) {
      topMount.replaceChildren(createLogoSvg(28));
    }
    const lockMount = document.getElementById('lockLogoMount');
    if (lockMount) {
      lockMount.replaceChildren(createLogoSvg(52));
    }
    mountHeroScene(sceneKey);
  }

  window.RecallLeafBrand = {
    createLogoSvg,
    createHeroArtwork,
    createHeroScene,
    mountHeroScene,
    createIcon,
    mountMarks,
  };
})();
