/* Moscow Time Map — MVP frontend.
 * Tiles: Martin serving the building_tiles view from PostGIS.
 * Time: one month-resolution value T (YYYYMM int); the slider only
 * re-filters client-side, no re-tiling.
 */

const MARTIN = 'http://127.0.0.1:3000';
const PASTVU_API = 'https://api.pastvu.com/api2';
const PASTVU_IMG = 'https://img.pastvu.com/h/';

const MIN_YEAR = 1450;
const MAX_YEAR = 2026;
const MONTHS_RU = ['январь','февраль','март','апрель','май','июнь',
                   'июль','август','сентябрь','октябрь','ноябрь','декабрь'];

const toMonthIndex = (y, m) => (y - MIN_YEAR) * 12 + (m - 1);
const fromMonthIndex = (i) => ({ year: MIN_YEAR + Math.floor(i / 12), month: (i % 12) + 1 });
const toYyyyMm = ({ year, month }) => year * 100 + month;

// ---------- map ----------

// Historical scope: the Kremlin and Kitay-gorod as a historic district
// (not the modern metro area). Navigation is locked to these bounds.
const REGION_BOUNDS = [[37.598, 55.741], [37.650, 55.763]];

const map = new maplibregl.Map({
  container: 'map',
  style: {
    version: 8,
    sources: {
      osm: {
        type: 'raster',
        tiles: ['https://tile.openstreetmap.org/{z}/{x}/{y}.png'],
        tileSize: 256,
        attribution: '© OpenStreetMap contributors',
        maxzoom: 19,
      },
    },
    layers: [
      { id: 'osm', type: 'raster', source: 'osm', paint: { 'raster-opacity': 0.55 } },
    ],
  },
  center: [37.6175, 55.7515],
  zoom: 15.3,
  pitch: 50,           // 3D by default
  maxBounds: REGION_BOUNDS,
  minZoom: 13,
});
map.addControl(new maplibregl.NavigationControl({ visualizePitch: true }));

const CONFIDENCE_COLORS = [
  'match', ['get', 'confidence'],
  'exact', '#7a9e6b',            // solid green: documented date
  'approximate', '#c9a45c',      // ochre: year known roughly
  /* district_estimate */ '#9a9a9a',
];

map.on('load', async () => {
  // Prefer live tiles from Martin/PostGIS; fall back to the static
  // demo GeoJSON when the backend isn't running.
  let useMartin = false;
  try {
    const r = await fetch(`${MARTIN}/catalog`, { signal: AbortSignal.timeout(2000) });
    useMartin = r.ok;
  } catch { /* backend down — demo mode */ }

  if (useMartin) {
    map.addSource('buildings', {
      type: 'vector',
      tiles: [`${MARTIN}/building_tiles/{z}/{x}/{y}`],
      minzoom: 10,
    });
  } else {
    console.info('Martin not reachable — using demo.geojson');
    map.addSource('buildings', { type: 'geojson', data: 'demo.geojson' });
  }

  map.addLayer({
    id: 'buildings-3d',
    type: 'fill-extrusion',
    source: 'buildings',
    ...(useMartin ? { 'source-layer': 'building_tiles' } : {}),
    paint: {
      'fill-extrusion-color': CONFIDENCE_COLORS,
      'fill-extrusion-height': ['get', 'render_height'],
      'fill-extrusion-base': 0,
      'fill-extrusion-opacity': 0.85,
    },
  });
  applyTimeFilter(currentYyyyMm());
  addRegionMask();
  loadOverlays();
});

// Dim everything outside the Kremlin/Kitay-gorod focus region.
function addRegionMask() {
  const [w, s] = REGION_BOUNDS[0];
  const [e, n] = REGION_BOUNDS[1];
  map.addSource('region-mask', {
    type: 'geojson',
    data: {
      type: 'Feature',
      properties: {},
      geometry: {
        type: 'Polygon',
        coordinates: [
          [[-180, -85], [180, -85], [180, 85], [-180, 85], [-180, -85]],
          [[w, s], [e, s], [e, n], [w, n], [w, s]],
        ],
      },
    },
  });
  map.addLayer({
    id: 'region-mask',
    type: 'fill',
    source: 'region-mask',
    paint: { 'fill-color': '#000', 'fill-opacity': 0.45 },
  });
}

// ---------- time slider ----------

const slider = document.getElementById('slider');
const dateLabel = document.getElementById('date-label');
const playBtn = document.getElementById('play');

slider.min = 0;
slider.max = toMonthIndex(MAX_YEAR, 12);
slider.value = toMonthIndex(MAX_YEAR, 12);
updateDateLabel();

