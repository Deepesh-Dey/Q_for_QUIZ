// Front end in plain JavaScript. One state object, and render() draws it.
// Server content arrives in both languages, so switching language only redraws.

const view = document.getElementById("view");
const errorBox = document.getElementById("error");

const state = {
  lang: load("lang") === "ta" ? "ta" : "en",
  sessionId: load("sessionId"),
  screen: "loading", // loading | intro | question | summary
  question: null,
  previousFeedback: null, // explanation shown above a follow-up
  selected: null,
  feedback: null,         // set once the current question has been answered
  shownAt: 0,             // when the current question appeared
  timeMs: 0,              // time taken to answer it
  summary: null,
  reviewOpen: false,
  busy: false,
  retry: null             // function to run when "Try again" is pressed
};

// ---------- small helpers ----------

// localStorage can be unavailable (private windows), so never let it break the quiz.
function load(key) {
  try { return localStorage.getItem(key); } catch (e) { return null; }
}

function save(key, value) {
  try {
    if (value === null) localStorage.removeItem(key);
    else localStorage.setItem(key, value);
  } catch (e) { /* the quiz still works, it just will not be remembered */ }
}

function t(key, values = {}) {
  let text = STRINGS[state.lang][key];
  for (const [name, value] of Object.entries(values)) text = text.replace(`{${name}}`, value);
  return text;
}

// Create an element. Strings are added as text, never as HTML.
function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attrs)) {
    if (value === null || value === undefined || value === false) continue;
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else node.setAttribute(name, value === true ? "" : value);
  }
  node.append(...children.flat(Infinity).filter((c) => c !== null && c !== undefined && c !== false));
  return node;
}

// Turn "Which is bigger: {1/3} ..." into text plus stacked fractions.
function rich(bilingual) {
  const parts = bilingual[state.lang].split(/\{(\d+)\/(\d+)\}/);
  const nodes = [];
  for (let i = 0; i < parts.length; i += 3) {
    if (parts[i]) nodes.push(document.createTextNode(parts[i]));
    if (i + 2 < parts.length) {
      nodes.push(el("span", { class: "frac", role: "img", "aria-label": `${parts[i + 1]}/${parts[i + 2]}` },
        el("span", { class: "num", "aria-hidden": "true" }, parts[i + 1]),
        el("span", { class: "den", "aria-hidden": "true" }, parts[i + 2])));
    }
  }
  return nodes;
}

function duration(ms) {
  if (ms === null) return "–"; // answered before timing was recorded
  const seconds = Math.max(1, Math.round(ms / 1000));
  if (seconds < 60) return t("seconds", { s: seconds });
  return t("minutes", { m: Math.floor(seconds / 60), s: seconds % 60 });
}

// ---------- talking to the server ----------

async function api(path, body) {
  const response = await fetch(`/api${path}`, body === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body)
  });
  if (!response.ok) {
    const failure = new Error(`Request failed: ${response.status}`);
    failure.status = response.status;
    throw failure;
  }
  return response.json();
}

// Run one server action at a time and show a retry message if it fails.
async function run(action) {
  if (state.busy) return;
  state.busy = true;
  state.retry = null;
  render();
  try {
    await action();
    state.busy = false;
    render();
    focusHeading();
  } catch (failure) {
    state.busy = false;
    if (failure.status === 404) {          // saved session no longer exists
      forgetSession();
      state.screen = "intro";
    } else if (failure.status === 409) {   // another tab moved the quiz on
      return run(showNext);
    } else {
      console.error(failure);
      state.retry = action;
    }
    render();
  }
}

function forgetSession() {
  state.sessionId = null;
  save("sessionId", null);
}

function applyStep(data) {
  state.question = data.question;
  state.previousFeedback = data.previous_feedback;
  state.selected = null;
  state.feedback = null;
  state.screen = "question";
  state.shownAt = performance.now();
}

async function startQuiz() {
  const data = await api("/sessions", { lang: state.lang });
  state.sessionId = data.session_id;
  save("sessionId", data.session_id);
  state.summary = null;
  state.reviewOpen = false;
  applyStep(data);
}

async function showNext() {
  const data = await api(`/sessions/${state.sessionId}/next`);
  if (data.done) {
    state.summary = await api(`/sessions/${state.sessionId}/summary`);
    state.screen = "summary";
  } else {
    applyStep(data);
  }
}

async function submitAnswer() {
  state.feedback = await api(`/sessions/${state.sessionId}/answers`, {
    question_id: state.question.id,
    option_id: state.selected,
    lang: state.lang,
    time_ms: state.timeMs
  });
}

function check() {
  if (!state.selected || state.feedback || state.busy) return;
  // Measured once here, so a network retry does not add to the time.
  state.timeMs = Math.round(performance.now() - state.shownAt);
  run(submitAnswer);
}

function restart() {
  if (!confirm(t("restartConfirm"))) return;
  forgetSession();
  run(startQuiz);
}

// ---------- screens ----------

