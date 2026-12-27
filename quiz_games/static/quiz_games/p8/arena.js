// Presentation only. Server snapshots own the clock, items and rewards.
window.P8Arena = (() => {
  const $ = (id) => document.getElementById(id);
  const root = $("qa"),
    layer = $("fxP8"),
    slider = $("volumeP8");
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  const read = (key, fallback) => {
    try {
      return localStorage.getItem("p8." + key) ?? fallback;
    } catch {
      return fallback;
    }
  };
  function save(key, value) {
    try {
      localStorage.setItem("p8." + key, String(value));
    } catch {
      /* private browsing */
    }
  }
  let quiet = read("reduce", "false") === "true",
    enabled = read("audio", "false") === "true";
  slider.value = read("volume", "55");
  function motion() {
    return !quiet && !reduced.matches && !document.hidden;
  }
  function controls() {
    root.classList.toggle("still", quiet || reduced.matches);
    $("motionP8").textContent =
      quiet || reduced.matches ? "Movimiento reducido" : "Reducir movimiento";
    $("motionP8").disabled = reduced.matches;
    $("motionP8").setAttribute("aria-pressed", String(quiet || reduced.matches));
    if (!motion()) {
      layer.replaceChildren();
      $("room").classList.remove("entrance");
      for (const el of root.querySelectorAll("#play, #settlement, #settlement b, #feedback strong"))
        el.getAnimations?.().forEach((a) => a.cancel());
    }
    $("audioP8").textContent = enabled ? "Sonido activo" : "Sonido apagado";
    $("audioP8").setAttribute("aria-pressed", String(enabled));
    if (master)
      master.gain.setTargetAtTime(
        enabled && !document.hidden ? slider.valueAsNumber / 100 : 0,
        ctx.currentTime,
        0.012,
      );
  }
  const clips = new Map(),
    voices = new Set();
  let ctx, master;
  function unlock() {
    if (!enabled) return;
    try {
      if (!ctx) {
        ctx = new AudioContext();
        master = ctx.createGain();
        master.connect(ctx.createDynamicsCompressor()).connect(ctx.destination);
        controls();
        for (const name of [
          "smoke",
          "options",
          "shield",
          "clock",
          "filter",
          "overclock",
          "coins",
          "victory",
          "open",
          "right",
          "wrong",
          "applause",
        ]) {
          fetch(root.dataset.audio + name + ".mp3")
            .then((r) => r.arrayBuffer())
            .then((raw) => ctx.decodeAudioData(raw))
            .then((data) => clips.set(name, data))
            .catch(() => {}); // Local synthesis fallback.
        }
      }
      if (ctx.state === "suspended") ctx.resume().catch(() => {});
    } catch {
      enabled = false;
      controls();
      $("audioP8").disabled = true;
    }
  }
  function start(src, gain, when, seconds) {
    if (voices.size >= 14) return;
    voices.add(src);
    src.onended = () => voices.delete(src);
    src.connect(gain).connect(master);
    src.start(when);
    src.stop(when + seconds);
  }
  // Short UI cues shaped at the audio clock, independent of network timing.
  // Mix simultaneous results below the feedback cue at the end of a round.
  const mix = {
    clock: 0.47,
    shield: 0.91,
    smoke: 0.65,
    open: 0.59,
    right: 0.72,
    wrong: 0.86,
    applause: 0.52,
    victory: 0.64,
    coins: 0.8,
  };
  function cue(key, delay = 0) {
    if (!enabled || document.hidden || !master || ctx.state !== "running") return;
    const t = ctx.currentTime + delay;
    const sample = clips.get(key);
    if (sample) {
      const src = ctx.createBufferSource(),
        gain = ctx.createGain();
      src.buffer = sample;
      gain.gain.value = mix[key] ?? 0.78;
      start(src, gain, t, sample.duration);
    }
    if (key === "applause") return;
    const tones = {
      join: [460, 690, 0.16],
      open: [230, 820, 0.34],
      pick: [430, 570, 0.08],
      right: [570, 1140, 0.28],
      wrong: [245, 92, 0.29],
      tick: [790, 510, 0.065],
      urgent: [1040, 750, 0.09],
      shield: [820, 1120, 0.3],
      parry: [1640, 610, 0.27],
      options: [310, 725, 0.17],
      clock: [430, 120, 0.58],
      overclock: [200, 790, 0.27],
      filter: [1240, 450, 0.14],
      smoke: [240, 57, 0.22],
      coins: [1080, 1520, 0.14],
      finish: [640, 390, 0.26],
      victory: [410, 820, 0.45],
    };
    if (sample && !["smoke", "shield", "clock"].includes(key)) return;
    const [f, end, d] = tones[key];
    for (const ratio of [1, 1.995]) {
      const src = ctx.createOscillator(),
        gain = ctx.createGain();
      src.type = key === "wrong" ? "triangle" : "sine";
      src.frequency.setValueAtTime(f * ratio, t);
      src.frequency.exponentialRampToValueAtTime(end * ratio, t + d);
      gain.gain.setValueAtTime(0.0001, t);
      gain.gain.exponentialRampToValueAtTime(0.15 / ratio, t + 0.006);
      gain.gain.exponentialRampToValueAtTime(0.0001, t + d);
      start(src, gain, t, d + 0.01);
    }
  }
  function stop() {
    for (const v of voices) v.stop();
    voices.clear();
    layer.replaceChildren();
  }
  $("audioP8").onclick = () => {
    enabled = !enabled;
    if (enabled && !slider.valueAsNumber) slider.value = 55;
    save("volume", slider.value);
    save("audio", enabled);
    if (!enabled) stop();
    unlock();
    controls();
    cue("join");
  };
  slider.oninput = () => {
    enabled = slider.valueAsNumber > 0;
    save("volume", slider.value);
    save("audio", enabled);
    unlock();
    controls();
  };
  slider.onchange = () => cue("pick");
  $("motionP8").onclick = () => {
    quiet = !quiet;
    save("reduce", quiet);
    controls();
  };
  reduced.addEventListener("change", controls);
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) stop();
    controls();
  });
  root.addEventListener("pointerdown", unlock);
  root.addEventListener("keydown", unlock);
  controls();

  function point(el) {
    if (!el) return;
    const r = el.getBoundingClientRect();
    const x = r.left + r.width / 2,
      y = r.top + r.height / 2;
    if (!r.width || x < 0 || y < 0 || x > innerWidth || y > innerHeight) return;
    const clip = el.closest("#players");
    if (clip) {
      const box = clip.getBoundingClientRect();
      if (y < box.top || y > box.bottom) return;
    }
    return { x, y };
  }
  function sprite(pos, cls, color, frames, duration, delay = 0) {
    if (!motion() || !pos || layer.childElementCount >= 44 || !layer.animate) return;
    const dot = document.createElement("i");
    dot.className = cls;
    dot.style.cssText = "left:" + pos.x + "px;top:" + pos.y + "px;color:" + color;
    layer.append(dot);
    const anim = dot.animate(frames, {
      duration,
      delay,
      easing: "cubic-bezier(.16,.68,.3,1)",
      fill: "forwards",
    });
    anim.onfinish = anim.oncancel = () => dot.remove();
    return dot;
  }
  function impact(e, name, line) {
    const kind = e.blocked ? "shield" : name;
    const color = {
      shield: "#64ffe4",
      options: "#ed9cff",
      smoke: "#bdcbf2",
      clock: "#7ce7ff",
      overclock: "#ff7763",
      filter: "#66ffba",
    }[kind];
    const avatar = (id) => point(document.querySelector('#players [data-player="' + id + '"] img'));
    const fallback = point(line?.querySelector(".medal")) ||
      point($("clock")) || { x: innerWidth - 54, y: innerHeight * 0.7 };
    const end = avatar(e.target) || fallback;
    const from = avatar(e.actor) || { x: end.x - 100, y: end.y + 35 };
    const strike = e.target !== e.actor;
    const wait = strike ? 235 : 0;
    cue(name);
    if (e.blocked) {
      cue("parry", 0.23);
      cue("shield", 0.23);
    }
    if (!motion()) return;
    if (strike) {
      const x = from.x - end.x,
        y = from.y - end.y;
      sprite(
        end,
        "bolt",
        color,
        [
          { transform: "translate(" + x + "px," + y + "px) scale(.5)", opacity: 0 },
          {
            transform: "translate(" + (x / 2 - 45) + "px," + (y / 2 - 32) + "px) scale(1.3)",
            opacity: 1,
          },
          { transform: "scale(.8)", opacity: 1 },
        ],
        wait,
      );
    }
    const turn = kind === "clock" ? -165 : kind === "overclock" ? 220 : 35;
    sprite(
      end,
      "halo " + kind,
      color,
      [
        { transform: "scale(.25)", opacity: 0.95 },
        { transform: "scale(1.35) rotate(" + turn + "deg)", opacity: 0 },
      ],
      620,
      wait,
    );
    for (let i = 0; i < 10; i++) {
      const angle = 36 * i,
        size = 34 + (i % 3) * 16;
      const a = "rotate(" + angle + "deg) translateX(";
      const inward = kind === "filter";
      sprite(
        end,
        "ember " + kind,
        color,
        [
          { transform: a + (inward ? size : 8) + "px)", opacity: 1 },
          { transform: a + (inward ? 0 : size) + "px) scale(.35)", opacity: 0 },
        ],
        440 + i * 15,
        wait,
      );
    }
  }
  let lastSecond;
  function seconds(ms) {
    const n = Math.ceil(ms / 1000);
    if (n > 0 && n <= 5 && n < lastSecond) cue(n === 1 ? "urgent" : "tick");
    lastSecond = Math.min(lastSecond ?? n, n);
  }
  // Opening a finished room (including a pending settlement) is a silent replay.
  let history = false;
  function present(s, prior, transition, art) {
    if (!prior || transition) history = !prior && s.state === "FINISHED";
    if (transition) {
      stop();
      lastSecond = undefined;
    }
    if (!prior || document.hidden) return;
    if (s.state === "LOBBY" && s.players.length > prior.players.length) cue("join");
    if (transition && s.state === "OPEN") cue("open");
    if (s.state === "OPEN" && !transition) {
      if (s.answered && !prior.answered) cue("pick");
      const seen = new Set(prior.tactics?.map((x) => x.actor));
      (s.tactics || []).forEach((e, i) => {
        if (!seen.has(e.actor) && s.elapsed_ms - e.at_ms < 1800)
          impact(e, art[e.code], $("logP8").children[i]);
      });
    }
    const final = s.state === "FINISHED";
    if (transition && (s.state === "CLOSED" || final) && s.member)
      cue(s.my_answer?.correct ? "right" : "wrong");
    if (motion() && transition && !final && s.my_answer) {
      $("feedback")
        .querySelector("strong")
        ?.animate?.(
          [
            { transform: "translateY(7px)", opacity: 0.55 },
            { transform: "translateY(0)", opacity: 1 },
          ],
          { duration: 280 },
        );
    }
    if (final && transition) {
      const winner = s.players[0];
      cue(winner?.score > 0 && (winner.id === s.member || !s.member) ? "victory" : "finish", 0.32);
      if (winner?.score > 0 && (winner.id === s.member || !s.member)) cue("applause", 0.7);
      if (motion() && winner?.score > 0) {
        for (let i = 0; i < 32; i++) {
          const spark = document.createElement("i");
          spark.className = "spark";
          spark.style.left = ((i * 37) % 100) + "%";
          spark.style.animationDelay = 0.45 + (i % 8) * 0.075 + "s";
          spark.onanimationend = spark.onanimationcancel = () => spark.remove();
          $("podium").append(spark);
        }
      }
    }
    if (
      final &&
      !history &&
      s.settlement === "APPLIED" &&
      prior.settlement !== "APPLIED" &&
      s.hits > 0
    ) {
      cue("coins", transition ? 1.05 : 0.1);
      if (motion()) {
        for (const [i, badge] of [...$("settlement").querySelectorAll("b")].entries()) {
          badge.animate?.(
            [
              { opacity: 0, transform: "scale(.6)" },
              { opacity: 1, transform: "scale(1.13)" },
              { opacity: 1, transform: "scale(1)" },
            ],
            { duration: 420, delay: i * 150, fill: "backwards" },
          );
        }
        $("settlement").animate?.(
          [
            { opacity: 0.55, transform: "translateY(6px)" },
            { opacity: 1, transform: "none" },
          ],
          { duration: 480 },
        );
      }
    }
  }
  return { present, seconds, motion };
})();
