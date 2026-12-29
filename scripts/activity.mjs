// Draws the last year of contributions as halftone: a busier day is a bigger dot.
// Runs daily from .github/workflows/activity.yml. No dependencies.
//   GITHUB_TOKEN=... node scripts/activity.mjs farazkayan
import { readFileSync, writeFileSync } from 'node:fs';

const login = process.argv[2];
const token = process.env.GITHUB_TOKEN;
if (!login || !token) throw new Error('Usage: GITHUB_TOKEN=... node scripts/activity.mjs <username>');

const res = await fetch('https://api.github.com/graphql', {
  method: 'POST',
  headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
  body: JSON.stringify({
    query: `query($login: String!) { user(login: $login) { contributionsCollection { contributionCalendar {
      totalContributions weeks { contributionDays { date contributionCount weekday } } } } } }`,
    variables: { login },
  }),
});
const json = await res.json();
const calendar = json.data?.user?.contributionsCollection?.contributionCalendar;
if (!calendar) throw new Error(`GitHub did not return a calendar: ${JSON.stringify(json.errors ?? json)}`);

const glyphs = JSON.parse(readFileSync(new URL('glyphs.json', import.meta.url), 'utf8'));
const draw = (list) => list.map(([d, x]) => `<path transform="translate(${x})" d="${d}"/>`).join('');

let x = 0;
const number = [...String(calendar.totalContributions)]
  .map((n) => {
    const [d, advance] = glyphs.digits[n];
    const g = `<path transform="translate(${x.toFixed(1)})" d="${d}"/>`;
    x += advance;
    return g;
  })
  .join('');

const W = 1200;
const H = 340;
const LEFT = 64;
const cell = (W - LEFT * 2) / calendar.weeks.length;
const max = Math.max(1, ...calendar.weeks.flatMap((w) => w.contributionDays.map((d) => d.contributionCount)));

let months = '';
let seen = calendar.weeks[0].contributionDays[0].date.slice(5, 7);
const weeks = calendar.weeks
  .map((week, i) => {
    const month = week.contributionDays[0].date.slice(5, 7);
    if (month !== seen) {
      seen = month;
      const label = Object.values(glyphs.months)[Number(month) - 1];
      if (i < calendar.weeks.length - 2) months += `<g transform="translate(${(LEFT + i * cell).toFixed(1)} 150)">${draw(label)}</g>`;
    }
    const dots = week.contributionDays
      .map((d) => {
        const n = d.contributionCount;
        const r = n ? cell * (0.2 + 0.3 * Math.sqrt(n / max)) : cell * 0.09;
        return `<circle cx="${(LEFT + (i + 0.5) * cell).toFixed(1)}" cy="${(180 + d.weekday * cell).toFixed(1)}" r="${r.toFixed(1)}"${n ? ' class="on"' : ''}/>`;
      })
      .join('');
    return `<g style="animation-delay:${(i * 0.045).toFixed(2)}s">${dots}</g>`;
  })
  .join('');

const label = `${calendar.totalContributions} contributions in the last year`;
writeFileSync(
  new URL('../assets/activity.svg', import.meta.url),
  `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img" aria-label="${label}">` +
    '<style>circle{fill:#b9c6d8}.on{fill:#101827}.w>g{animation:wave 8s ease-in-out infinite}' +
    '@keyframes wave{0%,9%,100%{transform:none}4%{transform:translateY(-11px)}}' +
    '.w .on{animation:tint 8s infinite;animation-delay:inherit}@keyframes tint{0%,12%,100%{fill:#101827}4%{fill:#2f6fc4}}' +
    '@media (prefers-reduced-motion:reduce){*{animation:none!important}}</style>' +
    `<rect width="${W}" height="${H}" rx="28" fill="#f3f6fa"/>` +
    `<g fill="#101827"><g transform="translate(${LEFT - 2} 96)">${number}<g transform="translate(${(x + 14).toFixed(1)})">${draw(glyphs.unit)}</g></g>${months}</g>` +
    `<g class="w">${weeks}</g></svg>\n`,
);
console.log(label);