function introScreen() {
  return el("section", { class: "card intro" },
    el("div", { class: "hero", "aria-hidden": "true" }),
    el("h1", { tabindex: "-1" }, t("introTitle")),
    el("p", { class: "lead" }, t("introText")),
    el("ul", { class: "points" },
      ["introPoint1", "introPoint2", "introPoint3"].map((key) => el("li", {}, t(key)))),
    el("button", { type: "button", class: "primary", onclick: () => run(startQuiz), disabled: state.busy },
      t("start")));
}

function progressBar() {
  const { number, total, is_followup } = state.question;
  // A main question counts as finished once answered correctly, or after its follow-up.
  const finishedNow = state.feedback && (is_followup || state.feedback.correct);
  const finished = number - 1 + (finishedNow ? 1 : 0);
  const label = t("progress", { n: number, total });
  return el("div", { class: "progress" },
    el("div", { class: "progress-text" },
      el("span", {}, label),
      is_followup && el("span", { class: "tag" }, t("followup"))),
    el("progress", { max: total, value: finished, "aria-label": label }));
}

function optionButton(option, index) {
  const result = state.feedback;
  const chosen = state.selected === option.id;
  let mark = "";
  let markText = null;
  if (result) {
    if (result.correct_option_id === option.id) { mark = "is-correct"; markText = t("correctAnswer"); }
    else if (chosen) { mark = "is-wrong"; markText = t("yourAnswer"); }
  }
  return el("button", {
    type: "button",
    class: `option ${chosen ? "is-selected" : ""} ${mark}`,
    "aria-pressed": String(chosen),
    "data-option": option.id,
    disabled: Boolean(result) || state.busy,
    onclick: () => select(option.id)
  },
    el("span", { class: "key", "aria-hidden": "true" }, String(index + 1)),
    el("span", { class: "option-text" }, rich(option.text)),
    markText && el("span", { class: "option-mark" }, `${mark === "is-correct" ? "✓" : "✕"} ${markText}`));
}

function select(optionId) {
  if (state.feedback || state.busy) return;
  state.selected = optionId;
  render();
  view.querySelector(`[data-option="${optionId}"]`).focus();
}

function feedbackBody(result) {
  const parts = [];
  if (result.misconception) {
    parts.push(el("p", { class: "misconception-name" }, rich(result.misconception.name)));
  }
  parts.push(el("p", {}, rich(result.explanation)));
  if (result.reveal) {
    parts.push(el("p", { class: "reveal" },
      el("strong", {}, `${t("correctAnswerIs")}: `), rich(result.reveal.answer)));
    parts.push(el("p", {}, rich(result.reveal.reason)));
  }
  return parts;
}

function feedbackPanel() {
  const result = state.feedback;
  let title = t(result.correct ? "correctTitle" : "wrongTitle");
  if (result.correct && result.is_followup) title = t("gotItNow");
  const nextLabel = { main: "next", followup: "tryFollowup", done: "seeSummary" }[result.next_type];
  // For a correct follow-up the title already says it all.
  const body = result.correct && result.is_followup ? null : feedbackBody(result);
  return el("div", { class: `feedback ${result.correct ? "good" : "bad"}` },
    el("h2", { tabindex: "-1" }, title),
    body,
    el("button", { type: "button", class: "primary", onclick: () => run(showNext), disabled: state.busy },
      t(nextLabel)));
}

function questionScreen() {
  const question = state.question;
  const reminder = question.is_followup && !state.feedback && state.previousFeedback;
  return el("section", {},
    progressBar(),
    reminder && el("aside", { class: "reminder" },
      el("h2", {}, t("previousExplanation")),
      feedbackBody(state.previousFeedback)),
    el("div", { class: "card" },
      el("h1", { class: "prompt", tabindex: "-1" }, rich(question.prompt)),
      el("div", { class: "options", role: "group", "aria-label": t("chooseOne") },
        question.options.map(optionButton)),
      state.feedback
        ? null
        : el("div", { class: "actions" },
            el("button", { type: "button", class: "primary", onclick: check, disabled: !state.selected || state.busy },
              t("check"))),
      // Always present, so screen readers announce feedback when it appears.
      el("div", { "aria-live": "polite" }, state.feedback && feedbackPanel())),
    el("p", { class: "hint" }, t("keyboardHint")),
    el("button", { type: "button", class: "link", onclick: restart, disabled: state.busy }, t("restart")));
}

function answerLabel(detail) {
  return t(detail.is_followup ? "followupLabel" : "questionLabel", { n: detail.number });
}

function answerRow(detail) {
  return el("li", { class: detail.is_correct ? "good" : "bad" },
    el("div", { class: "row-head" },
      el("strong", {}, answerLabel(detail)),
      el("span", { class: "row-status" }, detail.is_correct ? `✓ ${t("right")}` : `✕ ${t("wrong")}`)),
    el("p", {}, rich(detail.prompt)),
    el("p", {}, `${t("yourAnswer")}: `, rich(detail.chosen)),
    !detail.is_correct && el("p", {}, `${t("correctAnswer")}: `, rich(detail.correct_answer)),
    el("p", { class: "row-time" }, `${t("timeTaken")}: ${duration(detail.time_ms)}`));
}

