(() => {
  const tg = window.Telegram?.WebApp;
  const state = { initData: tg?.initData || "", user: null, team: [], page: "dashboard", leads: [], offset: 0, limit: 30, type: "", status: "", query: "", selectedLead: null, summary: null };
  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  const typeLabel = type => ({hot:"ГОРЯЧИЙ ЛИД",prospect:"ПОТЕНЦИАЛЬНАЯ ФИРМА",review:"НА ПРОВЕРКУ"}[type] || "ЛИД");
  const statusLabel = status => ({new:"Новый",assigned:"Назначены участники",contacted:"Первичный контакт",negotiation:"Переговоры",proposal_sent:"Предложение отправлено",deal:"Сделка",won:"Успешно",rejected:"Отказ",archived:"Архив"}[status] || status || "Новый");
  const roleLabel = role => ({owner:"Владелец",admin:"Администратор",manager:"Менеджер",technical:"Технический специалист",viewer:"Наблюдатель"}[role] || role);
  const safeHttpHref = value => { try { const u = new URL(String(value || "")); return ["http:","https:"].includes(u.protocol) ? esc(u.href) : ""; } catch { return ""; } };
  const dateLabel = value => { if (!value) return "—"; const d = new Date(value); return Number.isNaN(d.getTime()) ? value : d.toLocaleString("ru-RU",{day:"2-digit",month:"2-digit",hour:"2-digit",minute:"2-digit"}); };
  const toast = (message) => { const el = $("#toast"); el.textContent = message; el.classList.add("show"); clearTimeout(toast.timer); toast.timer = setTimeout(()=>el.classList.remove("show"),2600); };

  async function api(path, options = {}) {
    const headers = { ...(options.headers || {}), "X-Telegram-Init-Data": state.initData };
    if (options.body && !headers["content-type"]) headers["content-type"] = "application/json";
    const response = await fetch(path, { ...options, headers });
    const data = await response.json().catch(()=>({}));
    if (!response.ok) throw new Error(data.error || `Ошибка сервера ${response.status}`);
    return data;
  }
  const post = (path, body) => api(path,{method:"POST",body:JSON.stringify(body)});
  const patch = (path, body) => api(path,{method:"PATCH",body:JSON.stringify(body)});

  function showError(message) {
    $("#loading").classList.add("hidden");
    $("#app").classList.add("hidden");
    $("#auth-error").classList.remove("hidden");
    $("#auth-error-text").textContent = message || "Открой Mini App через Telegram.";
  }
  function go(page) {
    state.page = page;
    $$(".page").forEach(el => el.classList.toggle("active", el.id === `page-${page}`));
    $$(".nav-item").forEach(el => el.classList.toggle("active", el.dataset.nav === page || (page === "detail" && el.dataset.nav === "leads")));
    if (page === "dashboard") loadDashboard();
    if (page === "leads") loadLeads(false);
    if (page === "tasks") loadTasks();
    if (page === "team") loadTeam();
    window.scrollTo({top:0,behavior:"smooth"});
  }
  function renderTypeTag(type) { return `<span class="type-tag type-${esc(type)}">${esc(typeLabel(type))}</span>`; }
  function renderLeadCard(lead, compact = false) {
    const location = lead.geography || (lead.type === "prospect" ? "Беларусь" : "География уточняется");
    const desc = lead.description || lead.reason || "Описание не предоставлено.";
    return `<button class="lead-card" data-open-lead="${esc(lead.id)}">
      <div class="lead-card-top">${renderTypeTag(lead.type)}<span class="lead-date">${dateLabel(lead.created_at)}</span></div>
      <h3>${esc(lead.title)}</h3><p>${esc(desc)}</p>
      <div class="lead-meta"><span>⌖ ${esc(location)}</span>${lead.budget ? `<span>◈ ${esc(lead.budget)}</span>`:""}<span class="lead-status">${esc(statusLabel(lead.pipeline_status))}</span></div>
    </button>`;
  }
  function renderPipeline(statuses) {
    const map = Object.fromEntries((statuses || []).map(x=>[x.pipeline_status,x.n]));
    const steps = [["new","Новые"],["contacted","Первичный контакт"],["negotiation","Переговоры"],["proposal_sent","Предложение"],["deal","Сделки"],["won","Успешно"],["rejected","Отказ"]];
    $("#pipeline").innerHTML = steps.map(([key,label])=>`<div class="pipeline-step"><strong>${map[key] || 0}</strong><span>${label}</span></div>`).join("");
  }
  async function loadDashboard() {
    try {
      const data = await api("/api/summary"); state.summary = data;
      $("#count-hot").textContent = data.counts.hot ?? 0;
      $("#count-prospect").textContent = data.counts.prospect ?? 0;
      $("#count-review").textContent = data.counts.review ?? 0;
      $("#my-open-tasks").textContent = data.my_open_tasks ?? 0;
      renderPipeline(data.statuses);
      $("#recent-leads").innerHTML = data.recent?.length ? data.recent.map(x=>renderLeadCard(x,true)).join("") : `<div class="empty-state">Пока нет новых карточек. Сборщик добавит их сюда автоматически.</div>`;
    } catch (e) { toast(e.message); }
  }
  async function loadLeads(append = false) {
    try {
      if (!append) { state.offset = 0; $("#all-leads").innerHTML = `<div class="empty-state">Загружаем карточки…</div>`; }
      const params = new URLSearchParams({limit:String(state.limit),offset:String(state.offset)});
      if (state.type) params.set("type",state.type);
      if (state.status) params.set("status",state.status);
      if (state.query) params.set("q",state.query);
      const data = await api(`/api/leads?${params}`);
      const items = data.leads || [];
      state.leads = append ? [...state.leads,...items] : items;
      $("#lead-result-count").textContent = `${state.leads.length} карточек загружено`;
      $("#all-leads").innerHTML = state.leads.length ? state.leads.map(x=>renderLeadCard(x)).join("") : `<div class="empty-state">Ничего не найдено. Попробуй изменить фильтры.</div>`;
      $("#load-more").classList.toggle("hidden",items.length < state.limit);
    } catch (e) { $("#all-leads").innerHTML = `<div class="empty-state">${esc(e.message)}</div>`; }
  }
  async function openLead(id) {
    try {
      const data = await api(`/api/leads/${id}`); state.selectedLead = data.lead;
      renderDetail(data.lead); go("detail");
    } catch(e) { toast(e.message); }
  }
  function contactLinks(contacts) {
    const out=[];
    for (const username of contacts?.telegram || []) { const clean = String(username).replace(/^@/,""); if (/^[A-Za-z0-9_]{5,32}$/.test(clean)) out.push(`<a class="contact-link" href="https://t.me/${clean}" target="_blank" rel="noopener noreferrer">${esc(username)}</a>`); }
    for (const mail of contacts?.email || []) out.push(`<a class="contact-link" href="mailto:${esc(mail)}">${esc(mail)}</a>`);
    for (const phone of contacts?.phone || []) out.push(`<a class="contact-link" href="tel:${esc(phone.replace(/[^+\d]/g,""))}">${esc(phone)}</a>`);
    return out.join(" · ") || "Не указан в публикации";
  }
  function renderDetail(lead) {
    const teamOptions = state.team.map(p=>`<option value="${esc(p.telegram_id)}">${esc(p.first_name || p.username || p.telegram_id)} · ${esc(roleLabel(p.role))}</option>`).join("");
    const stages = ["new","assigned","contacted","negotiation","proposal_sent","deal","won","rejected","archived"];
    const links = (lead.links||[]).map((u,i)=>{const href=safeHttpHref(u);return href ? `<a href="${href}" target="_blank" rel="noopener noreferrer">Ссылка ${i+1}</a>` : "";}).filter(Boolean).join(" · ");
    const sourceHref = safeHttpHref(lead.source_url);
    const technologies = (lead.technologies||[]).map(x=>`<span class="filter-chip">${esc(x)}</span>`).join(" ") || "Не указаны";
    $("#lead-detail-content").innerHTML = `
      <div class="detail-hero">${renderTypeTag(lead.type)}<h1>${esc(lead.title)}</h1><div class="description">${esc(lead.description || "Описание отсутствует.")}</div>
        <div class="detail-source">${sourceHref ? `<a href="${sourceHref}" target="_blank" rel="noopener noreferrer">↗ Оригинальная публикация</a>`:""}${lead.source ? `<span class="muted">Источник: ${esc(lead.source)}</span>`:""}</div>
      </div>
      <div class="detail-section"><h3>Информация о заказчике</h3><div class="field-grid">
        <div><div class="field-label">Заказчик</div><div class="field-value">${esc(lead.client_name || "Не указан")}</div></div>
        <div><div class="field-label">География</div><div class="field-value">${esc(lead.geography || "Не подтверждена")}</div></div>
        <div><div class="field-label">Бюджет</div><div class="field-value">${esc(lead.budget || "Не указан")}</div></div>
        <div><div class="field-label">Срок</div><div class="field-value">${esc(lead.deadline || "Не указан")}</div></div>
        <div><div class="field-label">Контакт</div><div class="field-value">${contactLinks(lead.contacts)}</div></div>
        <div><div class="field-label">Публикация</div><div class="field-value">${dateLabel(lead.source_published_at)}</div></div>
      </div><div class="field-label" style="margin-top:14px">Технологии</div><div class="field-value">${technologies}</div>
      ${lead.reason ? `<div class="field-label" style="margin-top:14px">Почему на проверке</div><div class="field-value">${esc(lead.reason)}</div>`:""}
      ${lead.potential_directions?.length ? `<div class="field-label" style="margin-top:14px">Возможные направления — гипотезы</div><div class="field-value">${lead.potential_directions.map(esc).join(" · ")}</div>`:""}
      ${links ? `<div class="field-label" style="margin-top:14px">Дополнительные ссылки</div><div class="field-value">${links}</div>`:""}</div>
      <div class="detail-section"><h3>Этап работы</h3>${state.user?.role==="viewer" ? `<div class="field-value">${esc(statusLabel(lead.pipeline_status))}</div>` : `<select class="status-select" id="lead-status">${stages.map(s=>`<option value="${s}" ${lead.pipeline_status===s?"selected":""}>${statusLabel(s)}</option>`).join("")}</select>`}</div>
      <div class="detail-section"><h3>Участники и ответственность</h3><div class="assignment-list">${lead.assignments?.length ? lead.assignments.map(a=>`<div class="person-row"><div><div class="person-name">${esc(a.first_name || a.username || a.telegram_id)}</div><div class="person-meta">${esc(a.responsibility)}</div></div><span class="person-role">${esc(roleLabel(a.role))}</span></div>`).join("") : `<div class="empty-state">Пока никто не назначен. Можно добавить несколько участников.</div>`}</div>
        ${["owner","admin"].includes(state.user?.role) ? `<form id="assign-form" class="inline-form" style="margin-top:12px"><select class="form-select" name="telegram_id" required><option value="">Участник команды</option>${teamOptions}</select><input class="form-input" name="responsibility" placeholder="Роль в проекте" value="Менеджер"><button class="primary-button">Назначить</button></form>` : state.user?.role!=="viewer" ? `<form id="assign-form" class="inline-form" style="margin-top:12px"><input type="hidden" name="telegram_id" value="${esc(state.user.telegram_id)}"><input class="form-input" name="responsibility" placeholder="Твоя роль в проекте" value="Участник команды"><button class="secondary-button">Добавить себя в команду</button></form>` : ""}</div>
      <div class="detail-section"><h3>Задачи по клиенту</h3><div class="plain-list">${lead.tasks?.length ? lead.tasks.map(t=>`<label class="task-row"><input type="checkbox" data-task-id="${esc(t.id)}" ${t.status==="done"?"checked":""} ${state.user?.role==="viewer"?"disabled":""}><span class="task-row-main"><strong>${esc(t.title)}</strong><small>${esc(t.assigned_to ? (t.first_name || t.username || t.assigned_to) : "Без исполнителя")} · ${esc(t.due_at || "Без срока")}</small></span></label>`).join("") : `<div class="empty-state">Задач пока нет.</div>`}</div>
        ${state.user?.role!=="viewer" ? `<form id="task-form" class="stack-form" style="margin-top:12px"><input class="form-input" name="title" placeholder="Например: уточнить бюджет и сроки" required><div class="inline-form"><select class="form-select" name="assigned_to"><option value="${esc(state.user.telegram_id)}">На меня</option>${teamOptions}</select><input class="form-input" name="due_at" type="date"></div><button class="secondary-button">+ Добавить задачу</button></form>` : ""}</div>
      <div class="detail-section"><h3>История контактов с клиентом</h3><div class="plain-list">${lead.communications?.length ? lead.communications.map(c=>`<div class="comment-row"><div class="comment-head">${c.direction==="inbound"?"← ВХОДЯЩЕЕ":"→ ИСХОДЯЩЕЕ"} · ${esc(({telegram:"Telegram",email:"Email",phone:"Звонок",meeting:"Встреча",other:"Другое"})[c.channel]||c.channel)} · ${dateLabel(c.contacted_at)} · ${esc(c.first_name || c.username || "Участник")}</div><p>${esc(c.body)}</p></div>`).join("") : `<div class="empty-state">Здесь фиксируем отправленные сообщения и ответы клиента. AI будет учитывать эту историю.</div>`}</div>${state.user?.role!=="viewer" ? `<form id="communication-form" class="stack-form" style="margin-top:12px"><div class="inline-form"><select class="form-select" name="channel"><option value="telegram">Telegram</option><option value="email">Email</option><option value="phone">Звонок</option><option value="meeting">Встреча</option><option value="other">Другое</option></select><select class="form-select" name="direction"><option value="outbound">Мы связались</option><option value="inbound">Ответ клиента</option></select></div><textarea class="form-textarea" name="body" placeholder="Вставь текст переписки или кратко запиши итоги разговора…" required></textarea><button class="secondary-button">Сохранить контакт</button></form>` : ""}</div>
      <div class="detail-section"><h3>Комментарии команды</h3><div class="plain-list">${lead.comments?.length ? lead.comments.map(c=>`<div class="comment-row"><div class="comment-head">${esc(c.first_name || c.username || "Участник")} · ${dateLabel(c.created_at)}</div><p>${esc(c.body)}</p></div>`).join("") : `<div class="empty-state">Обсуждение пока пустое.</div>`}</div>${state.user?.role!=="viewer" ? `<form id="comment-form" class="stack-form" style="margin-top:12px"><textarea class="form-textarea" name="body" placeholder="Комментарий для команды…" required></textarea><button class="secondary-button">Добавить комментарий</button></form>` : ""}</div>
      <div class="detail-section"><h3>Внутренние заметки</h3><div class="plain-list">${lead.notes?.length ? lead.notes.map(n=>`<div class="comment-row"><div class="comment-head">${esc(n.first_name || n.username || "Участник")} · ${dateLabel(n.updated_at)}</div><p>${esc(n.body)}</p></div>`).join("") : `<div class="empty-state">Важные детали и договорённости можно сохранять здесь.</div>`}</div>${state.user?.role!=="viewer" ? `<form id="note-form" class="stack-form" style="margin-top:12px"><textarea class="form-textarea" name="body" placeholder="Внутренняя заметка…" required></textarea><button class="secondary-button">Сохранить заметку</button></form>` : ""}</div>
      ${state.user?.role!=="viewer" ? `<div class="detail-section ai-section"><div class="ai-heading"><h3>AI-помощник по клиенту</h3><span class="ai-pill">CONTEXT-AWARE</span></div><p class="ai-intro">Помощник учитывает заявку, статус, заметки и историю команды. Он предлагает формулировки и план действий, но ничего не отправляет клиенту автоматически.</p><div id="ai-history" class="ai-history">${lead.ai_messages?.length ? lead.ai_messages.map(renderAiMessage).join("") : `<div class="empty-state">Начни с анализа заявки или попроси составить первое сообщение клиенту.</div>`}</div><div class="filter-row" style="padding-top:0"><button class="filter-chip" data-ai-prompt="Проанализируй заявку: что известно, чего не хватает и какие риски?">Разобрать заявку</button><button class="filter-chip" data-ai-prompt="Составь короткое первое сообщение заказчику в Telegram без давления.">Первый контакт</button><button class="filter-chip" data-ai-prompt="Подготовь список квалификационных вопросов о задаче, бюджете и сроках.">Вопросы клиенту</button><button class="filter-chip" data-ai-prompt="Предложи технический подход, этапы разработки и список допущений для оценки.">Технический план</button></div><form id="ai-form" class="ai-form"><textarea class="form-textarea" name="message" placeholder="Например: клиент ответил, что бюджет ограничен…" required></textarea><button class="primary-button">Отправить</button></form></div>` : ""}
      <div class="detail-section"><h3>История действий</h3><div class="plain-list">${lead.activity?.length ? lead.activity.map(a=>`<div class="activity-row"><div class="comment-head">${esc(a.first_name || a.username || "Система")} · ${dateLabel(a.created_at)}</div><p>${esc(activityLabel(a.event_type,parseSafe(a.details_json)))}</p></div>`).join("") : `<div class="empty-state">История изменений будет появляться по мере работы.</div>`}</div></div>`;
  }
  function parseSafe(s){try{return JSON.parse(s||"{}")}catch{return {}}}
  function activityLabel(type,d){return ({lead_created:"Карточка добавлена в CRM",status_changed:`Этап изменён: ${statusLabel(d.from)} → ${statusLabel(d.to)}`,type_changed:`Категория изменена: ${d.from} → ${d.to}`,comment_added:"Добавлен комментарий",note_added:"Добавлена заметка",member_assigned:`Назначен участник: ${d.responsibility||""}`,task_created:`Создана задача: ${d.title||""}`,task_status_changed:`Изменён статус задачи: ${d.status||""}`,communication_added:"Добавлена запись о контакте с клиентом",communication_recorded:"Добавлена запись о контакте с клиентом",ai_assistance_used:"Использован AI-помощник"}[type]||type)}
  function renderAiMessage(m){return `<div class="ai-message ${m.role === "user" ? "user" : "assistant"}">${esc(m.body)}</div>`;}
  async function loadTasks() {
    try {
      const data = await api("/api/tasks");
      $("#tasks-list").innerHTML = data.tasks?.length ? data.tasks.map(t=>`<div class="task-row"><input type="checkbox" data-task-id="${esc(t.id)}" ${t.status==="done"?"checked":""} ${state.user?.role==="viewer"?"disabled":""}><span class="task-row-main"><strong>${esc(t.title)}</strong><small><a class="contact-link" href="#" data-open-lead="${esc(t.lead_id)}">${esc(t.lead_title || "Открыть карточку")}</a> · ${esc(t.first_name || t.assigned_to || "Без исполнителя")} · ${esc(t.due_at || "Без срока")}</small></span></div>`).join("") : `<div class="empty-state">Открытых задач пока нет.</div>`;
    } catch(e) { $("#tasks-list").innerHTML = `<div class="empty-state">${esc(e.message)}</div>`; }
  }
  async function loadTeam() {
    try {
      const data = await api("/api/team"); state.team = data.users || [];
      $("#team-list").innerHTML = state.team.length ? state.team.map(p=>`<div class="team-card"><div class="avatar">${esc((p.first_name||p.username||"U").slice(0,1).toUpperCase())}</div><div class="team-main"><strong>${esc(p.first_name || p.username || p.telegram_id)}</strong><span>${esc(p.username ? `@${p.username} · ` : "")}${esc(roleLabel(p.role))}</span></div>${["owner","admin"].includes(state.user?.role) && p.role!=="owner" ? `<select class="form-select team-role-select" data-team-id="${esc(p.telegram_id)}"><option value="admin" ${p.role==="admin"?"selected":""}>Администратор</option><option value="manager" ${p.role==="manager"?"selected":""}>Менеджер</option><option value="technical" ${p.role==="technical"?"selected":""}>Технический специалист</option><option value="viewer" ${p.role==="viewer"?"selected":""}>Наблюдатель</option></select>` : `<span class="muted">${p.role==="owner"?"◆":"●"}</span>`}</div>`).join("") : `<div class="empty-state">Пока нет участников. Откройте Mini App через Telegram, чтобы появиться в команде.</div>`;
    } catch(e) { $("#team-list").innerHTML = `<div class="empty-state">${esc(e.message)}</div>`; }
  }
  async function init() {
    if (!state.initData) return showError("Telegram не передал данные авторизации. Открой чат с ботом и запусти приложение кнопкой «Открыть CRM».");
    try {
      tg?.ready(); tg?.expand(); tg?.setHeaderColor?.("#090d18"); tg?.setBackgroundColor?.("#090d18");
      const data = await post("/api/auth",{}); state.user = data.user;
      $("#profile-name").textContent = state.user.first_name || state.user.username || "Участник";
      $("#profile-role").textContent = roleLabel(state.user.role).toUpperCase();
      $("#loading").classList.add("hidden"); $("#app").classList.remove("hidden");
      await loadTeam();
      const leadId = new URLSearchParams(location.search).get("lead");
      if (leadId) await openLead(leadId); else go("dashboard");
    } catch(e) { showError(e.message); }
  }

  document.addEventListener("click", async (event) => {
    const nav = event.target.closest("[data-nav]"); if (nav) { go(nav.dataset.nav); return; }
    const lead = event.target.closest("[data-open-lead]"); if (lead) { event.preventDefault(); await openLead(lead.dataset.openLead); return; }
    const type = event.target.closest("[data-open-type]"); if (type) { state.type=type.dataset.openType; state.status=""; syncFilters(); go("leads"); return; }
    const chip = event.target.closest("[data-type]"); if (chip) { state.type=chip.dataset.type; syncFilters(); loadLeads(false); return; }
    const status = event.target.closest("[data-status]"); if (status) { state.status=status.dataset.status; syncFilters(); loadLeads(false); return; }
    const prompt = event.target.closest("[data-ai-prompt]"); if (prompt) { const field=$("#ai-form textarea"); field.value=prompt.dataset.aiPrompt; field.focus(); return; }
  });
  function syncFilters(){ $$("#type-filters [data-type]").forEach(x=>x.classList.toggle("active",x.dataset.type===state.type)); $$("#status-filters [data-status]").forEach(x=>x.classList.toggle("active",x.dataset.status===state.status)); }
  $("#lead-search").addEventListener("input", e=>{state.query=e.target.value.trim(); clearTimeout(state.searchTimer); state.searchTimer=setTimeout(()=>loadLeads(false),350);});
  $("#load-more").addEventListener("click",()=>{state.offset+=state.limit;loadLeads(true);});
  $("#refresh-dashboard").addEventListener("click",loadDashboard); $("#refresh-leads").addEventListener("click",()=>loadLeads(false)); $("#refresh-tasks").addEventListener("click",loadTasks); $("#refresh-team").addEventListener("click",loadTeam);
  document.addEventListener("change", async e=>{
    if(e.target.matches("[data-team-id]")){try{await patch("/api/team/role",{telegram_id:e.target.dataset.teamId,role:e.target.value});toast("Роль участника обновлена");await loadTeam();}catch(err){toast(err.message);}}
    if(e.target.id==="lead-status" && state.selectedLead){ try{await patch(`/api/leads/${state.selectedLead.id}`,{pipeline_status:e.target.value});toast("Этап сохранён");await openLead(state.selectedLead.id);}catch(err){toast(err.message);} }
    if(e.target.matches("[data-task-id]")){try{await patch(`/api/tasks/${e.target.dataset.taskId}`,{status:e.target.checked?"done":"open"});toast("Задача обновлена");if(state.page==="tasks")loadTasks();else if(state.selectedLead)openLead(state.selectedLead.id);}catch(err){toast(err.message);}}
  });
  document.addEventListener("submit", async e=>{
    if(e.target.id==="assign-form") {e.preventDefault();const fd=new FormData(e.target);try{await post(`/api/leads/${state.selectedLead.id}/assignments`,Object.fromEntries(fd));toast("Участник назначен");await openLead(state.selectedLead.id);}catch(err){toast(err.message);} }
    if(e.target.id==="task-form") {e.preventDefault();const fd=new FormData(e.target);try{await post(`/api/leads/${state.selectedLead.id}/tasks`,Object.fromEntries(fd));toast("Задача добавлена");await openLead(state.selectedLead.id);}catch(err){toast(err.message);} }
    if(e.target.id==="comment-form") {e.preventDefault();const fd=new FormData(e.target);try{await post(`/api/leads/${state.selectedLead.id}/comments`,Object.fromEntries(fd));toast("Комментарий добавлен");await openLead(state.selectedLead.id);}catch(err){toast(err.message);} }
    if(e.target.id==="communication-form") {e.preventDefault();const fd=new FormData(e.target);try{await post(`/api/leads/${state.selectedLead.id}/communications`,Object.fromEntries(fd));toast("Контакт сохранён в истории");await openLead(state.selectedLead.id);}catch(err){toast(err.message);} }
    if(e.target.id==="note-form") {e.preventDefault();const fd=new FormData(e.target);try{await post(`/api/leads/${state.selectedLead.id}/notes`,Object.fromEntries(fd));toast("Заметка сохранена");await openLead(state.selectedLead.id);}catch(err){toast(err.message);} }
    if(e.target.id==="ai-form") {e.preventDefault();const fd=new FormData(e.target);const message=String(fd.get("message")||"").trim();if(!message)return;const history=$("#ai-history");history.insertAdjacentHTML("beforeend",renderAiMessage({role:"user",body:message}));e.target.reset();const button=e.target.querySelector("button");button.disabled=true;button.textContent="Думаю…";try{const result=await post(`/api/leads/${state.selectedLead.id}/ai`,{message});history.insertAdjacentHTML("beforeend",renderAiMessage({role:"assistant",body:result.answer}));history.scrollTop=history.scrollHeight;}catch(err){toast(err.message);}finally{button.disabled=false;button.textContent="Отправить";} }
  });
  init();
})();
