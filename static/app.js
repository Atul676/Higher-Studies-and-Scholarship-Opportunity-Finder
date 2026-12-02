// StudyFinder interactions: header elevation, live filters, search shortcut,
// password peek, confirm-password check, submit feedback, flash auto-dismiss.
(function () {
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];

  // Header gets a deeper shadow once the page scrolls.
  const header = $("#siteHeader");
  if (header) {
    const onScroll = () => header.classList.toggle("is-scrolled", window.scrollY > 8);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
  }

  // Filters apply as soon as a dropdown or checkbox changes (the Apply button still works without JS).
  $$("form[data-autosubmit]").forEach((form) => {
    form.addEventListener("change", (e) => {
      if (e.target.matches("select, input[type=checkbox]")) form.requestSubmit();
    });
  });

  // Press "/" to jump to the search box.
  const search = $("[data-search-focus]");
  if (search) {
    document.addEventListener("keydown", (e) => {
      const typing = /^(input|textarea|select)$/i.test(document.activeElement.tagName);
      if (e.key === "/" && !typing && !e.metaKey && !e.ctrlKey) { e.preventDefault(); search.focus(); }
    });
  }

  // Show / hide password.
  $$("[data-peek]").forEach((btn) => {
    const input = document.getElementById(btn.dataset.peek);
    btn.addEventListener("click", () => {
      const show = input.type === "password";
      input.type = show ? "text" : "password";
      btn.setAttribute("aria-label", show ? "Hide password" : "Show password");
      btn.innerHTML = `<i class="bi bi-eye${show ? "-slash" : ""}"></i>`;
    });
  });

  // Live "passwords match" hint on the register form.
  const pw = $("#password"), confirm = $("#confirm"), msg = $("#confirmMsg");
  if (pw && confirm && msg) {
    const check = () => {
      if (!confirm.value) { msg.textContent = ""; return; }
      const ok = pw.value === confirm.value;
      msg.textContent = ok ? "Passwords match." : "Passwords do not match yet.";
      msg.style.color = ok ? "var(--lagoon)" : "var(--rose-ink)";
    };
    pw.addEventListener("input", check);
    confirm.addEventListener("input", check);
  }

  // Spinner on the submit button, and no double submits.
  $$("form[method=post]").forEach((form) => {
    form.addEventListener("submit", () => {
      const btn = $("button[type=submit].btn", form);
      if (!btn || form.dataset.busy) return;
      form.dataset.busy = "1";
      btn.classList.add("is-loading");
    });
  });

  // Flash messages close themselves after 6 seconds.
  $$("#flash .alert").forEach((el) => {
    setTimeout(() => window.bootstrap && bootstrap.Alert.getOrCreateInstance(el).close(), 6000);
  });

  // ---------- Reveal, counters, and cover photos ----------
  const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;

  // Keep primary navigation available while browsing long result lists.
  if (header) header.classList.remove("is-hidden");

  // Elements fade and rise into view once, staggered by --d.
  const reveal = $$("[data-reveal]");
  if (reveal.length && "IntersectionObserver" in window && !reduceMotion) {
    const io = new IntersectionObserver((entries) => entries.forEach((e) => {
      if (!e.isIntersecting) return;
      const el = e.target;
      el.classList.add("in"); io.unobserve(el);
      setTimeout(() => el.removeAttribute("data-reveal"), 1100);   // hand transforms back to hover styles
    }), { rootMargin: "0px 0px -8% 0px", threshold: 0.08 });
    reveal.forEach((el) => io.observe(el));
  } else reveal.forEach((el) => el.removeAttribute("data-reveal"));

  // Numbers count up when they appear.
  const counters = $$("[data-count]");
  if (counters.length && "IntersectionObserver" in window && !reduceMotion) {
    const co = new IntersectionObserver((entries) => entries.forEach((e) => {
      if (!e.isIntersecting) return;
      co.unobserve(e.target);
      const end = +e.target.dataset.count, t0 = performance.now(), dur = 900;
      (function tick(now) {
        const p = Math.min(1, (now - t0) / dur);
        e.target.textContent = Math.round(end * (1 - Math.pow(1 - p, 3)));
        if (p < 1) requestAnimationFrame(tick);
      })(t0);
    }));
    counters.forEach((el) => { el.textContent = "0"; co.observe(el); });
  }

  // University photos. Order: own photo or official photo URL (set by the server)
  // -> Wikipedia lead photo -> live preview of the official website -> flag and initials (always underneath).
  const wikiCache = (() => { try { return JSON.parse(localStorage.getItem("sf-wiki") || "{}"); } catch (e) { return {}; } })();
  const saveCache = () => { try { localStorage.setItem("sf-wiki", JSON.stringify(wikiCache)); } catch (e) { /* storage full or blocked */ } };
  async function wikiPhoto(title) {
    if (!title) return null;
    if (title in wikiCache) return wikiCache[title];
    try {
      const r = await fetch("https://en.wikipedia.org/api/rest_v1/page/summary/" + encodeURIComponent(title.replace(/ /g, "_")));
      const j = r.ok ? await r.json() : null;
      let src = j && j.thumbnail && j.thumbnail.source;
      if (src) src = src.replace(/\/(\d+)px-/, "/800px-");
      wikiCache[title] = src ? { src, page: j.content_urls.desktop.page } : null;
    } catch (e) { return null; }
    saveCache();
    return wikiCache[title];
  }
  function loadCover(box) {
    const img = $(".cover-photo", box), credit = $(".cover-credit", box);
    if (!img) return;
    const sources = [];
    const show = (label, sourceUrl) => {
      img.classList.add("is-loaded");
      img.classList.toggle("is-logo", img.naturalWidth < 300 || img.naturalWidth / img.naturalHeight > 4.5);
      box.classList.add("has-photo");
      if (label && credit) { credit.textContent = label; credit.href = sourceUrl || "#"; credit.hidden = false; }
    };
    const next = async () => {
      img.classList.remove("is-loaded"); box.classList.remove("has-photo");
      const s = sources.shift();
      if (!s) return;
      const found = await s();
      if (!found) return next();
      const imageSrc = found.src;
      img.onload = () => (img.naturalWidth > 40 ? show(found.label, found.page || imageSrc) : next());
      img.onerror = next;
      img.src = imageSrc;
    };
    if (img.getAttribute("src")) {                         // own or official photo from the server
      sources.push(async () => wikiPhoto(box.dataset.wiki).then((w) => w && { src: w.src, page: w.page, label: "Photo: Wikipedia" }));
      img.onerror = next;
      if (img.complete && !img.naturalWidth) next();
      else if (img.complete) show("Photo source", box.dataset.wiki ? "https://en.wikipedia.org/wiki/" + encodeURIComponent(box.dataset.wiki.replace(/ /g, "_")) : "#");
      else img.onload = () => show("Photo source", box.dataset.wiki ? "https://en.wikipedia.org/wiki/" + encodeURIComponent(box.dataset.wiki.replace(/ /g, "_")) : "#");
    } else {
      sources.push(async () => wikiPhoto(box.dataset.wiki).then((w) => w && { src: w.src, page: w.page, label: "Photo: Wikipedia" }));
      next();
    }
  }
  const covers = $$("[data-cover]");
  if ("IntersectionObserver" in window) {
    const lo = new IntersectionObserver((entries) => entries.forEach((e) => {
      if (e.isIntersecting) { lo.unobserve(e.target); loadCover(e.target); }
    }), { rootMargin: "200px" });
    covers.forEach((c) => lo.observe(c));
  } else covers.forEach(loadCover);
})();
document.addEventListener("DOMContentLoaded", () => {
  const select = document.getElementById("undergraduate_program");
  const other = document.getElementById("undergraduate_program_other");
  if (!select || !other) return;
  const syncOther = () => {
    const active = select.value === "Other";
    other.hidden = !active;
    other.disabled = !active;
    other.required = active;

  };
  select.addEventListener("change", syncOther);
  syncOther();
});

