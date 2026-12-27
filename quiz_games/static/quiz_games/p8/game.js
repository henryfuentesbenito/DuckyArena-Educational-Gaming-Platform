(() => {
  const $ = (id) => document.getElementById(id),
    csrf = $("qa").querySelector("[name=csrfmiddlewaretoken]").value;
  const labels = {
    LOBBY: "Sala de espera",
    OPEN: "En juego",
    CLOSED: "Ronda cerrada",
    FINISHED: "Finalizada",
    CANCELLED: "Cancelada",
    PENDING: "Liquidación pendiente",
    QUEUED: "Crédito en cola",
    APPLIED: "Aplicada",
    NO_REWARD: "Sin premios",
    REVIEW: "En revisión",
  };
  const items = {
    shop_noise_filter: "Filtro",
    shop_slow_time: "Tiempo lento",
    shop_firewall_shield: "Escudo",
    shop_smoke_screen: "Humo",
    shop_option_inflator: "Inflador",
    shop_overclock: "Aceleración",
  };
  const errors = {
    TARGET_INVALID: "Elige otro rival.",
    EFFECT_ACTIVE: "El efecto ya está activo. Conservas la carga.",
    ALREADY_ACTIVATED: "Ya usaste tu objeto de esta ronda.",
    ROUND_INVALID: "Esta ronda ha terminado.",
    STALE_REVISION: "La sala ha cambiado. Revisa la ronda.",
    LIMIT_UNAVAILABLE: "Servicio temporalmente no disponible. Vuelve a intentarlo.",
    ACTIVE_PARTICIPATION: "Ya estás en otra partida. Recupérala desde el historial.",
    NOT_FOUND: "Sala no encontrada.",
    ROOM_FULL: "Sala completa.",
    DEADLINE: "Se acabó el tiempo.",
    PLAYER_CLOSED: "Ese jugador ya terminó.",
    PROVIDER_UNAVAILABLE: "Categoría no disponible.",
    INVALID_COMMAND: "Acción no disponible. Comprueba el nivel y las ranuras.",
    START_INVALID: "Faltan jugadores o la sala ha caducado.",
    RATE_LIMIT: "Demasiados intentos. Espera un momento.",
  };
  let pin = "",
    ws,
    busy = false,
    reading = false,
    serial = 0,
    stamp = "",
    lastTick = 0,
    current;
  function terminal(s) {
    return (
      s?.state === "CANCELLED" ||
      (s?.state === "FINISHED" && (!s.member || ["APPLIED", "NO_REWARD"].includes(s.settlement)))
    );
  }
  async function send(payload) {
    const response = await fetch($("qa").dataset.command, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRFToken": csrf },
      body: JSON.stringify(payload),
      signal: AbortSignal.timeout(8000),
    });
    const data = await response.json();
    if (!response.ok) throw Error(errors[data.error] || data.error || "Sesión no disponible");
    return data;
  }
  function button(parent, label, fn) {
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = label;
    b.onclick = fn;
    parent.append(b);
    return b;
  }
  async function run(d) {
    if (busy) return;
    busy = true;
    d.request_id = crypto.randomUUID();
    $("notice").textContent = "";
    $("qa").setAttribute("aria-busy", "true");
    try {
      let data;
      try {
        data = await send(d);
      } catch (err) {
        if (err.name !== "TimeoutError" && err.name !== "TypeError") throw err;
        data = await send(d);
      }
      if (d.action === "leave") {
        location.reload();
        return;
      }
      if (data.pin !== pin) openRoom(data.pin);
      if (d.action === "activate") {
        choice = null;
        stamp = "";
        sound(data.blocked ? 190 : 720);
      }
    } catch (err) {
      $("notice").textContent = err.message;
    } finally {
      busy = false;
      $("qa").removeAttribute("aria-busy");
      refresh();
    }
  }

  const art = {
    shop_smoke_screen: "smoke",
    shop_option_inflator: "options",
    shop_overclock: "overclock",
    shop_slow_time: "clock",
    shop_firewall_shield: "shield",
    shop_noise_filter: "filter",
  };
  const attack = new Set(["shop_smoke_screen", "shop_option_inflator", "shop_overclock"]);
  const levels = { easy: "Fácil", medium: "Media", hard: "Difícil" };
  for (const opt of $("category").options) {
    const [tech, diff] = opt.value.split(":");
    if (diff) opt.textContent = tech + " · " + levels[diff];
  }
  for (const b of document.querySelectorAll("#qa [data-pin]")) {
    b.textContent = b.textContent.replace(/LOBBY|OPEN|CLOSED|FINISHED|CANCELLED/g, (x) => labels[x]);
  }
  let choice = null,
    syncAt = 0,
    audio,
    enabled = false;
  function sound(hz) {
    if (!audio || !enabled) return;
    const osc = audio.createOscillator(),
      gain = audio.createGain(),
      now = audio.currentTime;
    osc.frequency.value = hz;
    gain.gain.value = 0.055;
    gain.gain.exponentialRampToValueAtTime(0.0001, now + 0.22);
    osc.connect(gain).connect(audio.destination);
    osc.start();
    osc.stop(now + 0.23);
  }
  $("audioP8").onclick = () => {
    if (!window.AudioContext) return;
    audio ??= new AudioContext();
    audio.resume();
    enabled = !enabled;
    $("audioP8").setAttribute("aria-pressed", String(enabled));
    $("audioP8").textContent = enabled ? "Sonido activo" : "Sonido apagado";
    sound(600);
  };
  function node(parent, tag, text = "", cls = "") {
    const n = document.createElement(tag);
    n.textContent = text;
    n.className = cls;
    parent.append(n);
    return n;
  }
  function icon(parent, url) {
    if (!url) return;
    const img = document.createElement("img");
    img.alt = "";
    img.src = url;
    parent.prepend(img);
  }
  function power(c, l) {
    const v = current.rules[c][l - 1];
    return {
      shop_smoke_screen: "Oculta las opciones durante " + v + " s",
      shop_option_inflator: "Añade " + v + " opciones falsas",
      shop_overclock: "Reloj rival ×" + v + " durante 5 s",
      shop_slow_time: "Tu reloj ×" + v + " durante 5 s",
      shop_firewall_shield: "Bloquea un humo o inflador hasta N" + v,
      shop_noise_filter: "Elimina hasta " + v + " opciones falsas",
    }[c];
  }
  function gear(parent, c, l, count, fn, reason) {
    const b = button(parent, "", fn);
    b.disabled = !!reason;
    b.className = "power " + (attack.has(c) ? "strike" : "guard");
    icon(b, $("qa").dataset.art + art[c] + ".png");
    const text = node(b, "span");
    node(text, "small", (attack.has(c) ? "ATAQUE" : "DEFENSA") + " · ×" + count);
    node(text, "strong", items[c] + " N" + l);
    node(text, "span", power(c, l));
    if (reason) node(text, "b", reason);
    return b;
  }
  function tactics(s) {
    const panel = $("tactical");
    panel.replaceChildren();
    if (s.inventory) {
      node(panel, "h3", "Tu equipamiento");
      const grid = node(panel, "div", "", "tiles");
      for (const r of s.inventory) {
        const c = r.item__code,
          l = r.item_level__level;
        const equipped = s.equipment.some(([k, v]) => k === c && v === l);
        const b = gear(
          grid,
          c,
          l,
          r.quantity,
          () => run({ action: "equip", pin, inventory_id: r.pk }),
          equipped ? "✓ Equipado" : "",
        );
        if (!equipped) node(b.lastChild, "b", "Equipar");
      }
      const link = node(panel, "a", "Ir a la tienda ↗");
      link.href = "/shop/";
      link.target = "_blank";
      link.rel = "noopener";
      return;
    }
    if (s.state !== "OPEN" || !s.equipment?.length) return;
    const rivals = s.players.filter((p) => p.id !== s.member);
    const used = s.tactics.find((e) => e.actor === s.member);
    const locked = s.activated || s.answered || !s.remaining_ms;
    if (locked) choice = null;
    node(
      panel,
      "h3",
      s.activated
        ? "Objeto usado · próximo turno en la siguiente ronda"
        : "Tácticas · un uso por ronda",
    );
    const grid = node(panel, "div", "", "tiles");
    s.equipment.forEach(([code, level], i) => {
      const valid = s.available.some(([k, l]) => k === code && l === level);
      const reason =
        used?.code === code
          ? "✓ Usado"
          : !s.charges[i]
            ? "Sin cargas"
            : locked
              ? "Turno cerrado"
              : !valid
                ? "No disponible"
                : attack.has(code) && !rivals.length
                  ? "Sin rivales"
                  : "";
      if (reason && choice?.code === code) choice = null;
      const b = gear(
        grid,
        code,
        level,
        s.charges[i],
        () => {
          choice = { code, level, target: attack.has(code) ? null : s.member };
          tactics(current);
          $("pick").focus();
        },
        reason,
      );
      b.dataset.key = code;
      b.setAttribute("aria-pressed", String(choice?.code === code));
    });
    if (!choice) return;
    const { code, level, target } = choice;
    const box = node(panel, "div", "", "pick");
    box.id = "pick";
    box.tabIndex = -1;
    if (attack.has(code)) {
      node(box, "strong", "Elige a quién atacar con " + items[code]);
      const list = node(box, "div", "", "rivals");
      for (const p of rivals) {
        const b = button(list, p.name, () => {
          choice.target = p.id;
          tactics(current);
          $("confirmP8").focus();
        });
        b.dataset.key = "rival" + p.id;
        icon(b, p.avatar?.image_url);
        b.setAttribute("aria-pressed", String(p.id === target));
      }
    }
    if (target) {
      const who =
        target === s.member ? "en ti" : "contra " + s.players.find((p) => p.id === target).name;
      const b = button(box, "Usar " + items[code] + " " + who + " · 1 carga", () =>
        run({ action: "activate", pin, round_id: s.round_id, code, level, target }),
      );
      b.id = "confirmP8";
    }
    button(box, "Cancelar", () => {
      choice = null;
      tactics(current);
      panel.querySelector("button:enabled")?.focus();
    }).className = "quiet";
  }
  // Integrate each interval separately when simultaneous modifiers expire.
  function projected(s, dt) {
    const active = [s.live.shop_overclock, s.live.shop_slow_time].filter(Boolean);
    let left = s.remaining_ms,
      prev = s.elapsed_ms;
    const end = prev + dt;
    const cuts = active
      .map((v) => v.until)
      .filter((t) => t > prev && t < end)
      .sort((a, b) => a - b);
    for (const t of [...cuts, end]) {
      const rate = active.reduce((r, v) => (prev < v.until ? r * v.value : r), 1);
      left -= (t - prev) * Math.min(1.6, Math.max(0.5, rate));
      prev = t;
    }
    return end >= 60000 ? 0 : Math.max(0, left);
  }
  function clock() {
    const s = current;
    if (!s?.live || s.answered) return;
    const dt = performance.now() - syncAt,
      ms = projected(s, dt);
    const active = (k) => s.live[k]?.until > s.elapsed_ms + dt;
    const mode =
      active("shop_slow_time") && active("shop_overclock")
        ? "both"
        : active("shop_slow_time")
          ? "slow"
          : active("shop_overclock")
            ? "fast"
            : ms <= 5000
              ? "urgent"
              : "normal";
    $("play").dataset.mode = mode;
    $("bar").style.transform = "scaleX(" + ms / 30000 + ")";
    $("clock").textContent = (ms / 1000).toFixed(1) + " s";
    $("options").classList.toggle("smoke", active("shop_smoke_screen"));
    for (const el of $("effects").children) {
      const k = el.dataset.code;
      el.hidden = !active(k) || !ms;
      if (!el.hidden && el.lastChild.tagName === "B")
        el.lastChild.textContent =
          " " + ((s.live[k].until - s.elapsed_ms - dt) / 1000).toFixed(1) + " s";
    }
  }
  setInterval(clock, 60);
  function render(s) {
    if (
      s.pin !== pin ||
      (current &&
        (s.revision < current.revision ||
          (s.revision === current.revision && s.server_now < current.server_now)))
    )
      return;
    const transition = current?.state !== s.state || current?.round !== s.round;
    const prior = current;
    current = s;
    syncAt = performance.now();
    $("setup").hidden = true;
    $("room").hidden = false;
    if (terminal(s)) {
      $("network").textContent = labels[s.state] + " · " + pin;
      if (ws?.readyState === 1) ws.close();
    }
    const next = JSON.stringify({
      ...s,
      server_now: null,
      elapsed_ms: null,
      remaining_ms: s.remaining_ms > 0,
    });
    if (stamp === next) {
      clock();
      return;
    }
    stamp = next;
    const focus = document.activeElement,
      focusId = focus?.id;
    const focusKey = focus?.dataset?.key;
    const open = s.state === "OPEN",
      final = s.state === "FINISHED",
      lobby = s.state === "LOBBY";
    if (transition) {
      $("rounds").replaceChildren();
      if (!lobby && s.state !== "CANCELLED") {
        for (let i = 1; i <= s.total; i++)
          node($("rounds"), "i", "", i < s.round || final ? "done" : i === s.round ? "now" : "");
      }
      if (prior && prior.round !== s.round) $("play").scrollIntoView({ block: "nearest" });
      choice = null;
      $("notice").textContent = "";
      $("play")
        .getAnimations()
        .forEach((a) => a.cancel());
      if (!matchMedia("(prefers-reduced-motion: reduce)").matches)
        $("play").animate(
          [
            { transform: "translateY(7px)", opacity: 0.75 },
            { transform: "none", opacity: 1 },
          ],
          { duration: 240 },
        );
      sound(s.state === "FINISHED" ? 880 : 510);
    }
    $("meta").textContent =
      "PIN " +
      pin +
      "  /  " +
      s.technology +
      " · " +
      levels[s.difficulty] +
      (s.reviewed ? "" : " · Sin revisión");
    $("heading").textContent = lobby
      ? "Sala de espera"
      : final
        ? "Podio final"
        : labels[s.state] + " · " + s.round + " / " + s.total;
    $("statement").textContent =
      s.statement || (lobby ? "Comparte el PIN " + pin + " para invitar a tu grupo." : "");
    $("code").textContent = s.code || "";
    $("play").dataset.mode = "normal";
    $("clock").textContent = "";
    $("bar").parentElement.hidden = !s.live || s.answered;
    for (const id of [
      "actions",
      "options",
      "players",
      "effects",
      "logP8",
      "podium",
      "feedback",
      "settlement",
    ])
      $(id).replaceChildren();
    $("options").classList.remove("smoke");
    const cmd = (action) => run({ action, pin, revision: s.revision });
    if (s.host && lobby) {
      if (!s.member) button($("actions"), "Participar también", () => cmd("join"));
      if (s.players.length) button($("actions"), "Iniciar partida", () => cmd("start"));
    }
    if (s.member && lobby)
      button($("actions"), "Salir de la sala", () => cmd("leave")).className = "quiet";
    if (s.host && s.state === "CLOSED")
      button($("actions"), "Siguiente pregunta →", () => cmd("advance"));
    if (s.host && ["LOBBY", "OPEN", "CLOSED"].includes(s.state))
      button($("actions"), "Cancelar partida", () => {
        if (confirm("¿Cancelar sin premios ni devolución de consumos?")) cmd("cancel");
      }).className = "quiet";
    $("ranking").textContent = final ? "Clasificación" : "Participantes · " + s.players.length;
    s.players.forEach((p, i) => {
      const li = node($("players"), "li", "", s.member === p.id ? "me" : "");
      if (!open && !lobby) node(li, "b", "#" + (i + 1));
      const av = node(li, "div");
      icon(av, p.avatar?.image_url);
      node(li, "span", p.name + (s.member === p.id ? " (tú)" : ""));
      if (p.score !== null && !lobby) node(li, "strong", p.score + " pts");
      if (final && i < 3) {
        const step = node($("podium"), "div", "", "place" + i);
        if (!i) node(step, "span", "♛", "topCrown");
        icon(step, p.avatar?.image_url);
        node(step, "strong", p.name);
        node(step, "b", i + 1 + "º · " + p.score + " pts");
      }
    });
    if (s.hits !== undefined) {
      node(
        $("settlement"),
        "strong",
        s.hits + " / " + s.total + " aciertos · " + s.xp + " XP · " + s.dc + " DC",
      );
      node($("settlement"), "span", " Recompensa · " + labels[s.settlement]);
    }
    if (s.correct_text) {
      if (s.member)
        node(
          $("feedback"),
          "strong",
          s.my_answer?.correct
            ? "¡Acierto! +" + s.my_answer.points + " puntos"
            : s.my_answer
              ? "Respuesta incorrecta"
              : "Sin respuesta",
        );
      node($("feedback"), "div", "Solución · " + s.correct_text + " — " + s.explanation);
    } else if (s.answered || s.remaining_ms === 0)
      $("feedback").textContent = s.answered
        ? "✓ Respuesta registrada. Esperando al resto."
        : "Tiempo agotado.";
    if (s.live && !s.answered && s.remaining_ms > 0) {
      for (const k of s.effects) {
        const v = s.live[k];
        const timed = ["shop_slow_time", "shop_overclock", "shop_smoke_screen"].includes(k);
        const chip = node(
          $("effects"),
          "span",
          items[k] + (timed && k !== "shop_smoke_screen" ? " ×" + v.value : ""),
          art[k],
        );
        chip.dataset.code = k;
        icon(chip, $("qa").dataset.art + art[k] + ".png");
        if (timed) node(chip, "b");
      }
      s.options.forEach((o, i) => {
        const b = button($("options"), "", () =>
          run({ action: "answer", pin, round_id: s.round_id, option: o.id }),
        );
        b.dataset.key = "option" + o.id;
        node(b, "b", String.fromCharCode(65 + i));
        node(b, "span", o.text);
      });
    }
    for (const e of s.tactics || []) {
      const name = (id) => s.players.find((p) => p.id === id)?.name || "Jugador";
      const msg =
        e.actor === s.member
          ? e.target === s.member
            ? "Activaste " + items[e.code]
            : "Lanzaste " + items[e.code] + " contra " + name(e.target)
          : name(e.actor) + " te lanzó " + items[e.code];
      const line = node(
        $("logP8"),
        "div",
        msg + (e.blocked ? " · Bloqueado por el escudo" : " · Aplicado"),
        e.blocked ? "parry" : "hit",
      );
      icon(line, $("qa").dataset.art + art[e.blocked ? "shop_firewall_shield" : e.code] + ".png");
    }
    if (final && transition && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
      for (let i = 0; i < 32; i++) {
        const spark = node($("podium"), "i", "", "spark");
        spark.style.left = ((i * 37) % 100) + "%";
        spark.style.animationDelay = (i % 8) * 0.08 + "s";
        spark.onanimationend = () => spark.remove();
      }
    }
    if (!transition && s.tactics?.length > prior?.tactics?.length) sound(340);
    tactics(s);
    clock();
    if (!transition && focusKey)
      Array.from($("qa").querySelectorAll("[data-key]"))
        .find((b) => b.dataset.key === focusKey)
        ?.focus({ preventScroll: true });
    if (!transition && ["pick", "confirmP8"].includes(focusId))
      $(focusId)?.focus({ preventScroll: true });
  }
  function connect() {
    const id = serial,
      sock = new WebSocket(
        (location.protocol === "https:" ? "wss://" : "ws://") +
          location.host +
          "/ws/quiz/p8/" +
          pin +
          "/",
      );
    ws = sock;
    sock.onmessage = (event) => {
      if (id !== serial) return;
      const m = JSON.parse(event.data);
      if (m.type === "state_snapshot") render(m.data);
    };
    sock.onopen = () => {
      if (id === serial) {
        if (terminal(current)) {
          sock.close();
          return;
        }
        $("network").textContent = "En directo · " + pin;
      }
    };
    sock.onclose = () => {
      if (id !== serial || terminal(current)) return;
      $("network").textContent = "Reconectando · actualización por HTTP";
      setTimeout(() => {
        if (id === serial && !terminal(current)) connect();
      }, 5000);
    };
  }
  function openRoom(value) {
    if (!/^[0-9]{6}$/.test(value)) {
      $("notice").textContent = "Introduce seis cifras.";
      return;
    }
    serial++;
    ws?.close();
    current = null;
    stamp = "";
    lastTick = 0;
    pin = value;
    reading = false;
    $("notice").textContent = "";
    refresh();
    connect();
  }
  async function refresh() {
    if (!pin || reading || terminal(current)) return;
    const id = serial;
    reading = true;
    try {
      const response = await fetch($("qa").dataset.home + "state/" + pin + "/", {
        cache: "no-store",
        signal: AbortSignal.timeout(6000),
      });
      if (id !== serial) return;
      if (!response.ok) throw Error("Sala no accesible");
      const data = await response.json();
      if (id !== serial) return;
      render(data);
      if (
        !busy &&
        data.state === "OPEN" &&
        Date.now() - lastTick > 2000 &&
        (data.host || data.remaining_ms === 0)
      ) {
        lastTick = Date.now();
        await send({ action: "tick", pin });
      }
    } catch (err) {
      if (id === serial) $("notice").textContent = err.message;
    } finally {
      if (id === serial) reading = false;
    }
  }
  $("create").onclick = () => {
    const [technology, difficulty] = $("category").value.split(":");
    run({ action: "create", technology, difficulty, quantity: Number($("quantity").value) });
  };
  $("join").onclick = () => run({ action: "join", pin: $("pin").value });
  $("resume").onclick = () => openRoom($("pin").value);
  document.querySelectorAll("[data-pin]").forEach((b) => (b.onclick = () => openRoom(b.dataset.pin)));
  setInterval(() => {
    if (
      !terminal(current) &&
      (current?.state === "OPEN" ||
        ws?.readyState !== 1 ||
        current?.settlement === "PENDING" ||
        current?.settlement === "QUEUED")
    )
      refresh();
  }, 1000);
  setInterval(refresh, 10000);
})();
