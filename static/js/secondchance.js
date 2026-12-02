(function () {
  'use strict';
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  // Sound effects, generated in the browser (no audio files). Browsers only allow audio after the first
  // click, so sound starts from your first click. The speaker button in the navbar turns it on or off.
  var AudioCtx = window.AudioContext || window.webkitAudioContext;
  var audio = null;
  var master = null;
  var unlocked = false;
  var soundOn = true;
  try { soundOn = window.localStorage.getItem('scSound') !== 'off'; } catch (err) { soundOn = true; }
  function unlock() { unlocked = true; getCtx(); }
  ['pointerdown', 'keydown', 'touchstart'].forEach(function (name) {
    document.addEventListener(name, unlock, true);
  });
  function getCtx() {
    if (!AudioCtx || !unlocked) { return null; }
    if (!audio) {
      audio = new AudioCtx();
      master = audio.createGain();
      master.gain.value = 1;
      var comp = audio.createDynamicsCompressor();
      comp.threshold.value = -18;
      comp.ratio.value = 6;
      master.connect(comp);
      comp.connect(audio.destination);
    }
    if (audio.state === 'suspended') { audio.resume(); }
    return audio;
  }
  function tone(freq, dur, type, vol, endFreq, delay) {
    var c = getCtx();
    if (!c || !soundOn) { return; }
    var t = c.currentTime + (delay || 0);
    var o = c.createOscillator();
    var g = c.createGain();
    o.type = type || 'sine';
    o.frequency.setValueAtTime(freq, t);
    if (endFreq) { o.frequency.exponentialRampToValueAtTime(endFreq, t + dur); }
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(vol || 0.3, t + 0.01);
    g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
    o.connect(g);
    g.connect(master);
    o.start(t);
    o.stop(t + dur + 0.05);
  }
  function noise(dur, f0, f1, vol, delay) {
    var c = getCtx();
    if (!c || !soundOn) { return; }
    var t = c.currentTime + (delay || 0);
    var len = Math.floor(c.sampleRate * dur);
    var buf = c.createBuffer(1, len, c.sampleRate);
    var data = buf.getChannelData(0);
    for (var i = 0; i < len; i++) { data[i] = Math.random() * 2 - 1; }
    var src = c.createBufferSource();
    src.buffer = buf;
    var filter = c.createBiquadFilter();
    filter.type = 'bandpass';
    filter.Q.value = 3;
    filter.frequency.setValueAtTime(f0, t);
    filter.frequency.exponentialRampToValueAtTime(f1, t + dur);
    var g = c.createGain();
    g.gain.setValueAtTime(vol || 0.4, t);
    g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
    src.connect(filter);
    filter.connect(g);
    g.connect(master);
    src.start(t);
    src.stop(t + dur + 0.05);
  }
  var sfx = {
    tick: function () { tone(1250, 0.05, 'square', 0.22, 800); },
    hover: function () { tone(1800, 0.025, 'triangle', 0.07); },
    pop: function () { tone(480 + Math.random() * 240, 0.12, 'sine', 0.35, 900); },
    confirm: function () { tone(660, 0.12, 'triangle', 0.35); tone(990, 0.2, 'triangle', 0.35, null, 0.09); },
    warn: function () { tone(220, 0.22, 'sawtooth', 0.3, 110); tone(160, 0.25, 'square', 0.18, 90, 0.05); },
    whoosh: function () { noise(0.28, 400, 2400, 0.35); },
    lock: function () { tone(1500, 0.06, 'square', 0.3); tone(950, 0.09, 'square', 0.3, null, 0.08); },
    gate: function () {
      tone(95, 1.4, 'sawtooth', 0.35, 160);
      noise(1.4, 250, 900, 0.4);
      tone(200, 0.15, 'square', 0.45, 60);
      tone(170, 0.18, 'square', 0.4, 50, 0.95);
    },
    door: function () {
      noise(0.5, 400, 2200, 0.7);
      tone(520, 0.25, 'square', 0.35, 360);
      tone(780, 0.2, 'triangle', 0.3, 500, 0.03);
      tone(150, 0.35, 'sine', 0.9, 42, 0.32);
    },
    boing: function () { tone(260, 0.3, 'sine', 0.5, 640); tone(640, 0.24, 'sine', 0.4, 300, 0.2); }
  };
  var soundBtn = document.getElementById('soundToggle');
  function showSound() {
    if (!soundBtn) { return; }
    soundBtn.setAttribute('aria-pressed', soundOn ? 'true' : 'false');
    var icon = soundBtn.querySelector('i');
    if (icon) { icon.className = soundOn ? 'bi bi-volume-up-fill' : 'bi bi-volume-mute-fill'; }
  }
  showSound();
  if (soundBtn) {
    soundBtn.addEventListener('click', function () {
      soundOn = !soundOn;
      try { window.localStorage.setItem('scSound', soundOn ? 'on' : 'off'); } catch (err) { /* ignore */ }
      showSound();
      sfx.confirm();
    });
  }

  // 3D tilt: cards follow the mouse
  if (!reduce) {
    document.querySelectorAll('[data-tilt]').forEach(function (el) {
      var max = parseFloat(el.getAttribute('data-tilt')) || 8;
      el.addEventListener('mousemove', function (e) {
        var r = el.getBoundingClientRect();
        var x = (e.clientX - r.left) / r.width - 0.5;
        var y = (e.clientY - r.top) / r.height - 0.5;
        el.style.transform = 'perspective(900px) rotateX(' + (-y * max) + 'deg) rotateY(' + (x * max) + 'deg)';
      });
      el.addEventListener('mouseleave', function () { el.style.transform = ''; });
    });
  }

  // Home page gate: tilts with the mouse, opens when clicked
  document.querySelectorAll('.hero-scene').forEach(function (scene) {
    var gate = scene.querySelector('.gate');
    if (!gate) { return; }
    function tilt(rx, ry) {
      gate.style.setProperty('--rx', rx + 'deg');
      gate.style.setProperty('--ry', ry + 'deg');
    }
    gate.addEventListener('click', function () {
      if (gate.classList.contains('open')) { return; }
      sfx.lock();
      window.setTimeout(sfx.gate, 150);
      tilt(0, 0);
      gate.classList.add('open');
    });
    if (!reduce) {
      scene.addEventListener('mousemove', function (e) {
        if (gate.classList.contains('open')) { return; }
        var r = scene.getBoundingClientRect();
        tilt(-((e.clientY - r.top) / r.height - 0.5) * 10, ((e.clientX - r.left) / r.width - 0.5) * 14);
      });
      scene.addEventListener('mouseleave', function () { if (!gate.classList.contains('open')) { tilt(0, 0); } });
    }
  });

  // Cell doors: click to lift or lower the bars
  document.querySelectorAll('.cell-door').forEach(function (door) {
    door.addEventListener('click', function (e) {
      if (e.target.closest('a, button')) { return; }
      door.classList.toggle('peek');
      sfx.door();
    });
  });

  // Progress bars grow from zero
  var bars = document.querySelectorAll('.sc-bar[data-width]');
  bars.forEach(function (bar) { bar.style.width = '0%'; });
  window.requestAnimationFrame(function () {
    window.requestAnimationFrame(function () {
      bars.forEach(function (bar) { bar.style.width = bar.getAttribute('data-width') + '%'; });
    });
  });

  // Numbers count up
  document.querySelectorAll('[data-count]').forEach(function (el) {
    var target = parseInt(el.getAttribute('data-count'), 10) || 0;
    if (reduce || target === 0) { el.textContent = target; return; }
    var start = null;
    function step(ts) {
      if (start === null) { start = ts; }
      var p = Math.min((ts - start) / 900, 1);
      el.textContent = Math.round(target * p);
      if (p < 1) { window.requestAnimationFrame(step); }
    }
    el.textContent = '0';
    window.requestAnimationFrame(step);
  });

  // Mascot Chance: eyes and head follow the cursor, speech bubble on click
  var mascot = document.getElementById('mascot');
  if (mascot) {
    var hiddenBefore = false;
    try { hiddenBefore = window.sessionStorage.getItem('scMascotHidden') === '1'; } catch (err) { hiddenBefore = false; }
    if (hiddenBefore) { mascot.classList.add('is-hidden'); }

    var svg = mascot.querySelector('svg');
    var head = document.getElementById('mascotHead');
    var eyes = mascot.querySelectorAll('.eye');
    document.addEventListener('mousemove', function (e) {
      eyes.forEach(function (eye) {
        var white = eye.querySelector('.eye-white');
        var pupil = eye.querySelector('.pupil');
        var r = white.getBoundingClientRect();
        var dx = e.clientX - (r.left + r.width / 2);
        var dy = e.clientY - (r.top + r.height / 2);
        var dist = Math.sqrt(dx * dx + dy * dy) || 1;
        var f = Math.min(dist / 120, 1) * 3.2;
        pupil.setAttribute('transform', 'translate(' + (dx / dist * f) + ',' + (dy / dist * f) + ')');
      });
      if (head && svg) {
        var s = svg.getBoundingClientRect();
        var hx = Math.max(-1, Math.min(1, (e.clientX - (s.left + s.width / 2)) / 500));
        var hy = Math.max(-1, Math.min(1, (e.clientY - (s.top + s.height * 0.3)) / 500));
        head.setAttribute('transform', 'translate(' + (hx * 3) + ',' + (hy * 2) + ') rotate(' + (hx * 6) + ' 65 72)');
      }
    });

    var bubble = document.getElementById('mascotBubble');
    var lines = [
      'One stage at a time!',
      'Every sentence has an end date.',
      'Progress counts. Keep recording!',
      'Six stages, one record.',
      'Need a hand with the pipeline?',
      'Bars up, doors open!'
    ];
    var timer = null;
    function say(text) {
      bubble.textContent = text;
      mascot.classList.add('talk');
      window.clearTimeout(timer);
      timer = window.setTimeout(function () { mascot.classList.remove('talk'); }, 3200);
    }
    mascot.addEventListener('click', function (e) {
      if (e.target.closest('.mascot-close')) { return; }
      sfx.boing();
      say(lines[Math.floor(Math.random() * lines.length)]);
    });
    document.getElementById('mascotClose').addEventListener('click', function () {
      mascot.classList.add('is-hidden');
      try { window.sessionStorage.setItem('scMascotHidden', '1'); } catch (err) { /* ignore */ }
    });
    var greeted = false;
    try { greeted = window.sessionStorage.getItem('scGreeted') === '1'; } catch (err) { greeted = false; }
    if (!greeted && !hiddenBefore) {
      window.setTimeout(function () { say("Hi, I'm Chance! Click me."); }, 1200);
      try { window.sessionStorage.setItem('scGreeted', '1'); } catch (err) { /* ignore */ }
    }
  }

  // Living background: floating sparks, a glow that follows the cursor, and bars that shift with the mouse
  var fx = document.querySelector('.bg-fx');
  if (fx && !reduce) {
    for (var i = 0; i < 26; i++) {
      var mote = document.createElement('span');
      var size = 3 + Math.random() * 7;
      mote.className = 'mote';
      mote.style.left = (Math.random() * 100) + '%';
      mote.style.width = size + 'px';
      mote.style.height = size + 'px';
      mote.style.animationDuration = (9 + Math.random() * 14) + 's';
      mote.style.animationDelay = '-' + (Math.random() * 20) + 's';
      mote.style.setProperty('--dx', ((Math.random() - 0.5) * 160) + 'px');
      fx.appendChild(mote);
    }
    var glow = document.getElementById('cursorGlow');
    var gx = -999, gy = -999, tx = -999, ty = -999;
    document.addEventListener('mousemove', function (e) {
      tx = e.clientX;
      ty = e.clientY;
      document.documentElement.style.setProperty('--mx', ((e.clientX / window.innerWidth) - 0.5).toFixed(3));
    });
    (function follow() {
      gx += (tx - gx) * 0.12;
      gy += (ty - gy) * 0.12;
      if (glow) { glow.style.transform = 'translate3d(' + gx + 'px,' + gy + 'px,0)'; }
      window.requestAnimationFrame(follow);
    })();
  }

  // Every click: a ripple at the pointer plus a sound that fits what was clicked
  function ripple(x, y) {
    if (reduce) { return; }
    var ring = document.createElement('span');
    ring.className = 'click-ripple';
    ring.style.left = x + 'px';
    ring.style.top = y + 'px';
    document.body.appendChild(ring);
    window.setTimeout(function () { if (ring.parentNode) { ring.parentNode.removeChild(ring); } }, 800);
  }
  document.addEventListener('click', function (e) {
    ripple(e.clientX, e.clientY);
    var t = e.target;
    if (!t.closest || t.closest('#mascot, #soundToggle, .padlock')) { return; }
    var el = t.closest('a, button, .btn, [type="submit"], select');
    if (!el) {
      if (t.closest('.gate, .cell-door')) { return; }
      sfx.pop();
      return;
    }
    if (el.matches('.btn-outline-danger, .btn-danger')) { sfx.warn(); }
    else if (el.matches('.btn-sc, [type="submit"]')) { sfx.confirm(); }
    else if (el.matches('.nav-link, .navbar-brand')) { sfx.whoosh(); }
    else { sfx.tick(); }
  });
  var lastHover = 0;
  document.addEventListener('mouseover', function (e) {
    var t = e.target;
    if (!t.closest) { return; }
    var el = t.closest('.btn, .nav-link, .cell-door, .stat-card, .id-badge');
    if (!el || (e.relatedTarget && el.contains(e.relatedTarget))) { return; }
    var now = Date.now();
    if (now - lastHover < 140) { return; }
    lastHover = now;
    sfx.hover();
  });
})();

// Stop double submits: disable submit buttons of POST forms once the form is sent.
(function () {
  document.addEventListener('submit', function (e) {
    var form = e.target;
    if (!form || !form.method || form.method.toLowerCase() !== 'post') { return; }
    var buttons = form.querySelectorAll('button[type="submit"]');
    setTimeout(function () {
      buttons.forEach(function (b) { b.disabled = true; });
    }, 0);
  });
  // Coming back with the browser Back button should not leave buttons disabled.
  window.addEventListener('pageshow', function () {
    document.querySelectorAll('button[type="submit"]').forEach(function (b) { b.disabled = false; });
  });
})();
