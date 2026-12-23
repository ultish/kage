/* Book covers drawn from a short code such as "fox-sun-4831": a scene, a sky and a number that settles every random choice.
   The same code always draws the same cover, so changing a scene here changes the covers people have already picked. */
const NIGHT = '#241c4a', LAMP = '#fff1b0', SUN = '#ffc62e';
/* Each sky: background, moon, the far hill, and the title's colour. */
export const SKIES = {
  sun: [SUN, LAMP, '#e79a2b', NIGHT], coral: ['#f2603c', LAMP, '#b8412f', NIGHT], mint: ['#7fd0c0', LAMP, '#4a9a94', NIGHT],
  pink: ['#f6b7c8', LAMP, '#d9809c', NIGHT], lilac: ['#c9beeb', LAMP, '#8f7fc4', NIGHT], lamp: [LAMP, '#f2603c', '#e79a2b', NIGHT],
  dusk: ['#3a2f6b', SUN, '#5b4b9a', LAMP],
};

function dice(seed) { // mulberry32
  let a = seed >>> 0;
  const next = () => {
    a = a + 0x6d2b79f5 | 0;
    let t = Math.imul(a ^ a >>> 15, 1 | a);
    t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
    return ((t ^ t >>> 14) >>> 0) / 4294967296;
  };
  return { between: (lo, hi) => lo + next() * (hi - lo), chance: p => next() < p, whole: (lo, hi) => lo + Math.floor(next() * (hi - lo + 1)) };
}
const n = x => Math.round(x * 10) / 10;
const circle = (x, y, r, fill) => `<circle cx="${n(x)}" cy="${n(y)}" r="${n(r)}" fill="${fill}"/>`;
const rect = (x, y, w, h, fill = NIGHT) => `<rect x="${n(x)}" y="${n(y)}" width="${n(w)}" height="${n(h)}" fill="${fill}"/>`;
const path = (d, fill = NIGHT) => `<path d="${d}" fill="${fill}"/>`;
const line = (d, width, color = NIGHT) => `<path d="${d}" fill="none" stroke="${color}" stroke-width="${width}" stroke-linecap="round" stroke-linejoin="round"/>`;
const at = (x, y, scale, body, flip = false) => `<g transform="translate(${n(x)} ${n(y)}) scale(${flip ? -n(scale * 100) / 100 : n(scale * 100) / 100} ${n(scale * 100) / 100})">${body}</g>`;

/* Things to put in a picture. Each stands on (0, 0). */
const FOX = `<g transform="translate(-100 -187)">${['M122 184C166 192 198 164 191 128C188 106 171 98 157 106C167 128 157 148 122 154Z', 'M191 128C188 106 171 98 157 106C161 117 161 125 157 133C166 128 170 136 176 131C180 128 186 134 191 128Z', 'M74 100C62 126 64 158 66 187H128C152 180 150 134 122 104Z', 'M74 104C60 122 60 146 68 160C84 152 94 134 94 112Z', 'M66 168C74 172 82 172 88 168L89 188H60C55 188 55 181 60 179C65 177 66 174 66 168Z', 'M96 188C91 188 90 180 97 178C106 175 122 176 126 188Z', 'M56 52C52 36 52 22 56 14C59 9 64 10 67 14L88 40Z', 'M23 91C18 87 20 80 27 78C38 75 44 69 48 59C55 44 67 36 84 35C116 33 138 54 136 82C134 105 116 118 92 118C68 118 42 107 23 91Z', 'M76 48C72 32 72 16 77 7C80 2 86 3 90 7C104 20 116 36 122 52Z', 'M84 19C82 27 82 34 84 42C92 38 99 38 106 41C100 32 93 25 84 19Z', 'M23 91C21 89 20 87 20.500 84.500C38 83 54 84 65 93C78 104 98 103 116 90C122 102 112 118 92 118C68 118 42 107 23 91Z'].map(d => path(d)).join('')}<ellipse cx="24" cy="83" rx="7" ry="5.5" fill="${NIGHT}"/><ellipse cx="68" cy="72" rx="6" ry="7.5" fill="${LAMP}"/></g>`;
const FIR = path('M0 4V0L-26 -44H-13L-34 -84H-17L-32 -122H-14L0 -160L14 -122H32L17 -84H34L13 -44H26Z');
const CAT = path('M-13 2C-17 -14 -12 -26 -7 -31C-11 -35 -12 -41 -11 -50L-4 -44H4L11 -50C12 -41 11 -35 7 -31C12 -26 17 -14 13 2Z') + line('M11 -2C24 0 27 -10 22 -18C19 -23 24 -28 28 -25', 4.5);
const TORII = path('M-31 -53C-14 -48 14 -48 31 -53L29 -45H-29Z') + rect(-23, -38, 46, 5) + rect(-19, -47, 6, 50) + rect(13, -47, 6, 50) + rect(-3, -46, 6, 10);
const HOUSE = window => path('M-24 -20L0 -38L24 -20H19V3H-19V-20Z') + rect(8, -38, 6, 12) + rect(-10, -15, 8, 8, window) + rect(2, -15, 8, 8, window);
const REED = path('M-1 4V-34H1V4Z') + path('M0 -33C-7 -40 -4 -47 0 -53C4 -47 7 -40 0 -33Z');
const BOAT = path('M-17 -5H17L11 4H-11Z') + path('M-1 -7V-34L-14 -9Z') + path('M2 -7V-28L12 -9Z');

