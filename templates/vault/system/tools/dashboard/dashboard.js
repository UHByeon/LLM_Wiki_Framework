"use strict";
const el = (tag, text, cls) => {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = text;
  if (cls) node.className = cls;
  return node;
};
const content = document.querySelector("#content");
const login = document.querySelector("#login");
const error = document.querySelector("#error");
const status = document.querySelector("#status");
let csrf = "";
let pageToken = 0;
const pages = {
  home: "홈", inbox: "검토함", search: "통합 검색", documents: "문서 관리", graph: "관계 그래프",
  projects: "프로젝트", collection: "수집 및 에이전트", qa: "QA", automation: "자동화 관리", settings: "설정 및 복구",
};
const states = {
  pending: "검토 대기", held: "보류", changes_requested: "수정 요청", applying: "반영 중",
  approved: "승인", rejected: "거절", revoked: "철회", stale: "재검토 필요", superseded: "대체됨",
  running: "처리 중", retry: "재시도 대기", dead: "실패", proposed: "후보 생성", duplicate: "동일 자료",
  completed: "완료", failed: "실패", waiting: "대기",
};
async function api(path, data) {
  const options = data === undefined ? {} : {
    method: "POST", headers: {"Content-Type": "application/json", "X-Wiki-CSRF": csrf},
    body: JSON.stringify(data),
  };
  const response = await fetch("/api/" + path, options);
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || "요청에 실패했습니다.");
  return result;
}
function showError(problem) {
  error.textContent = problem.message;
  error.hidden = false;
}
function panel(title) {
  const box = el("section", null, "panel");
  if (title) box.append(el("h2", title));
  return box;
}
function notice(box, message) {
  box.append(el("p", message, "muted"));
}
function button(label, action, secondary = false) {
  const node = el("button", label, secondary ? "secondary" : "");
  node.type = "button";
  node.addEventListener("click", async () => {
    error.hidden = true;
    node.disabled = true;
    try { await action(); } catch (problem) { showError(problem); } finally { node.disabled = false; }
  });
  return node;
}
function textField(label, name, textarea = false) {
  const field = el("label", label);
  const input = el(textarea ? "textarea" : "input");
  input.name = name;
  field.append(input);
  return field;
}
function selection(label, name, entries) {
  const field = el("label", label);
  const input = el("select");
  input.name = name;
  for (const [value, display] of entries) {
    const option = el("option", display);
    option.value = value;
    input.append(option);
  }
  field.append(input);
  return field;
}
function table(labels, rows) {
  const result = el("table");
  const head = result.createTHead().insertRow();
  for (const label of labels) head.append(el("th", label));
  const body = result.createTBody();
  for (const row of rows) {
    const line = body.insertRow();
    for (const value of row) {
      const cell = line.insertCell();
      if (value instanceof Node) cell.append(value);
      else cell.textContent = value ?? "미관측";
    }
  }
  return result;
}
function submit(form, action) {
  form.addEventListener("submit", async event => {
    event.preventDefault();
    error.hidden = true;
    try { await action(new FormData(form)); } catch (problem) { showError(problem); }
  });
}
function pretty(value) { return el("pre", JSON.stringify(value, null, 2)); }
function clock(value) {
  return value ? new Date(value).toLocaleString("ko-KR", {timeZone: "Asia/Seoul"}) : "미관측";
}
function docButton(row) { return button(row.title, () => showDocument(row.id), true); }
async function showDocument(id) {
  const data = await api("document?id=" + encodeURIComponent(id));
  const preview = panel(data.title);
  notice(preview, data.path + " · " + clock(data.updated_at));
  notice(preview, "출처 " + (data.metadata.source_location || data.path) + " · 버전 " + data.revision);
  preview.append(el("pre", data.content));
  content.append(preview);
  preview.scrollIntoView({behavior: "smooth", block: "start"});
}
async function home(root) {
  const data = await api("home");
  const tiles = el("div", null, "tiles");
  for (const [label, value] of [
    ["승인 문서", data.approved], ["접수 원본", data.sources], ["검토 대기", data.pending],
    ["수집 실패", data.failed], ["건강도", data.health ?? "미확정"], ["예약", states[data.schedule] ?? "미관측"],
  ]) {
    const tile = el("div", label, "tile");
    tile.append(el("span", value));
    tiles.append(tile);
  }
  const recent = panel("최근 변경");
  if (data.recent.length) recent.append(table(["문서", "갱신 시각(KST)"], data.recent.map(row => [docButton(row), clock(row.updated_at)])));
  else notice(recent, "승인된 문서 변경이 없습니다.");
  root.append(tiles, recent);
}
async function inbox(root) {
  const data = await api("candidates");
  const queue = panel("지식 후보");
  const detail = el("div");
  if (!data.candidates.length) notice(queue, "검토할 후보가 없습니다.");
  else queue.append(table(["후보", "위치", "상태"], data.candidates.map(row => [
    button(row.title, async () => {
      const candidate = await api("candidate?id=" + encodeURIComponent(row.id));
      detail.replaceChildren(renderCandidate(candidate, detail));
    }, true), row.target, states[row.status] || row.status,
  ])));
  root.append(queue, detail);
}
function renderCandidate(candidate, detail) {
  const box = panel(candidate.title);
  notice(box, candidate.target + " · " + (states[candidate.status] || candidate.status));
  notice(box, "원본 " + candidate.source + " · " + candidate.source_hash);
  notice(box, "AI 추천 이유 " + (candidate.metadata.recommendation || "기록 없음"));
  if (candidate.metadata.user_intent) notice(box, "활용처 " + candidate.metadata.user_intent);
  if (candidate.metadata.related_documents?.length) notice(box, "관련 문서 " + candidate.metadata.related_documents.join(", "));
  if (candidate.metadata.extraction_limit === "pdf-page-preview") notice(box, "PDF 페이지 범위 텍스트 미리보기 — 전체 원본 변환이 아닙니다.");
  if (candidate.metadata.draft_truncated) notice(box, "24,000자 제한: 변경안은 원본 전체가 아닙니다.");
  if (candidate.metadata.duplicate_candidates?.length) notice(box, "중복 후보 " + candidate.metadata.duplicate_candidates.join(", "));
  const compares = el("div", null, "compare");
  for (const [title, body] of [
    ["변경 전", candidate.before_content ?? candidate.before_preview ?? "새 문서"],
    ["변경안", candidate.content ?? ""], ["원문 미리보기", candidate.source_preview ?? "미리보기 미제공"],
  ]) {
    const part = el("div");
    part.append(el("h3", title), el("pre", body));
    compares.append(part);
  }
  box.append(compares);
  if (candidate.comments?.length) {
    box.append(el("h3", "검토 코멘트"), table(["사용자 코멘트", "시각"],
      candidate.comments.map(row => [row.body, row.created_at])));
  }
  if (candidate.decisions?.length) {
    box.append(table(["이전 결정", "사용자 코멘트", "시각"],
      candidate.decisions.map(row => [row.decision, row.reason, row.created_at])));
  }
  const form = el("form", null, "actions");
  const comment = textField("이 지식을 넣거나 결정하는 이유", "comment", true);
  comment.querySelector("textarea").required = true;
  form.append(comment);
  form.append(button("코멘트만 저장", async () => {
    const reason = new FormData(form).get("comment").trim();
    if (!reason) throw new Error("운영자가 작성한 코멘트가 필요합니다.");
    const updated = await api("comment", {id: candidate.id, revision: candidate.revision, comment: reason});
    status.textContent = "검토 코멘트를 저장했습니다.";
    detail.replaceChildren(renderCandidate(updated, detail));
  }, true));
  const labels = [["approve", "승인 및 반영"], ["hold", "보류"], ["reject", "거절"], ["request_changes", "수정 요청"]];
  for (const [value, label] of candidate.status === "approved" ? [["revoke", "승인 철회"]] : labels) {
    const action = button(label, async () => {
      const reason = new FormData(form).get("comment").trim();
      if (!reason) throw new Error("운영자가 작성한 코멘트가 필요합니다.");
      await api("decision", {id: candidate.id, revision: candidate.revision, decision: value, comment: reason});
      status.textContent = "결정을 기록했습니다.";
      await navigate();
    }, value !== "approve");
    form.append(action);
  }
  form.addEventListener("submit", event => event.preventDefault());
  box.append(form);
  return box;
}
async function search(root) {
  const box = panel();
  const form = el("form");
  const field = textField("검색어", "q");
  field.querySelector("input").required = true;
  form.append(field, selection("검색 방식", "mode", [["hybrid", "하이브리드"], ["keyword", "키워드"],
    ["vector", "의미 검색"], ["exact", "정확 일치"]]), textField("프로젝트", "project"), textField("태그", "tag"),
  el("button", "검색"));
  const results = el("div");
  submit(form, async data => {
    const response = await api("search?" + new URLSearchParams(data));
    results.replaceChildren();
    for (const limitation of response.limitations || []) notice(results, limitation);
    if (!response.results?.length) notice(results, "승인 범위에서 검색 결과가 없습니다.");
    for (const row of response.results || []) {
      const item = panel();
      item.append(docButton(row), el("p", row.snippet ?? row.text), el("small", row.path + (row.heading ? " · " + row.heading : "")));
      if (row.citation) item.append(pretty(row.citation));
      results.append(item);
    }
  });
  box.append(form);
  root.append(box, results);
}
async function documents(root) {
  const box = panel("저장된 뷰");
  const data = await api("documents");
  const out = panel("문서");
  function render(result) {
    out.replaceChildren(el("h2", result.name || "전체 승인 문서"));
    if (!result.documents.length) notice(out, "승인된 문서가 없습니다.");
    else out.append(table(["제목", "위치", "버전"], result.documents.map(row => [docButton(row), row.path, row.revision])));
    if (result.refresh) notice(out, "이 뷰의 임시 요약을 갱신할 수 있습니다.");
    if (result.name) out.append(button("임시 요약 갱신", async () => render(await api("view-refresh", {name: result.name})), true));
    for (const entry of result.summary || []) {
      const block = el("p", entry.title + " · " + entry.text);
      out.append(block);
    }
  }
  for (const item of data.definitions) {
    box.append(button(item.name, async () => render(await api("documents?view=" + encodeURIComponent(item.name))), true));
  }
  const form = el("form");
  const since = textField("시작 날짜", "since");
  const until = textField("종료 날짜", "until");
  for (const label of [since, until]) label.querySelector("input").type = "date";
  form.append(textField("뷰 이름", "name"), textField("프로젝트", "project"), textField("분야", "domain"),
    textField("태그", "tag"), textField("엔티티", "entity"), textField("자료 유형", "source_type"),
    since, until, el("button", "뷰 저장"));
  submit(form, async fields => {
    const name = fields.get("name");
    fields.delete("name");
    const filters = Object.fromEntries(Array.from(fields).filter(([, value]) => value.trim()));
    await api("view", {name, filters});
    await navigate();
  });
  box.append(form);
  render(data);
  root.append(box, out);
}
function graphCanvas(data, three, root) {
  const canvas = el("canvas");
  canvas.width = 880;
  canvas.height = 425;
  canvas.setAttribute("aria-label", "승인 문서 관계도");
  const context = canvas.getContext("2d");
  const nodes = data.nodes.slice(0, 150);
  const points = new Map();
  let angle = .25;
  const render = () => {
    points.clear();
    context.clearRect(0, 0, canvas.width, canvas.height);
    nodes.forEach((node, index) => {
      const unit = (index + .5) / nodes.length;
      const azimuth = index * 2.39996 + angle;
      const height = 1 - 2 * unit;
      const radius = Math.sqrt(1 - height * height);
      const depth = three ? Math.sin(azimuth) * radius : 0;
      const x = Math.cos(azimuth) * (three ? radius : Math.sqrt(unit));
      const y = three ? height : Math.sin(azimuth) * Math.sqrt(unit);
      const scale = 2 / (2.4 + depth);
      points.set(node.id, {x: 440 + x * 365 * scale, y: 212 + y * 183 * scale, depth, node});
    });
    context.strokeStyle = "#9db8a5";
    for (const edge of data.edges) {
      const a = points.get(edge.source), b = points.get(edge.target);
      if (!a || !b) continue;
      context.beginPath(); context.moveTo(a.x, a.y); context.lineTo(b.x, b.y); context.stroke();
    }
    for (const point of Array.from(points.values()).sort((a, b) => b.depth - a.depth)) {
      context.fillStyle = point.node.isolated ? "#ad793a" : "#2b7659";
      context.beginPath(); context.arc(point.x, point.y, 8 - point.depth * 2, 0, Math.PI * 2); context.fill();
      context.fillStyle = "#18322c"; context.font = "13px system-ui";
      context.fillText(String(point.node.title || point.node.label).slice(0, 21), point.x + 11, point.y + 4);
    }
  };
  canvas.addEventListener("pointermove", event => {
    if (three && event.buttons === 1) { angle += event.movementX * .012; render(); }
  });
  canvas.addEventListener("click", event => {
    const rect = canvas.getBoundingClientRect();
    const x = (event.clientX - rect.left) * canvas.width / rect.width;
    const y = (event.clientY - rect.top) * canvas.height / rect.height;
    const hit = Array.from(points.values()).find(point => Math.hypot(point.x - x, point.y - y) < 12);
    if (hit) showDocument(hit.node.id).catch(showError);
  });
  root.append(canvas);
  render();
}
async function graph(root) {
  const box = panel();
  const form = el("form");
  form.append(textField("프로젝트", "project"), textField("엔티티", "entity"),
    selection("표현", "dimension", [["2", "2D"], ["3", "3D"]]), el("button", "그래프 조회"));
  const plot = el("div");
  async function render(data) {
    const result = await api("graph?" + new URLSearchParams(data));
    plot.replaceChildren();
    if (!result.nodes.length) notice(plot, "승인된 그래프 노드가 없습니다.");
    else graphCanvas(result, data.get("dimension") === "3", plot);
    for (const limitation of result.limitations || []) notice(plot, limitation);
    const edges = new Set(result.edges.flatMap(edge => [edge.source, edge.target]));
    const isolated = result.nodes.filter(row => !edges.has(row.id));
    if (isolated.length) plot.append(table(["고립 문서"], isolated.map(row => [docButton(row)])));
  }
  submit(form, render);
  box.append(form, plot);
  root.append(box);
  await render(new FormData(form));
}
async function projects(root) {
  const data = await api("projects");
  if (!Object.keys(data).length) notice(root, "등록된 프로젝트가 없습니다.");
  for (const [name, entry] of Object.entries(data)) {
    const box = panel(name);
    notice(box, typeof entry.configuration === "string" ? entry.configuration : entry.configuration.status || "상태 미기록");
    if (entry.documents.length) box.append(table(["문서와 기록", "갱신 시각"], entry.documents.map(row => [docButton(row), row.updated_at])));
    else notice(box, "연결된 승인 지식이 없습니다.");
    root.append(box);
  }
}
async function collection(root) {
  const data = await api("collection");
  const sources = panel("연결 범위");
  if (!data.scopes.length) notice(sources, "활성화한 수집 범위가 없습니다.");
  else sources.append(table(["출처", "범위", "수집 상태", "마지막 성공"], data.scopes.map(row => [
    row.name, row.scope, (row.enabled ? "활성" : "비활성") + " · 서비스 연결 미검증",
    row.last_success ? new Date(row.last_success * 1000).toLocaleString("ko-KR") : "미관측",
  ])));
  const queue = panel("처리 대기열");
  queue.append(table(["상태", "건수"], Object.entries(data.counts).map(([key, value]) => [states[key] || key, value])));
  if (data.failed.length) queue.append(table(["출처", "항목", "실패", "작업"], data.failed.map(row => [
    row.source, row.item, row.error, button("재시도 대기", async () => { await api("retry", {id: row.id}); await navigate(); }, true),
  ])));
  root.append(sources, queue);
}
async function qa(root) {
  const data = await api("qa");
  const box = panel("전체 점검");
  notice(box, data.score === null ? "필수 검사 중 미검사 항목이 있어 건강도 미확정" : "건강도 " + data.score);
  box.append(table(["검사", "건수", "미검사 근거"], [
    ...Object.entries(data.counts).map(([key, count]) => [key, count, ""]),
    ...Object.entries(data.unchecked_details).map(([key, reason]) => [key, null, reason]),
  ]));
  const context = panel("AGENTS.md 구성");
  notice(context, data.instructions.assessment);
  context.append(pretty(data.instructions));
  if (data.proposals.length) context.append(pretty(data.proposals));
  root.append(box, context);
}
async function automation(root) {
  const data = await api("automation");
  const box = panel("예약 실행 상태");
  notice(box, data.status);
  const periods = {daily: "일간", weekly: "주간", monthly: "월간", trial: "시험"};
  if (data.history.length) box.append(table(["회차", "예정 시각(KST)", "실행 환경", "상태", "결과 커밋"],
    data.history.map(run => [periods[run.schedule_type], clock(run.scheduled_at),
      run.execution_environment === "local" ? "로컬" : run.execution_environment,
      states[run.status] || "미확정", run.result_commit])));
  root.append(box);
}
async function settings(root) {
  const data = await api("settings");
  const box = panel("검색 모델 및 인덱스");
  notice(box, "Vault 버전 " + data.vault_version);
  notice(box, data.vectors_requested ? "로컬 벡터 검색 요청" : "키워드 검색 우선");
  box.append(button("승인 자료 인덱스 재구축", async () => {
    box.append(pretty(await api("reindex", {})));
  }));
  const labels = panel("분류 규칙 후보");
  if (data.classification_proposals.length) labels.append(pretty(data.classification_proposals));
  else notice(labels, "일관된 승인 근거를 충족한 후보가 없습니다.");
  const profile = panel("로컬 운영자 설정");
  if (data.personal_registered) {
    notice(profile, "PersonalVault 등록됨: 이전 프로필은 읽기 전용으로 보존합니다. 개인 관측은 로컬 승인 절차에서 관리하세요.");
    root.append(box, labels, profile);
    return;
  }
  const form = el("form");
  const fields = [["지식 관리 목적", "goals"], ["프로젝트 식별자", "projects"], ["수집 범위 메모", "scope"]];
  for (const [label, name] of fields) {
    const field = textField(label, name, true);
    field.querySelector("textarea").value = (data.operator.profile[name] || []).join("\n");
    form.append(field);
  }
  const detail = textField("답변 선호", "detail");
  detail.querySelector("input").value = data.operator.profile.preferences?.detail || "";
  form.append(detail, el("button", "설정 저장"));
  submit(form, async values => {
    const patch = {preferences: {detail: values.get("detail")}};
    for (const [, name] of fields) patch[name] = values.get(name).split("\n").map(line => line.trim()).filter(Boolean);
    await api("profile", patch);
    status.textContent = "로컬 설정을 갱신했습니다.";
  });
  profile.append(form);
  root.append(box, labels, profile);
}
const renderers = {home, inbox, search, documents, graph, projects, collection, qa, automation, settings};
async function navigate() {
  if (!csrf) return;
  const token = ++pageToken;
  const hash = location.hash.slice(1);
  const name = Object.hasOwn(pages, hash) ? hash : "home";
  error.hidden = true;
  document.querySelector("#title").textContent = pages[name];
  for (const link of document.querySelectorAll("nav a")) {
    if (link.hash === "#" + name) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  const view = el("div");
  try {
    await renderers[name](view);
    if (token === pageToken) content.replaceChildren(view);
  } catch (problem) {
    if (token === pageToken) { content.replaceChildren(); showError(problem); }
  }
}
function loggedIn(data) {
  csrf = data.csrf;
  login.hidden = true;
  content.hidden = false;
  return navigate();
}
submit(login, async data => {
  const password = data.get("password");
  login.reset();
  await loggedIn(await api("login", {password}));
});
window.addEventListener("hashchange", navigate);
api("session").then(loggedIn).catch(() => {});