function statTiles({ total_time_ms, average_time_ms, followups }) {
  const fixed = followups.total
    ? t("fixedCount", { fixed: followups.fixed, total: followups.total })
    : t("notNeeded");
  const tiles = [
    ["timeTaken", duration(total_time_ms)],
    ["averageTime", duration(average_time_ms)],
    ["followupsFixed", fixed]
  ];
  return el("dl", { class: "stats" },
    tiles.map(([label, value]) => el("div", { class: "stat" }, el("dt", {}, t(label)), el("dd", {}, value))));
}

function misconceptionCard(item) {
  const label = { likely: "statusLikely", possible: "statusPossible", recovered: "statusRecovered" }[item.status];
  return el("article", { class: `finding ${item.status}` },
    el("span", { class: "badge" }, t(label)),
    el("h3", {}, rich(item.name)),
    el("p", {}, rich(item.description)),
    el("p", { class: "tip" }, el("strong", {}, `${t("practiseTip")}: `), rich(item.tip)),
    el("p", { class: "seen" }, `${t("seenIn")}: ${item.questions.map(answerLabel).join(", ")}`));
}

function summaryScreen() {
  const { score, total, misconceptions, review } = state.summary;
  const details = el("details", { class: "card review", open: state.reviewOpen },
    el("summary", {}, t("reviewTitle")),
    el("ol", {}, review.map(answerRow)));
  details.addEventListener("toggle", () => { state.reviewOpen = details.open; });

  return el("section", {},
    el("div", { class: "card score-card" },
      el("div", { class: "score-ring", style: `--part: ${score / total}`, "aria-hidden": "true" },
        el("span", {}, `${score}/${total}`)),
      el("div", {},
        el("h1", { tabindex: "-1" }, t("summaryTitle")),
        el("p", { class: "lead" }, t("scoreText", { score, total })))),
    statTiles(state.summary),
    misconceptions.length
      ? [el("h2", { class: "section-title" }, t("findingsTitle")), misconceptions.map(misconceptionCard)]
      : el("div", { class: "card all-clear" },
          el("h2", {}, t("noneTitle")),
          el("p", {}, t("noneText"))),
    details,
    el("div", { class: "actions" },
      el("button", {
        type: "button", class: "primary", disabled: state.busy,
        onclick: () => { forgetSession(); run(startQuiz); }
      }, t("startAgain")),
      el("button", { type: "button", class: "secondary", onclick: () => window.print() }, t("print"))));
}

// ---------- drawing ----------

function renderChrome() {
  document.documentElement.lang = state.lang;
  document.title = t("appName");
  document.getElementById("app-name").textContent = t("appName");
  document.getElementById("skip-link").textContent = t("skip");
  document.getElementById("lang-label").textContent = t("language");
  document.getElementById("lang-select").value = state.lang;
  const dark = document.documentElement.dataset.theme === "dark";
  const toggle = document.getElementById("theme-toggle");
  toggle.textContent = `${dark ? "☀" : "☾"} ${t(dark ? "lightMode" : "darkMode")}`;
}

function render() {
  renderChrome();
  errorBox.hidden = !state.retry;
  errorBox.replaceChildren(...(state.retry ? [
    el("span", {}, t("errorGeneric")),
    el("button", { type: "button", class: "secondary", onclick: () => run(state.retry) }, t("retry"))
  ] : []));

  const screens = { intro: introScreen, question: questionScreen, summary: summaryScreen };
  const draw = screens[state.screen];
  view.replaceChildren(draw ? draw() : el("p", { class: "hint" }, t("loading")));
}

// After moving to a new step, put keyboard and screen reader users at the new heading.
function focusHeading() {
  const heading = view.querySelector(state.feedback ? ".feedback h2" : "h1");
  if (!heading) return;
  heading.focus({ preventScroll: true });
  if (state.feedback) heading.scrollIntoView({ block: "nearest" });
  else window.scrollTo({ top: 0 });
}

// ---------- events ----------

document.getElementById("lang-select").addEventListener("change", (event) => {
  state.lang = event.target.value;
  save("lang", state.lang);
  render();
});

document.getElementById("theme-toggle").addEventListener("click", () => {
  const theme = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  document.documentElement.dataset.theme = theme;
  save("theme", theme);
  renderChrome();
});

// Keys 1-3 choose an option; Enter checks it.
document.addEventListener("keydown", (event) => {
  if (state.screen !== "question" || state.feedback || state.busy) return;
  if (event.ctrlKey || event.metaKey || event.altKey || event.target.tagName === "SELECT") return;
  const option = state.question.options[Number(event.key) - 1];
  if (option) {
    select(option.id);
  } else if (event.key === "Enter" && state.selected) {
    // Leave Enter alone on other buttons, such as Restart.
    const onOtherButton = event.target.tagName === "BUTTON" && !event.target.classList.contains("option");
    if (!onOtherButton) {
      event.preventDefault();
      check();
    }
  }
});

// ---------- start ----------

if (state.sessionId) {
  run(showNext); // resume where the student left off
} else {
  state.screen = "intro";
  render();
}