const scenes = {
  fox: s => (s.chance(.45) ? s.stand(s.between(8, 14), .17, FIR) : '') + s.stand(s.moon.x, s.between(.24, .29), FOX, s.chance(.3)),
  forest: s => Array.from({ length: s.whole(4, 6) }, (_, i) => { const x = 5 + i * s.between(12, 15); return s.stand(x, x < 46 ? s.between(.2, .36) : s.between(.09, .14), FIR); }).join(''),
  reeds: s => Array.from({ length: s.whole(3, 5) }, (_, i) => s.stand(8 + i * s.between(9, 12), s.between(.6, 1.05), REED)).join(''),
  cat: s => s.stand(s.moon.x + s.between(-4, 4), s.between(.75, .95), CAT, s.chance(.5)),
  gate: s => s.stand(s.moon.x, s.between(.62, .8), TORII) + (s.chance(.5) ? s.stand(s.between(76, 82), .1, FIR) : ''),
  house: s => s.stand(s.between(26, 38), s.between(.6, .8), HOUSE(s.light)) + s.stand(s.between(8, 11), s.between(.16, .24), FIR),
  fuji: s => {
    const x = s.between(30, 42), top = s.between(48, 56), w = s.between(40, 48), k = .28;
    return path(`M${n(x - w)} 104Q${n(x - 12)} 84 ${n(x - 5)} ${n(top)}H${n(x + 5)}Q${n(x + 12)} 84 ${n(x + w)} 104Z`, s.far)
      + path(`M${n(x - 5)} ${n(top)}H${n(x + 5)}L${n(x + 5 + 24 * k)} ${n(top + 15)}l-4 -3l-4 5l-4 -5l-4 5l-4 -5l-${n(3.5)} 3Z`, s.sky === 'lamp' ? '#fffbea' : LAMP);
  },
  sea: s => {
    const y = s.between(76, 84), wave = (top, fill, shift) => path(`M${-shift} ${n(top)}${'q5 -5 10 0t10 0'.repeat(6)}V122H-20Z`, fill);
    return wave(y, s.far, s.between(0, 10)) + at(s.between(22, 44), y + 6, s.between(.8, 1.05), BOAT, s.chance(.5)) + wave(y + 9, NIGHT, s.between(8, 18));
  },
  bamboo: s => Array.from({ length: s.whole(2, 4) }, (_, i) => {
    const x = 7 + i * s.between(11, 14), w = s.between(3, 4.5), joint = s.between(15, 22);
    let out = rect(x, -2, w, 124);
    for (let y = s.between(4, 16); y < 90; y += joint) {
      out += rect(x - .5, y, w + 1, 1.2, s.back);
      if (s.chance(.55)) { const d = s.chance(.5) ? 1 : -1, e = d > 0 ? x + w : x; out += path(`M${n(e)} ${n(y)}q${7 * d} -1 ${12 * d} 7q${-8 * d} 0 ${-12 * d} -7Z`); }
    }
    return out;
  }).join(''),
  lanterns: s => {
    const glow = ['dusk', 'mint', 'lamp'].includes(s.sky) ? '#f2603c' : s.sky === 'coral' ? SUN : LAMP;
    return Array.from({ length: s.whole(2, 3) }, (_, i) => {
      const x = 13 + i * s.between(16, 19), y = s.between(26, 62), r = s.between(6, 8);
      return line(`M${n(x)} -2V${n(y)}`, .9) + `<ellipse cx="${n(x)}" cy="${n(y + r)}" rx="${n(r)}" ry="${n(r * 1.15)}" fill="${glow}"/>`
        + [.55, 1, 1.45].map(k => line(`M${n(x - r * (k === 1 ? .98 : .85))} ${n(y + r * k)}H${n(x + r * (k === 1 ? .98 : .85))}`, .6)).join('')
        + rect(x - 3, y - 2, 6, 2.4) + rect(x - 3, y + r * 2.05, 6, 2.4) + line(`M${n(x)} ${n(y + r * 2.3)}v5`, .9);
    }).join('');
  },
  town: s => {
    let out = '', x = -2;
    while (x < 92) {
      const w = s.between(9, 16), tall = x + w < 60 ? s.between(20, 46) : s.between(8, 16), top = 98 - tall;
      out += rect(x, top, w + .3, 30);
      for (let wy = top + 4; wy < 94; wy += 7) for (let wx = x + 2.5; wx < x + w - 3; wx += 5) if (s.chance(.42)) out += rect(wx, wy, 2.4, 3, s.light);
      x += w;
    }
    return out;
  },
  train: s => {
    const y = s.between(70, 78), x = s.between(-14, 0), cars = 3;
    let out = rect(0, y + 13, 90, 2.5);
    for (let p = s.between(4, 12); p < 90; p += 17) out += rect(p, y + 13, 3, 40);
    for (let c = 0; c < cars; c++) {
      const cx = x + c * 25;
      out += `<rect x="${n(cx)}" y="${n(y)}" width="24" height="11" rx="2.5" fill="${NIGHT}"/>` + [2.5, 8, 13.5, 19].map(k => rect(cx + k, y + 2.5, 3.2, 4, s.light)).join('') + circle(cx + 6, y + 11.5, 1.6, NIGHT) + circle(cx + 18, y + 11.5, 1.6, NIGHT);
    }
    return out;
  },
};
export const SCENES = Object.keys(scenes);

