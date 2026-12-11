const Sound = (() => {
    const FILES = { start: 'bell', round: 'round', win: 'winner', draw: 'draw' };
    const cache = {}; let cur = null, gestured = false;
    const enabled = () => localStorage.getItem('snd_on') !== '0';
    const volume = () => { const v = parseInt(localStorage.getItem('snd_vol'), 10); return isNaN(v) ? 0.7 : Math.min(1, Math.max(0, v / 100)); };
    const get = n => cache[n] || (cache[n] = Object.assign(new Audio(`/static/sounds/${FILES[n]}.wav`), { preload: 'auto' }));
    const active = () => (navigator.userActivation ? navigator.userActivation.hasBeenActive : gestured);
    function play(n, { force = false } = {}) {
        if (!force && !enabled()) return false;
        try {
            const a = get(n);
            if (cur && cur !== a) { cur.pause(); cur.currentTime = 0; }  // never overlap two sounds
            a.volume = volume(); a.currentTime = 0; cur = a;
            const p = a.play();
            if (p && p.catch) p.catch(() => { /* blocked by autoplay policy: dropped, never replayed late */ });
            return true;
        } catch (e) { return false; }
    }
    function once(key, n) {
        if (localStorage.getItem(key)) return false;
        localStorage.setItem(key, '1');
        return play(n);
    }
    const unlock = () => { gestured = true; Object.keys(FILES).forEach(get); document.dispatchEvent(new Event('sound-unlocked')); };
    ['pointerdown', 'keydown', 'touchstart'].forEach(e => addEventListener(e, () => { if (!gestured) unlock(); }, { passive: true }));
    return { play, once, enabled, volume, needsGesture: () => enabled() && !active() };
})();