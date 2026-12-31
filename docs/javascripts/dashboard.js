// The Dashboard's lesson browser. Reads dashboard.json (made by scripts/dashboard.py) and draws
// the phase buttons, the week list and the lesson card. No libraries, no build step.
(() => {
  const root = document.getElementById("db-root");
  if (!root || root.dataset.ready) return;
  root.dataset.ready = "yes";

  const plan = document.getElementById("db-plan");
  const narrow = matchMedia("(max-width: 860px)");
  let data, days, phase, picked;

  // el("p", { class: "x" }, "text", childNode): build an element. Text is always added as text, never as HTML.
  function el(tag, props = {}, ...children) {
    const node = document.createElement(tag);
    for (const [key, value] of Object.entries(props)) {
      if (value === undefined || value === false) continue;
      if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
      else node.setAttribute(key, value === true ? "" : value);
    }
    node.append(...children.flat().filter((c) => c !== undefined && c !== null && c !== false));
    return node;
  }

  const link = (url, text, props = {}) =>
    /^(https?:\/\/|\.\.\/)/.test(url || "") ? el("a", { href: url, ...props }, text) : text;

  // The three bits of Markdown the plan uses inside a sentence: `code`, **bold** and [links](url).
  function rich(text) {
    return String(text).split(/(`[^`]+`|\*\*[^*]+\*\*|\[[^\]]+\]\([^)]+\))/).map((part) => {
      if (/^`.+`$/.test(part)) return el("code", {}, part.slice(1, -1));
      if (/^\*\*.+\*\*$/.test(part)) return el("strong", {}, part.slice(2, -2));
      const m = part.match(/^\[([^\]]+)\]\(([^)]+)\)$/);
      return m ? link(m[2], m[1]) : part;
    });
  }

  const today = () => new Date().toLocaleDateString("en-CA"); // 2027-01-11, in the reader's own time zone

  function copyBox(title, text) {
    const button = el("button", { type: "button", class: "db-copy", onclick: copy }, "Copy");
    async function copy() {
      try {
        await navigator.clipboard.writeText(text);
        button.textContent = "Copied";
      } catch {
        button.textContent = "Select and copy";
      }
      setTimeout(() => (button.textContent = "Copy"), 2000);
    }
    return el("div", { class: "db-box" }, el("div", { class: "db-box-head" }, el("b", {}, title), button), el("pre", {}, text));
  }

  // The line to paste into data/progress.yaml, ready to go.
  function logBox(section, line) {
    return el("details", { class: "db-log" },
      el("summary", {}, "Log it when it's done"),
      copyBox(`Goes under ${section}:`, line),
      el("p", { class: "db-note" }, "Paste it into ", el("code", {}, "data/progress.yaml"), `, under ${section}: (the first time, delete the {} there). `,
        data.edit ? link(data.edit, "Open the file on GitHub") : ""));
  }

  const pill = (text, kind = "") => el("span", { class: `db-pill ${kind}` }, text);

  function lessonCard(d) {
    return [
      el("p", { class: "db-crumb" }, `${d.phase.name} · Week ${d.week.n} · ${d.week.title}`),
      el("div", { class: "db-title" }, el("span", { class: "db-big" }, String(d.n)), el("h3", {}, d.title)),
      el("div", { class: "db-pills" }, pill(d.when, d.status === "done" ? "ok" : ""), d.status === "doing" && pill("In progress"),
        d.project && pill("Project"), d.noAI && pill("No AI until it works"), d.practice && pill("From memory")),
      d.core && el("p", {}, rich(d.core)),
      el("div", { class: "db-lab" }, el("b", {}, "Do it"), el("p", {}, rich(d.lab))),
      d.secure && el("p", {}, el("b", {}, "Security step: "), d.secure.title, el("span", { class: "db-muted" }, ` · ${d.secure.time}`)),
      d.reading && el("p", {}, el("b", {}, "Read: "), d.reading.flatMap((r, i) => [i ? " · " : "", link(r.url, r.title)])),
      (d.note || d.link) && el("div", { class: "db-lab" }, el("b", {}, "My notes"), d.note && el("p", {}, d.note), d.link && el("p", {}, link(d.link, "See the work"))),
      el("p", {}, link(`${d.week.url}#day-${d.n}`, "Open the full lesson", { class: "md-button md-button--primary" })),
      copyBox("Prompt for Claude", d.prompt),
      d.status !== "done" && logBox("days", `  ${d.id}: { status: done, date: ${today()}, link: "", note: "" }`),
    ];
  }

  function checkpointCard(w) {
    const c = w.checkpoint;
    return [
      el("p", { class: "db-crumb" }, `${w.phase.name} · Week ${w.n}`),
      el("div", { class: "db-title" }, el("span", { class: "db-big" }, "✓"), el("h3", {}, `Checkpoint: ${w.title}`)),
      el("div", { class: "db-pills" }, pill(c.passed ? c.when.replace("Done", "Passed") : c.when, c.passed ? "ok" : "")),
      el("p", {}, el("b", {}, "Without notes, you can:")),
      el("ul", {}, c.mustKnow.map((m) => el("li", {}, rich(m)))),
      el("div", { class: "db-lab" }, el("b", {}, "Prove it"), el("p", {}, rich(c.drill))),
      c.lab && el("p", {}, el("b", {}, "Code reading lab: "), rich(c.lab)),
      c.note && el("p", {}, el("b", {}, "My notes: "), c.note),
      el("p", {}, link(`${w.url}#checkpoint`, "Open the checkpoint", { class: "md-button md-button--primary" })),
      copyBox("Quiz prompt for Claude", c.prompt),
      !c.passed && logBox("checkpoints", `  ${w.key}: { passed: true, date: ${today()}, note: "" }`),
    ];
  }

  function row(id, mark, label, status, tag) {
    return el("li", {}, el("button", { type: "button", class: "db-row", "data-pick": id, onclick: () => pick(id, true) },
      el("span", { class: `db-tick ${status || ""}`, role: "img", "aria-label": status === "done" ? "Done" : status === "doing" ? "In progress" : "Not started" }),
      el("span", { class: "db-n" }, mark), el("span", { class: "db-label" }, label), tag && pill(tag)));
  }

  function drawPhase(p) {
    phase = p;
    plan.setAttribute("style", p.style);
    const tabs = el("div", { class: "db-tabs", role: "group", "aria-label": "Phases" }, data.phases.map((x, i) =>
      el("button", { type: "button", style: x.style, "aria-pressed": String(x === p), onclick: () => show(x) },
        el("span", { class: "db-tab-n" }, String(i + 1)), el("span", { class: "db-tab-long" }, x.name), el("span", { class: "db-tab-short" }, x.short))));
    const weeks = el("div", { class: "db-weeks" }, p.weeks.map((w) => el("div", { class: "db-week" },
      el("div", { class: "db-week-head" }, el("span", {}, `Week ${w.n}`), el("b", {}, w.title),
        el("span", {}, `${w.days.filter((d) => d.status === "done").length}/${w.days.length}`)),
      el("ul", {}, w.days.map((d) => row(`day-${d.n}`, String(d.n), d.title, d.status, d.project ? "Project" : "")),
        row(`check-${w.n}`, "✓", "Checkpoint", w.checkpoint.passed ? "done" : "")))));
    plan.replaceChildren(tabs, el("p", { class: "db-mode" }, el("b", {}, `${p.mode[0]}. `), p.mode[1]),
      el("div", { class: "db-split" }, weeks, el("div", { class: "db-side" }, el("article", { class: "db-card", id: "db-card" }))));
  }

  // Open a phase at its first unfinished lesson.
  function show(p) {
    const first = p.weeks.flatMap((w) => w.days).find((d) => d.status !== "done") || p.weeks[0].days[0];
    pick(`day-${first.n}`);
    history.replaceState(history.state, "", `#${picked}`);
    plan.querySelector('.db-tabs [aria-pressed="true"]')?.focus({ preventScroll: true });
  }

  function pick(id, clicked = false) {
    const [kind, n] = id.split("-");
    const item = kind === "day" ? days[n] : data.phases.flatMap((p) => p.weeks).find((w) => String(w.n) === n);
    if (!item) return false;
    const again = clicked && picked === id && narrow.matches;
    if (item.phase !== phase) drawPhase(item.phase);
    picked = id;
    const card = document.getElementById("db-card");
    for (const r of plan.querySelectorAll(".db-row")) r.toggleAttribute("data-on", r.dataset.pick === id && !(again && !card.hidden));
    card.hidden = again && !card.hidden; // on a phone, tapping the open row closes it
    card.replaceChildren(...(kind === "day" ? lessonCard(item) : checkpointCard(item)).filter(Boolean));
    place();
    if (clicked) history.replaceState(history.state, "", `#${id}`);
    return true;
  }

  // Wide screens: the card sits beside the list. Phones: it opens right under the row you tapped.
  function place() {
    const card = document.getElementById("db-card");
    const at = plan.querySelector(`[data-pick="${picked}"]`);
    if (narrow.matches && at) at.after(card);
    else plan.querySelector(".db-side").append(card);
  }

  root.querySelector(".db-route").addEventListener("click", (e) => {
    const cell = e.target.closest("[data-day]");
    if (!cell || !data || e.ctrlKey || e.metaKey) return; // without the data, the square's normal link still works
    e.preventDefault();
    e.stopPropagation();
    pick(`day-${cell.dataset.day}`);
    history.replaceState(history.state, "", `#day-${cell.dataset.day}`);
    (narrow.matches ? plan.querySelector("[data-on]") : plan).scrollIntoView({ behavior: "smooth", block: "start" });
  });

  fetch(root.dataset.src, { cache: "no-cache" })
    .then((r) => (r.ok ? r.json() : Promise.reject(new Error(r.status))))
    .then((json) => {
      data = json;
      days = {};
      for (const p of data.phases) for (const w of p.weeks) {
        w.phase = p;
        for (const d of w.days) days[d.n] = Object.assign(d, { phase: p, week: w });
      }
      const next = Object.values(days).find((d) => d.status !== "done") || days[1];
      pick(location.hash.slice(1)) || pick(`day-${next.n}`);
      narrow.addEventListener("change", place);
    })
    .catch(() => plan.replaceChildren(el("p", { class: "db-note" }, "The lesson browser didn't load. ", link("../plan/", "Browse the plan instead"), ".")));
})();
