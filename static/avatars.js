/* Abstract identity avatars. Each of the six agents gets its own colours and glyph (identity only,
   not a personality). Usage: <span data-av="Zyron" data-size="64"></span>  or  Avatar.svg(name, size) */
const Avatar = (() => {
    const ID = {
        Zyron: ['#7c5cff', '#22d3ee', 'hex'], Minerva: ['#fbbf24', '#f43f5e', 'rings'],
        Theia: ['#22d3ee', '#3b82f6', 'eye'], Raven: ['#a5b4fc', '#475569', 'wing'],
        Sapien: ['#34d399', '#0ea5e9', 'leaf'], Orion: ['#f472b6', '#a855f7', 'stars'],
    };
    const G = {
        hex: '<polygon points="50,20 76,35 76,65 50,80 24,65 24,35"/><polygon points="50,38 62,45 62,57 50,64 38,57 38,45"/>',
        rings: '<circle cx="50" cy="50" r="28"/><circle cx="50" cy="50" r="17"/><circle cx="50" cy="50" r="5" fill="#fff"/>',
        eye: '<path d="M16 50Q50 20 84 50Q50 80 16 50Z"/><circle cx="50" cy="50" r="10" fill="#fff"/>',
        wing: '<path d="M22 68 50 28 78 68"/><path d="M36 68 50 46 64 68"/>',
        leaf: '<path d="M50 22C76 36 76 64 50 80 24 64 24 36 50 22Z"/><path d="M50 30V74"/>',
        stars: '<circle cx="28" cy="62" r="5" fill="#fff"/><circle cx="50" cy="50" r="5" fill="#fff"/><circle cx="72" cy="38" r="5" fill="#fff"/><path d="M28 62 50 50 72 38M50 50V76M50 50 40 28"/>',
    };
    let n = 0;
    const style = name => {
        if (ID[name]) return ID[name];
        let h = 0; for (const c of name) h = (h * 31 + c.charCodeAt(0)) % 360;
        return [`hsl(${h} 80% 62%)`, `hsl(${(h + 60) % 360} 80% 55%)`, 'rings'];
    };
    const svg = (name, size = 56) => {
        const [a, b, g] = style(name), id = 'av' + (++n);
        return `<svg class="avsvg" viewBox="0 0 100 100" width="${size}" height="${size}" role="img" aria-label="${name} avatar">
      <defs><linearGradient id="${id}" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="${a}"/><stop offset="1" stop-color="${b}"/></linearGradient>
      <radialGradient id="${id}h" cx=".3" cy=".25" r=".8"><stop offset="0" stop-color="#fff" stop-opacity=".35"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient></defs>
      <rect width="100" height="100" rx="30" fill="url(#${id})"/><rect width="100" height="100" rx="30" fill="url(#${id}h)"/>
      <g fill="none" stroke="#fff" stroke-width="4" stroke-linecap="round" stroke-linejoin="round" opacity=".95">${G[g]}</g></svg>`;
    };
    const hydrate = (root = document) => root.querySelectorAll('[data-av]:not([data-done])').forEach(el => {
        el.innerHTML = svg(el.dataset.av, +el.dataset.size || 56); el.dataset.done = 1;
    });
    document.addEventListener('DOMContentLoaded', () => hydrate());
    return { svg, hydrate, color: name => style(name)[0] };
})();