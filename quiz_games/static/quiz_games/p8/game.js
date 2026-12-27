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
  // Only combinations included by Django can be selected. An empty catalogue
  // disables hosting without preventing access to existing games.
  const technologies = {
    python: ["Python", "Py"],
    javascript: ["JavaScript", "JS"],
    git: ["Git", "git"],
    "html-css": ["HTML/CSS", "</>"],
    docker: ["Docker", "D"],
    sql: ["SQL", "DB"],
  };
  function radio(group, name, value, title, mark, selected) {
    const label = node(group, "label");
    const control = node(label, "input");
    control.type = "radio";
    control.name = name;
    control.value = value;
    control.checked = selected;
    const caption = node(label, "span", title);
    const badge = node(caption, "i", mark);
    badge.setAttribute("aria-hidden", "true");
    caption.prepend(badge);
    return control;
  }
  function setup() {
    const form = $("hostP8"),
      catalog = new Map();
    for (const bank of $("catalogP8").children) {
      const { tech, level } = bank.dataset;
      if (!tech || !Object.hasOwn(levels, level)) continue;
      if (!catalog.has(tech)) catalog.set(tech, new Set());
      catalog.get(tech).add(level);
    }
    const empty = !catalog.size;
    $("settingsP8").hidden = empty;
    $("noBanks").hidden = !empty;
    $("create").disabled = empty;
    const setLevels = () => {
      const group = $("levelsP8");
      const allowed = catalog.get(form.elements.technology.value);
      const old = form.elements.difficulty?.value;
      group.replaceChildren();
      for (const [level, title] of Object.entries(levels)) {
        if (allowed.has(level))
          radio(
            group,
            "difficulty",
            level,
            title,
            "",
            allowed.has(old) ? old === level : !group.children.length,
          );
      }
    };
    for (const tech of catalog.keys()) {
      const [title, mark] = Object.hasOwn(technologies, tech) ? technologies[tech] : [tech, ">"];
      const control = radio(
        $("techP8"),
        "technology",
        tech,
        title,
        mark,
        !$("techP8").children.length,
      );
      control.onchange = setLevels;
    }
    if (!empty) setLevels();
    const count = $("quantity");
    const selectCount = () => {
      for (const b of $("presets").children)
        b.setAttribute("aria-pressed", String(count.valueAsNumber === Number(b.textContent)));
    };
    count.oninput = selectCount;
    for (const b of $("presets").children)
      b.onclick = () => {
        count.value = b.textContent;
        selectCount();
      };
    selectCount();
    form.onsubmit = (event) => {
      event.preventDefault();
      if (empty) return;
      const { technology, difficulty } = form.elements;
      run({
        action: "create",
        technology: technology.value,
        difficulty: difficulty.value,
        quantity: count.valueAsNumber,
      });
    };
    const field = $("pin");
    $("enterP8").onsubmit = (event) => {
      event.preventDefault();
      run({ action: "join", pin: field.value });
    };
    $("resume").onclick = () => {
      if (field.reportValidity()) openRoom(field.value);
    };
    field.onpaste = (event) => {
      const value = event.clipboardData?.getData("text").replace(/[\s-]/g, "");
      if (/^[0-9]{6}$/.test(value)) {
        event.preventDefault();
        field.value = value;
      }
    };
    // Hosted and joined rooms may refer to the same PIN.
    const seen = new Set(),
      list = $("matchesP8");
    const past = [];
    for (const b of list.querySelectorAll("[data-pin]")) {
      const { pin, state } = b.dataset;
      if (seen.has(pin)) {
        b.remove();
        continue;
      }
      seen.add(pin);
      const tech = b.firstElementChild;
      tech.textContent = technologies[tech.textContent]?.[0] || tech.textContent;
      const ended = state === "CANCELLED" || state === "FINISHED";
      if (ended) past.push(b);
      else b.classList.add("ongoing");
      b.prepend(node(b, "span", labels[state] || state, "matchState"));
      b.onclick = () => openRoom(pin);
    }
    list.append(...past);
  }

  function showPodium(s) {
    const podium = $("podium");
    const winner = s.players[0]?.score > 0;
    podium.classList.toggle("unranked", !winner);
    for (const [index, p] of s.players.slice(0, 3).entries()) {
      const step = node(podium, "div", "", "place" + index);
      const image = node(step, "div", "", "finalist");
      icon(image, p.avatar?.image_url);
      if (!index && winner) {
        const crown = node(image, "span", "♛", "topCrown");
        crown.setAttribute("aria-hidden", "true");
      }
      const tier = node(step, "div", "", "plinth");
      node(tier, "b", index + 1 + "º");
      const name = node(tier, "strong", p.name);
      name.title = p.name;
      node(tier, "span", p.score + " pts");
    }
  }
  function showResults(s) {
    if (s.hits === undefined) return;
    const strip = $("settlement");
    const me = s.players.findIndex((p) => p.id === s.member);
    const summary = node(strip, "div", "", "personal");
    node(summary, "small", "Tu resultado");
    if (me >= 0)
      node(
        summary,
        "strong",
        me + 1 + "º de " + s.players.length + " · " + s.players[me].score + " pts",
      );
    node(summary, "span", s.hits + " / " + s.total + " aciertos");
    const paid = s.settlement === "APPLIED";
    const rewards = node(strip, "div", "", "prizes");
    node(rewards, "span", paid ? "Recompensa acreditada" : labels[s.settlement] || s.settlement);
    if (paid) {
      node(rewards, "b", "+" + s.xp + " XP", "xp");
      node(rewards, "b", "+" + s.dc + " DC", "dc");
    }
    const st = s.stats;
    if (!st) return;
    const list = $("statsP8");
    for (const [label, value] of [
      ["Precisión", st.answered ? Math.round((100 * s.hits) / st.answered) + " %" : "—"],
      ["Mejor racha", st.best_streak],
      ["Sin responder", s.total - st.answered],
      ["Objetos usados", st.used],
      ["Ataques recibidos", st.received],
      ["Bloqueos", st.blocked],
    ]) {
      const slot = node(list, "div");
      node(slot, "strong", value);
      node(slot, "span", label);
    }
  }
  function review(open) {
    $("roundP8").hidden = !open;
    $("reviewP8").setAttribute("aria-expanded", String(open));
    $("reviewP8").textContent = open
      ? "Ocultar última pregunta"
      : $("reviewP8").dataset.label || "Ver última pregunta";
  }
  $("reviewP8").onclick = () => review($("roundP8").hidden);
  let choice = null,
    syncAt = 0;
  // An unavailable optional presentation bundle must not break answering.
  const arena = window.P8Arena || { motion: () => false, present() {}, seconds() {} };
  if (!window.P8Arena) document.querySelector("#qa .preferences").hidden = true;
  const scenes = { medieval: "edad_media", data_ia: "datos_IA", ciber: "ciberseguridad" };
  const variants = JSON.parse($("artP8").textContent);
  function itemIcon(parent, code) {
    const frame = node(parent, "span", "", "medal " + art[code]);
    icon(frame, variants[code] || $("qa").dataset.art + art[code] + ".png");
    parent.prepend(frame);
  }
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
      shop_option_inflator: "Añade " + v + (v === 1 ? " opción falsa" : " opciones falsas"),
      shop_overclock: "Reloj rival ×" + v + " durante 5 s",
      shop_slow_time: "Tu reloj ×" + v + " durante 5 s",
      shop_firewall_shield: "Bloquea un humo o inflador hasta N" + v,
      shop_noise_filter: "Elimina hasta " + v + (v === 1 ? " opción falsa" : " opciones falsas"),
    }[c];
  }
  function gear(parent, c, l, count, fn, reason) {
    const b = button(parent, "", fn);
    b.disabled = !!reason;
    b.className = "power " + (attack.has(c) ? "strike" : "guard");
    itemIcon(b, c);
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
      const link = node(panel, "a", "Abrir tienda");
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
    const cancel = button(box, "Cancelar", () => {
      choice = null;
      tactics(current);
      panel.querySelector("button:enabled")?.focus();
    });
    cancel.className = "quiet";
    cancel.dataset.key = "cancelPick";
    box.onkeydown = (e) => {
      if (e.key === "Escape") cancel.click();
    };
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
    arena.seconds(ms);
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
      actionFocus = $("actions").contains(focus),
      focusId = focus?.id;
    const focusKey = focus?.dataset?.key;
    const open = s.state === "OPEN",
      final = s.state === "FINISHED",
      lobby = s.state === "LOBBY";
    $("room").dataset.phase = s.state;
    if (transition) {
      $("rounds").replaceChildren();
      if (!lobby && !final && s.state !== "CANCELLED") {
        for (let i = 1; i <= s.total; i++)
          node($("rounds"), "i", "", i < s.round ? "done" : i === s.round ? "now" : "");
      }

      choice = null;
      $("notice").textContent = "";
      $("play")
        .getAnimations()
        .forEach((a) => a.cancel());
      if (prior && arena.motion())
        $("play").animate(
          [
            { transform: "translateY(7px)", opacity: 0.75 },
            { transform: "none", opacity: 1 },
          ],
          { duration: 240 },
        );
    }
    if (transition) {
      $("invite").replaceChildren();
      if (lobby) {
        node($("invite"), "small", "PIN DE ACCESO");
        node($("invite"), "strong", pin);
        const copy = button($("invite"), "Copiar PIN", async () => {
          try {
            await navigator.clipboard.writeText(s.pin);
            copy.textContent = "PIN copiado";
          } catch {
            copy.textContent = "PIN · " + s.pin;
          }
        });
        copy.className = "quiet";
      }
    }
    $("meta").textContent =
      (lobby ? s.total + " preguntas · " : "PIN " + pin + "  /  ") +
      s.technology +
      " · " +
      levels[s.difficulty] +
      (s.reviewed ? "" : " · Sin revisión");
    $("heading").textContent = lobby
      ? "Sala de espera"
      : final
        ? !s.players[0]?.score
          ? "Partida sin puntos"
          : s.member === s.players[0].id
            ? "¡Victoria!"
            : "Podio final"
        : labels[s.state] + " · " + s.round + " / " + s.total;
    if (final && s.players[0]?.score > 0 && s.players[0].score === s.players[1]?.score)
      $("meta").textContent += " · Desempate por aciertos y orden de entrada";
    $("statement").textContent = s.statement || "";
    $("code").textContent = s.code || "";
    $("play").dataset.mode = "normal";
    $("clock").textContent = "";
    $("bar").parentElement.hidden = !s.live || s.answered;
    for (const id of [
      "actions",
      "options",
      "effects",
      "logP8",
      "statsP8",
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
    $("ranking").textContent = final
      ? "Clasificación"
      : lobby
        ? "En la arena · " + s.players.length + " / 30"
        : "Participantes · " + s.players.length;
    const lineup = $("players");
    const podium = $("podium");
    if (transition) {
      podium.replaceChildren();
      $("recapP8").hidden = !final;
      delete $("reviewP8").dataset.label;
      if (final) {
        showPodium(s);
        if (s.member) {
          const outcome = s.my_answer?.correct
            ? "Acierto"
            : s.my_answer
              ? "Error"
              : "Sin respuesta";
          $("reviewP8").dataset.label = "Última pregunta · " + outcome + " ▾";
        }
      }
      review(!final);
    }
    if (
      transition ||
      prior.member !== s.member ||
      JSON.stringify(s.players) !== JSON.stringify(prior.players)
    ) {
      const scroll = transition ? 0 : lineup.scrollTop;
      lineup.replaceChildren();
      if (lobby && !s.players.length)
        node(lineup, "li", "Comparte el PIN para reunir al grupo.", "emptyCrew");
      s.players.forEach((p, i) => {
        const li = node(lineup, "li", "", s.member === p.id ? "me" : "");
        li.dataset.player = p.id;
        if (!open && !lobby) node(li, "b", "#" + (i + 1));
        const av = node(li, "div", "", "portrait");
        if (lobby) {
          const key = p.avatar?.outfit_code?.replace(/^outfit_/, "") || "prehistoria";
          if (
            /^(prehistoria|grecia|roma|medieval|renacimiento|revolucion_industrial|siglo_xx|ciber|data_ia|sistemas|developer|gamer)$/.test(
              key,
            )
          )
            li.style.setProperty(
              "--scene",
              'url("' + $("qa").dataset.scenes + (scenes[key] || key) + '.webp")',
            );
        }
        icon(av, p.avatar?.image_url);
        const identity = node(li, "div", "", "identity");
        node(identity, "span", p.name + (s.member === p.id ? " (tú)" : ""));
        const c = p.card || {};
        if (lobby && c.host) node(li, "b", "Anfitrión", "captain");
        if (c.level)
          node(identity, "div", "Nv. " + c.level + (c.era ? " · " + c.era : ""), "level");
        if (lobby) node(identity, "div", c.branch || "Sin especialización", "branch");
        if (p.score !== null && !lobby) node(li, "strong", p.score + " pts");
      });
      lineup.scrollTop = scroll;
    }
    if (final) showResults(s);
    $("feedback").dataset.result = s.my_answer ? (s.my_answer.correct ? "right" : "wrong") : "";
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
        itemIcon(chip, k);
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
      itemIcon(line, e.blocked ? "shop_firewall_shield" : e.code);
    }
    if (transition) $("room").classList.toggle("entrance", !!prior && final && arena.motion());
    arena.present(s, prior, transition, art);
    tactics(s);
    clock();
    if (transition && (!prior || open || final)) {
      $("play").scrollIntoView({ block: "start" });
      $("heading").focus({ preventScroll: true });
    }
    if (!transition && focusKey)
      Array.from($("qa").querySelectorAll("[data-key]"))
        .find((b) => b.dataset.key === focusKey)
        ?.focus({ preventScroll: true });
    if (!transition && actionFocus)
      Array.from($("actions").children)
        .find((b) => b.textContent === focus.textContent)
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
  setup();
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