// Scroll path: the decorative line on the home page draws itself as you scroll.
document.addEventListener("DOMContentLoaded", () => {
  const path = document.getElementById("journeyPath");
  if (!path || !path.getTotalLength || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const len = path.getTotalLength();
  path.style.strokeDasharray = len + " " + len;
  const draw = () => {
    const max = document.documentElement.scrollHeight - window.innerHeight;
    const pct = max > 0 ? Math.min(1, Math.max(0, window.scrollY / max)) : 0;
    path.style.strokeDashoffset = len - len * pct;
  };
  window.addEventListener("scroll", draw, { passive: true });
  window.addEventListener("resize", draw);
  draw();
});


// Scroll progress bar, card 3D tilt + spotlight glow, and live password strength gate.
document.addEventListener("DOMContentLoaded", () => {
  const tracker = document.getElementById("scroll-tracker");
  if (tracker) {
    const updateTracker = () => {
      const max = document.documentElement.scrollHeight - window.innerHeight;
      const pct = max > 0 ? Math.min(1, Math.max(0, window.scrollY / max)) : 0;
      tracker.style.transform = `scaleX(${pct})`;
    };
    window.addEventListener("scroll", updateTracker, { passive: true });
    window.addEventListener("resize", updateTracker);
    updateTracker();
  }

  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (!reduceMotion) {
    document.querySelectorAll(".tilt-card").forEach((card) => {
      card.addEventListener("mousemove", (e) => {
        const rect = card.getBoundingClientRect();
        const x = e.clientX - rect.left;
        const y = e.clientY - rect.top;
        card.style.setProperty("--mouse-x", `${x}px`);
        card.style.setProperty("--mouse-y", `${y}px`);
        const rx = ((y - rect.height / 2) / (rect.height / 2)) * -4;
        const ry = ((x - rect.width / 2) / (rect.width / 2)) * 4;
        card.style.transform = `perspective(1000px) rotateX(${rx}deg) rotateY(${ry}deg) scale3d(1.012,1.012,1.012)`;
      });
      card.addEventListener("mouseleave", () => {
        card.style.transform = "perspective(1000px) rotateX(0deg) rotateY(0deg) scale3d(1,1,1)";
      });
    });
  }

  const pwField = document.getElementById("password");
  const pwRules = {
    pwLen: (v) => v.length >= 6,
    pwUpper: (v) => /[A-Z]/.test(v),
    pwSymbol: (v) => /[!@#$%^&*(),.?":{}|<>_\-+=\[\]\\\/~`]/.test(v),
  };
  if (pwField && document.getElementById("pwRules")) {
    const updatePwRules = () => {
      const val = pwField.value;
      Object.entries(pwRules).forEach(([id, test]) => {
        const el = document.getElementById(id);
        if (el) el.classList.toggle("pass", test(val));
      });
    };
    pwField.addEventListener("input", updatePwRules);
    updatePwRules();
  }
});
