/* ==========================================================================
   SIPNU — app.js (Revisi lengkap: tema, mobile menu, slider, submit guard, dll.)
   ========================================================================== */
(function () {
  'use strict';

  var html = document.documentElement;

  /* ---------- 1. TEMA ---------- */
  function setTema(t) {
    html.dataset.tema = t;
    if (t === 'dark') html.classList.add('dark');
    else html.classList.remove('dark');
    try { localStorage.setItem('tema', t); } catch (e) { }
    var metaTema = document.querySelector('meta[name="theme-color"]');
    if (metaTema) metaTema.content = t === 'dark' ? '#060f0b' : '#f3f7f4';
  }
  var tombolTema = document.getElementById('tombol-tema');
  if (tombolTema) {
    tombolTema.addEventListener('click', function () {
      setTema(html.dataset.tema === 'dark' ? 'light' : 'dark');
    });
  }

  /* ---------- 2. MOBILE MENU ---------- */
  var menuToggle = document.querySelector('.menu-mobile-toggle');
  var navMenu = document.getElementById('nav-menu');
  if (menuToggle && navMenu) {
    menuToggle.setAttribute('aria-expanded', 'false');
    menuToggle.addEventListener('click', function () {
      var open = menuToggle.getAttribute('aria-expanded') === 'true';
      menuToggle.setAttribute('aria-expanded', String(!open));
      navMenu.classList.toggle('buka-mobile', !open);
      document.body.classList.toggle('menu-terbuka', !open);
    });
    document.addEventListener('click', function (e) {
      if (!navMenu.contains(e.target) && !menuToggle.contains(e.target)) {
        navMenu.classList.remove('buka-mobile');
        menuToggle.setAttribute('aria-expanded', 'false');
        document.body.classList.remove('menu-terbuka');
      }
    });
  }

  /* ---------- 3. HEADER SEMBUNYI SAAT SCROLL ---------- */
  var header = document.getElementById('header');
  var lastY = 0;
  if (header) {
    window.addEventListener('scroll', function () {
      var y = window.scrollY;
      if (y > lastY && y > 120) header.classList.add('sembunyi');
      else header.classList.remove('sembunyi');
      lastY = y;
    }, { passive: true });
  }

  /* ---------- 4. BACK TO TOP ---------- */
  var keAtas = document.getElementById('ke-atas');
  if (keAtas) {
    window.addEventListener('scroll', function () {
      keAtas.classList.toggle('tampil', window.scrollY > 420);
    }, { passive: true });
    keAtas.addEventListener('click', function () {
      window.scrollTo({ top: 0, behavior: 'smooth' });
    });
  }

  /* ---------- 5. REVEAL SCROLL ---------- */
  var reveals = document.querySelectorAll('.reveal-item');
  if (reveals.length) {
    if ('IntersectionObserver' in window) {
      var obs = new IntersectionObserver(function (entries) {
        entries.forEach(function (en) {
          if (en.isIntersecting) {
            en.target.classList.add('terlihat');
            obs.unobserve(en.target);
          }
        });
      }, { threshold: 0.12, rootMargin: '0px 0px -60px 0px' });
      reveals.forEach(function (el) { obs.observe(el); });
    } else {
      reveals.forEach(function (el) { el.classList.add('terlihat'); });
    }
  }

  /* ---------- 6. SHOW/HIDE PASSWORD ---------- */
  document.querySelectorAll('.lihat').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var wrap = btn.closest('.sandi');
      var input = wrap ? wrap.querySelector('input') : null;
      if (!input) return;
      var show = input.type === 'password';
      input.type = show ? 'text' : 'password';
      btn.textContent = show ? 'Sembunyi' : 'Lihat';
      btn.setAttribute('aria-label', show ? 'Sembunyikan kata sandi' : 'Tampilkan kata sandi');
    });
  });

  /* ---------- 7. SLIDER HERO (DINAMIS) ---------- */
  var slider = document.querySelector('.slider-container');
  if (slider) {
    var slides = [];
    var dataEl = document.getElementById('slider-data');
    if (dataEl) {
      try { slides = JSON.parse(dataEl.textContent) || []; } catch (e) { slides = []; }
    }
    if (!slides.length) {
      slides = [{
        img: 'https://images.unsplash.com/photo-1548625361-ec5ac892a70e?auto=format&fit=crop&w=1200&q=80',
        badge: 'HEADLINE',
        judul: 'Selamat Datang di Website Resmi PR IPNU IPPNU Desa Banjardowo',
        link: '/profil'
      }];
    }

    var idx = 0;
    var imgEl = slider.querySelector('img');
    var badgeEl = slider.querySelector('.badge-headline');
    var h2El = slider.querySelector('.slider-konten h2');
    var linkEl = slider.querySelector('.baca-selengkapnya');
    var dotsWrap = slider.querySelector('.slider-dots');
    var dots = [];
    var autoTimer = null;

    function stopAuto() {
      if (autoTimer) { clearInterval(autoTimer); autoTimer = null; }
    }
    function startAuto() {
      stopAuto();
      if (slides.length > 1) {
        autoTimer = setInterval(function () { go(1); }, 7000);
      }
    }
    function render() {
      var s = slides[idx];
      var fallbackEl = slider.querySelector('.slider-fallback');
      if (imgEl) {
        if (s.img) {
          imgEl.src = s.img;
          imgEl.style.display = 'block';
          if (fallbackEl) fallbackEl.style.display = 'none';
        } else {
          imgEl.style.display = 'none';
          if (fallbackEl) fallbackEl.style.display = 'block';
        }
      }
      if (badgeEl) badgeEl.textContent = s.badge;
      if (h2El) h2El.textContent = s.judul;
      if (linkEl) linkEl.href = s.link;
      dots.forEach(function (d, i) { d.classList.toggle('aktif', i === idx); });
    }
    function go(step) {
      idx = (idx + step + slides.length) % slides.length;
      render();
      startAuto();
    }

    if (dotsWrap) {
      dotsWrap.innerHTML = '';
      slides.forEach(function (_, i) {
        var d = document.createElement('span');
        d.className = 'dot' + (i === 0 ? ' aktif' : '');
        d.setAttribute('role', 'tab');
        d.setAttribute('aria-label', 'Slide ' + (i + 1));
        d.style.cursor = 'pointer';
        d.addEventListener('click', function () { idx = i; render(); startAuto(); });
        dotsWrap.appendChild(d);
      });
      dots = Array.prototype.slice.call(dotsWrap.querySelectorAll('.dot'));
    }

    var prev = slider.querySelector('.slider-btn.prev');
    var next = slider.querySelector('.slider-btn.next');
    if (prev) prev.addEventListener('click', function () { go(-1); });
    if (next) next.addEventListener('click', function () { go(1); });

    startAuto();
  }

  /* ---------- 8. JAM DIGITAL TICKER ---------- */
  var jamEl = document.getElementById('jam-digital');
  if (jamEl) {
    (function tick() {
      var n = new Date();
      var pad = function (x) { return String(x).padStart(2, '0'); };
      jamEl.textContent = pad(n.getHours()) + '.' + pad(n.getMinutes()) + '.' + pad(n.getSeconds());
      setTimeout(tick, 1000);
    })();
  }

  /* ---------- 9. AUTO-DISMISS FLASH ---------- */
  document.querySelectorAll('.pesan').forEach(function (p) {
    setTimeout(function () {
      p.style.transition = 'opacity .3s, transform .3s';
      p.style.opacity = '0';
      p.style.transform = 'translateY(-10px)';
      setTimeout(function () { p.remove(); }, 320);
    }, 5500);
  });

  /* ---------- 10. DROPDOWN NAV (Mobile) — sinkron dengan CSS 1100 ---------- */
  var isMobileNav = window.matchMedia('(max-width: 1100px)');

  document.querySelectorAll('.nav-toggle').forEach(function (btn) {
    btn.addEventListener('click', function (e) {
      if (!isMobileNav.matches) return;
      e.preventDefault();
      var parent = btn.closest('.nav-item-dropdown');
      if (!parent) return;
      var dd = parent.querySelector('.nav-dropdown');
      var open = dd.style.display === 'block';
      document.querySelectorAll('.nav-dropdown').forEach(function (x) { x.style.display = 'none'; });
      dd.style.display = open ? 'none' : 'block';
    });
  });

  /* ---------- 11. SUBMIT GUARD ---------- */
  document.querySelectorAll('form').forEach(function (form) {
    form.addEventListener('submit', function (e) {
      if (e.defaultPrevented) return;
      if (!form.checkValidity()) return;

      var btns = form.querySelectorAll('button[type="submit"]');
      if (!btns.length) return;

      var anyDisabled = Array.prototype.some.call(btns, function (b) { return b.disabled; });
      if (anyDisabled) {
        e.preventDefault();
        return;
      }

      btns.forEach(function (b) { b.disabled = true; });
      setTimeout(function () {
        btns.forEach(function (b) { b.disabled = false; });
      }, 8000);
    });
  });

  /* ---------- 12. PWA INSTALL PROMPT ---------- */
  var deferredPrompt = null;
  var installBtn = document.getElementById('tombol-install');

  window.addEventListener('beforeinstallprompt', function (e) {
    e.preventDefault();
    deferredPrompt = e;
    if (installBtn) installBtn.hidden = false;
  });

  if (installBtn) {
    installBtn.addEventListener('click', function () {
      if (!deferredPrompt) return;
      deferredPrompt.prompt();
      deferredPrompt.userChoice.then(function () {
        deferredPrompt = null;
        installBtn.hidden = true;
      });
    });
  }

  window.addEventListener('appinstalled', function () {
    deferredPrompt = null;
    if (installBtn) installBtn.hidden = true;
  });

})();