/* Books nobody has picked a cover for get one from their number. */
export function autoArt(id) {
  const d = dice(id * 7919);
  return `${SCENES[(id * 5 + 2) % SCENES.length]}-${Object.keys(SKIES)[(id * 3 + 1) % 7]}-${d.whole(1, 99999)}`;
}
export function randomArt(sky, scene) {
  const any = list => list[Math.floor(Math.random() * list.length)];
  return `${scene ?? any(SCENES)}-${sky ?? any(Object.keys(SKIES))}-${1 + Math.floor(Math.random() * 99999)}`;
}

function draw(art) {
  const [scene, sky, seed] = art.split('-');
  const [back, moonFill, far] = SKIES[sky] ?? SKIES.sun, d = dice(Number(seed) || 1);
  const a = d.between(92, 100), b = d.between(76, 88), c = d.between(90, 98);
  const ground = x => { const t = x / 90; return (1 - t) ** 2 * a + 2 * t * (1 - t) * b + t * t * c; };
  const moon = { x: d.between(28, 40), y: d.between(48, 64), r: d.between(17, 25) };
  const s = { ...d, moon, far, back, sky, light: sky === 'sun' || sky === 'lamp' ? SUN : LAMP, stand: (x, scale, body, flip) => at(x, ground(x) + 1.5, scale, body, flip) };
  let out = rect(0, 0, 90, 120, back);
  if (scene === 'lanterns' || scene === 'town' || scene === 'train' || scene === 'fuji') { moon.y = d.between(20, 34); moon.r = d.between(8, 13); moon.x = d.between(14, 40); }
  if (sky === 'dusk') moon.x = Math.min(moon.x, 48 - moon.r); // clear of the pale title
  if (sky === 'dusk') for (let i = 0; i < 16; i++) out += circle(d.between(3, 87), d.between(4, 70), d.between(.35, .9), LAMP);
  if (scene !== 'lanterns') {
    out += circle(moon.x, moon.y, moon.r, moonFill);
    if (['forest', 'house', 'reeds', 'train'].includes(scene) && d.chance(.4)) out += circle(moon.x + moon.r * .45, moon.y - moon.r * .2, moon.r * .85, back); // a crescent
  }
  const picture = (scenes[scene] ?? scenes.fox)(s);
  if (!['sea', 'town', 'train', 'fuji'].includes(scene) && d.chance(.6)) out += path(`M0 ${n(d.between(78, 88))}Q${n(d.between(20, 70))} ${n(d.between(66, 78))} 90 ${n(d.between(78, 90))}V120H0Z`, far);
  out += picture;
  if (scene !== 'sea') out += path(`M0 ${n(a)}Q45 ${n(b)} 90 ${n(c)}V122H0Z`);
  if (['fox', 'forest', 'sea', 'gate', 'fuji'].includes(scene) && d.chance(.35)) for (let i = 0; i < 3; i++) { const x = d.between(8, 40), y = d.between(12, 34); out += line(`M${n(x)} ${n(y)}q2 -2.4 3.6 0q1.800 -2.4 3.6 0`, .9, sky === 'dusk' ? LAMP : NIGHT); }
  return `<svg viewBox="0 0 90 120" preserveAspectRatio="xMidYMid slice" aria-hidden="true">${out}</svg>`;
}
export function drawCover(art, title) {
  const box = document.createElement('span'), words = document.createElement('span');
  box.className = 'cover made'; box.lang = 'ja'; box.ariaHidden = 'true';
  box.innerHTML = draw(art); // built only from the numbers above
  words.textContent = title.replace(/^新装版[\s　]*/, '').replace(/[\s　]*[（(].*/, '').replace(/[\s　]+\S*(版|文庫|合本)\S*$/, '').trim() || title;
  words.style.color = (SKIES[art.split('-')[1]] ?? SKIES.sun)[3];
  box.append(words);
  return box;
}