function currentYyyyMm() {
  return toYyyyMm(fromMonthIndex(Number(slider.value)));
}

function updateDateLabel() {
  const { year, month } = fromMonthIndex(Number(slider.value));
  dateLabel.textContent = `${MONTHS_RU[month - 1]} ${year}`;
}

function applyTimeFilter(t) {
  updateDateLabel();
  if (!map.getLayer('buildings-3d')) return;
  map.setFilter('buildings-3d', [
    'all',
    ['<=', ['get', 'built_min'], t],
    ['any',
      ['==', ['get', 'demolished_max'], 0],
      ['>=', ['get', 'demolished_max'], t]],
  ]);
}

slider.addEventListener('input', () => applyTimeFilter(currentYyyyMm()));
slider.addEventListener('keydown', (e) => {
  if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
    const step = (e.shiftKey ? 12 : 1) * (e.key === 'ArrowLeft' ? -1 : 1);
    slider.value = Math.max(0, Math.min(Number(slider.max), Number(slider.value) + step));
    applyTimeFilter(currentYyyyMm());
    e.preventDefault();
  }
});

let playTimer = null;
playBtn.addEventListener('click', () => {
  if (playTimer) return stopPlay();
  if (Number(slider.value) >= Number(slider.max)) slider.value = 0;
  playBtn.textContent = '⏸';
  playTimer = setInterval(() => {
    if (Number(slider.value) >= Number(slider.max)) return stopPlay();
    slider.value = Number(slider.value) + 3;   // 3 months per tick
    applyTimeFilter(currentYyyyMm());
  }, 100);
});
function stopPlay() {
  clearInterval(playTimer);
  playTimer = null;
  playBtn.textContent = '▶';
}

// ---------- 3D toggle ----------

const toggle3d = document.getElementById('toggle-3d');
toggle3d.textContent = '2D';   // map starts in 3D
toggle3d.addEventListener('click', () => {
  const target = map.getPitch() > 20 ? 0 : 50;
  map.easeTo({ pitch: target, duration: 800 });
  toggle3d.textContent = target ? '2D' : '3D';
});

// ---------- historical raster overlays ----------

async function loadOverlays() {
  // layers.json mirrors the map_layers table for the no-backend MVP.
  // Later this endpoint comes from the API.
  const layers = await fetch('layers.json').then((r) => r.json()).catch(() => []);
  if (!layers.length) return;
  const layer = layers[0];
  if (layer.tile_template.includes('TODO')) return; // placeholder not configured yet

  map.addSource('historic', { type: 'raster', tiles: [layer.tile_template], tileSize: 256 });
  map.addLayer({
    id: 'historic',
    type: 'raster',
    source: 'historic',
    paint: { 'raster-opacity': layer.default_opacity ?? 0.8 },
  }, 'buildings-3d');

  document.getElementById('overlay-title').textContent = layer.title;
  document.getElementById('overlay-control').hidden = false;
  document.getElementById('overlay-opacity').addEventListener('input', (e) => {
    map.setPaintProperty('historic', 'raster-opacity', e.target.value / 100);
  });
}

// ---------- PastVu photos ----------

const photosPanel = document.getElementById('photos');
const photosList = document.getElementById('photos-list');
document.getElementById('photos-close').addEventListener('click', () => {
  photosPanel.hidden = true;
});

map.on('click', async (e) => {
  const { year } = fromMonthIndex(Number(slider.value));
  const params = {
    geo: [e.lngLat.lat, e.lngLat.lng],
    distance: 300,
    limit: 12,
    year, year2: year,   // only photos dated to the slider year
  };
  const url = `${PASTVU_API}?method=photo.giveNearestPhotos&params=${encodeURIComponent(JSON.stringify(params))}`;
  let data;
  try {
    data = await fetch(url).then((r) => r.json());
  } catch {
    return; // network/CORS issue — fail quietly in MVP
  }
  const photos = data.result?.photos ?? [];
  photosList.innerHTML = photos.length
    ? photos.map((p) => `
        <a href="https://pastvu.com/p/${p.cid}" target="_blank" rel="noopener">
          <img src="${PASTVU_IMG}${p.file}" alt="" loading="lazy">
          <div>${p.title ?? ''}</div>
          <div class="year">${p.year}${p.year2 && p.year2 !== p.year ? '–' + p.year2 : ''}</div>
        </a>`).join('')
    : `<div class="year">Нет фото за ${year} год в этом месте</div>`;
  photosPanel.hidden = false;
});
