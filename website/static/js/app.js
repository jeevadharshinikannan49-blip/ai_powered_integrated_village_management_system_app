(() => {
  const csrfToken = document.querySelector('meta[name="csrf-token"]').content;
  const navButtons = [...document.querySelectorAll(".nav-button")];
  const panels = [...document.querySelectorAll(".view-panel")];
  const menuToggle = document.getElementById("menu-toggle");
  const drawerBackdrop = document.getElementById("drawer-backdrop");
  let problemsCache = [];
  let prioritiesCache = [];

  function setDrawerOpen(open) {
    document.body.classList.toggle("nav-open", open);
    menuToggle.setAttribute("aria-expanded", String(open));
    menuToggle.setAttribute("aria-label", open ? "Close navigation" : "Open navigation");
  }

  menuToggle.addEventListener("click", () => {
    setDrawerOpen(menuToggle.getAttribute("aria-expanded") !== "true");
  });
  drawerBackdrop.addEventListener("click", () => setDrawerOpen(false));
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") setDrawerOpen(false);
  });

  const schemes = [
    { name: "PM Kisan Samman Nidhi", beneficiaries: "15,230", budget: "₹ 1.9 Cr", progress: 76 },
    { name: "Mahatma Gandhi NREGA", beneficiaries: "12,420", budget: "₹ 4.2 Cr", progress: 82 },
    { name: "Mid-Day Meal Scheme", beneficiaries: "22,100", budget: "₹ 0.9 Cr", progress: 88 },
    { name: "Pradhan Mantri Awas Yojana", beneficiaries: "3,840", budget: "₹ 11.5 Cr", progress: 64 },
    { name: "Jal Jeevan Mission", beneficiaries: "9,120", budget: "₹ 2.8 Cr", progress: 91 },
    { name: "Rural Health Mission", beneficiaries: "8,540", budget: "₹ 3.1 Cr", progress: 71 },
  ];
  const villageReferences = [
    { id: "TN-VL-001", name: "Karpagam Village", panchayat: "Karpagam Panchayat", population: 4250, households: 1024, status: "Verified", literacy: "78.2%", water: "Adequate" },
    { id: "TN-VL-002", name: "Vadakku Theru", panchayat: "North Union", population: 3890, households: 912, status: "Verified", literacy: "74.5%", water: "Moderate" },
    { id: "TN-VL-003", name: "Thenkasi South", panchayat: "South Union", population: 5120, households: 1245, status: "Pending Review", literacy: "81.3%", water: "Adequate" },
    { id: "TN-VL-004", name: "Melur Hamlet", panchayat: "Melur Panchayat", population: 2980, households: 687, status: "Verified", literacy: "69.8%", water: "Scarce" },
    { id: "TN-VL-005", name: "Keelur Kuppam", panchayat: "East Coastal", population: 3650, households: 854, status: "Verified", literacy: "76.1%", water: "Adequate" },
  ];
  const residentReferences = [
    { record: "Resident reference 1", village: "Karpagam Village", scheme: "Pradhan Mantri Awas Yojana", status: "Active" },
    { record: "Resident reference 2", village: "Vadakku Theru", scheme: "Mahatma Gandhi NREGA", status: "Active" },
    { record: "Resident reference 3", village: "Thenkasi South", scheme: "Jal Jeevan Mission", status: "Pending" },
    { record: "Resident reference 4", village: "Melur Hamlet", scheme: "PM Kisan Samman Nidhi", status: "Active" },
  ];

  async function getJson(url, options = {}) {
    const response = await fetch(url, {
      ...options,
      headers: {
        "Content-Type": "application/json",
        "X-CSRF-Token": csrfToken,
        ...options.headers,
      },
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "The request could not be completed.");
    return result;
  }

  function textElement(tag, className, text) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    element.textContent = text;
    return element;
  }

  function showStatus(id, message, isError = false) {
    const node = document.getElementById(id);
    if (!node) return;
    node.textContent = message;
    node.classList.toggle("notice-error", isError);
    node.hidden = !message;
  }

  const chatMessages = [
    {
      role: "assistant",
      text: "Vanakkam! Ask about registered village problems, priorities, grievances, or road and water report connections.",
      mode: "intro",
    },
  ];
  const chatHistory = document.getElementById("chat-history");
  let chatRequestPending = false;

  function renderChatHistory() {
    chatHistory.replaceChildren();
    chatMessages.forEach((message) => {
      const bubble = document.createElement("article");
      bubble.className = `chat-message ${message.role}`;
      bubble.append(textElement("span", "chat-speaker", message.role === "user" ? "You" : "IVIMS assistant"));
      bubble.append(textElement("p", "chat-message-text", message.text));
      if (message.mode && message.mode !== "intro") {
        const modeText = message.mode === "llm"
          ? "Configured LLM · limited report metadata"
          : message.mode === "local"
            ? "Local fallback · live MySQL reports"
            : "";
        if (modeText) bubble.append(textElement("small", "chat-mode", modeText));
      }
      chatHistory.append(bubble);
    });
    chatHistory.scrollTop = chatHistory.scrollHeight;
  }

  async function sendChatMessage(rawMessage) {
    const message = rawMessage.trim();
    if (!message || chatRequestPending) return;
    const sendButton = document.getElementById("chat-send");
    const input = document.getElementById("chat-input");
    chatRequestPending = true;
    chatMessages.push({ role: "user", text: message });
    renderChatHistory();
    input.value = "";
    sendButton.disabled = true;
    document.getElementById("chat-clear").disabled = true;
    document.querySelectorAll("[data-chat-prompt]").forEach((button) => { button.disabled = true; });
    showStatus("chat-status", "Checking current MySQL problem reports…");
    try {
      const result = await getJson("/api/ai-chat", {
        method: "POST",
        body: JSON.stringify({ message }),
      });
      chatMessages.push({ role: "assistant", text: result.answer, mode: result.mode });
      showStatus(
        "chat-status",
        result.mode === "llm"
          ? "Answered with the configured LLM using limited, non-description report metadata."
          : "Answered locally from current MySQL reports."
      );
    } catch (error) {
      chatMessages.push({
        role: "assistant",
        text: `I couldn't answer from the current reports: ${error.message}`,
        mode: "error",
      });
      showStatus("chat-status", error.message, true);
    } finally {
      chatRequestPending = false;
      sendButton.disabled = false;
      document.getElementById("chat-clear").disabled = false;
      document.querySelectorAll("[data-chat-prompt]").forEach((button) => { button.disabled = false; });
      renderChatHistory();
    }
  }

  document.getElementById("chat-form").addEventListener("submit", (event) => {
    event.preventDefault();
    sendChatMessage(document.getElementById("chat-input").value);
  });
  document.getElementById("chat-clear").addEventListener("click", () => {
    chatMessages.splice(0, chatMessages.length, {
      role: "assistant",
      text: "Chat cleared. Ask about current village problem reports whenever you’re ready.",
      mode: "intro",
    });
    showStatus("chat-status", "");
    renderChatHistory();
  });
  document.querySelectorAll("[data-chat-prompt]").forEach((button) => {
    button.addEventListener("click", () => sendChatMessage(button.dataset.chatPrompt));
  });
  renderChatHistory();

  function showView(name) {
    setDrawerOpen(false);
    const panelName = name === "chat" ? "overview" : name;
    panels.forEach((panel) => {
      const active = panel.id === `view-${panelName}`;
      panel.classList.toggle("active", active);
      panel.hidden = !active;
    });
    navButtons.forEach((button) => button.classList.toggle("active", button.dataset.view === name));
    if (panelName === "overview") loadOverview();
    if (name === "search") renderQuickSearch();
    if (name === "schemes") renderSchemes();
    if (name === "grievances") loadGrievances();
    if (name === "reports") loadReports();
    if (name === "analysis") loadAnalysis();
    if (name === "priorities") loadPriorities();
    if (name === "chat") {
      document.getElementById("ai-chat-board").scrollIntoView({ behavior: "smooth", block: "start" });
      document.getElementById("chat-input").focus({ preventScroll: true });
    }
  }

  navButtons.forEach((button) => button.addEventListener("click", () => showView(button.dataset.view)));
  document.querySelectorAll("[data-view-link]").forEach((button) => {
    button.addEventListener("click", () => showView(button.dataset.viewLink));
  });
  document.querySelectorAll("[data-refresh]").forEach((button) => {
    button.addEventListener("click", () => showView(button.dataset.refresh));
  });

  function formatDuration(seconds) {
    const hours = Math.floor(seconds / 3600);
    const minutes = Math.floor((seconds % 3600) / 60);
    const remainder = seconds % 60;
    return `${hours}h ${minutes}m ${remainder}s`;
  }

  function formatDate(value) {
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
  }

  function renderProblemCard(problem, withRelated = false, withPriority = false) {
    const card = document.createElement("article");
    card.className = "report-card";
    const top = document.createElement("div");
    top.className = "report-top";
    top.append(textElement("h3", "", problem.title));
    if (withPriority && problem.priority) {
      top.append(textElement(
        "span",
        `priority-pill priority-${problem.priority.toLowerCase()}`,
        `${problem.priority} · ${problem.score}/100`
      ));
    }
    card.append(top);
    card.append(textElement(
      "p",
      "report-meta",
      `${problem.village} · ${problem.category} · ${problem.affected_residents} residents affected · ${formatDate(problem.created_at)}`
    ));
    card.append(textElement("p", "report-description", problem.description));
    if (problem.suggested_action) {
      card.append(textElement("div", "suggestion", `Suggested action: ${problem.suggested_action}`));
    }
    if (withRelated) {
      const related = problem.related || [];
      if (related.length) {
        const list = document.createElement("ul");
        list.className = "related-list";
        related.forEach((item) => list.append(
          textElement("li", "", `${item.title} — ${item.village} (${Math.round(item.similarity * 100)}% text similarity)`)
        ));
        card.append(list);
      } else {
        card.append(textElement("p", "report-meta", "No closely related reports found."));
      }
    }
    return card;
  }

  function renderList(id, problems, options = {}) {
    const target = document.getElementById(id);
    target.replaceChildren();
    if (!problems.length) {
      target.append(textElement("div", "empty-state", "No problem reports have been registered yet."));
      return;
    }
    problems.forEach((problem) => target.append(
      renderProblemCard(problem, options.withRelated, options.withPriority)
    ));
  }

  async function loadProblemData() {
    const [problems, priorities] = await Promise.all([
      getJson("/api/problems"),
      getJson("/api/priorities"),
    ]);
    problemsCache = problems;
    prioritiesCache = priorities;
    return { problems, priorities };
  }

  async function loadOverview() {
    showStatus("overview-status", "");
    try {
      const [{ problems, priorities }, status] = await Promise.all([
        loadProblemData(),
        getJson("/api/status"),
      ]);
      const high = priorities.filter((problem) => problem.priority === "High").length;
      const linked = new Set();
      problems.forEach((problem) => {
        (problem.related || []).forEach((related) => {
          linked.add([problem.id, related.id].sort((a, b) => a - b).join(":"));
        });
      });
      document.getElementById("metric-problems").textContent = problems.length;
      document.getElementById("metric-high").textContent = high;
      document.getElementById("metric-linked").textContent = linked.size;
      document.getElementById("metric-villages").textContent = new Set(problems.map((problem) => problem.village)).size;
      document.getElementById("service-state").textContent = "Online";
      document.getElementById("service-uptime").textContent = `Process uptime ${formatDuration(status.uptime_seconds)}`;
      document.getElementById("database-state").textContent = "Connected";
      document.getElementById("database-checked").textContent = `Last check ${formatDate(status.last_database_check)}`;
      document.getElementById("sync-state").textContent = status.external_sync === "not_configured" ? "Not configured" : "Available";
      document.getElementById("last-sync-state").textContent = status.last_sync ? formatDate(status.last_sync) : "Not available";
      document.getElementById("last-sync-detail").textContent = status.last_sync ? "Last completed external sync" : "No external sync service is connected";
      renderSchemeMiniCards();
      renderList("overview-recent", problems.slice(0, 4));
    } catch (error) {
      document.getElementById("service-state").textContent = "Unavailable";
      document.getElementById("database-state").textContent = "Unavailable";
      showStatus("overview-status", error.message, true);
    }
  }

  function renderSchemeMiniCards() {
    const target = document.getElementById("overview-schemes");
    target.replaceChildren();
    schemes.slice(0, 3).forEach((scheme) => {
      const item = document.createElement("div");
      item.className = "scheme-mini";
      item.append(textElement("strong", "", scheme.name));
      item.append(textElement("span", "", `${scheme.beneficiaries} beneficiaries · ${scheme.progress}% reference progress`));
      target.append(item);
    });
  }

  function renderSchemes() {
    const target = document.getElementById("scheme-cards");
    target.replaceChildren();
    schemes.forEach((scheme) => {
      const card = document.createElement("article");
      card.className = "scheme-card";
      card.append(textElement("p", "eyebrow", "PORTAL REFERENCE"));
      card.append(textElement("h2", "", scheme.name));
      const stats = document.createElement("div");
      stats.className = "scheme-stats";
      stats.append(textElement("div", "", `${scheme.beneficiaries} beneficiaries`));
      stats.append(textElement("div", "", `Budget ${scheme.budget}`));
      card.append(stats);
      const progress = document.createElement("div");
      progress.className = "progress-track";
      const fill = document.createElement("div");
      fill.className = "progress-fill";
      fill.style.width = `${scheme.progress}%`;
      progress.append(fill);
      card.append(progress);
      card.append(textElement("small", "muted", `${scheme.progress}% reference progress · static original portal data`));
      target.append(card);
    });
  }

  function renderQuickSearch(query = "") {
    const target = document.getElementById("search-results");
    target.replaceChildren();
    const normalized = query.trim().toLowerCase();
    const records = [
      ...villageReferences.map((village) => ({
        title: village.name,
        type: "Village reference",
        detail: `${village.panchayat} · Population ${village.population.toLocaleString()} · ${village.households.toLocaleString()} households · ${village.water} water status`,
        searchable: `${village.name} ${village.panchayat} ${village.id}`,
      })),
      ...residentReferences.map((resident) => ({
        title: resident.record,
        type: "Resident reference",
        detail: `${resident.village} · ${resident.scheme} · ${resident.status}`,
        searchable: `${resident.record} ${resident.village} ${resident.scheme} ${resident.status}`,
      })),
      ...problemsCache.map((problem) => ({
        title: problem.title,
        type: "Live MySQL problem report",
        detail: `${problem.village} · ${problem.category} · ${problem.affected_residents} residents affected`,
        searchable: `${problem.title} ${problem.village} ${problem.category} ${problem.description}`,
      })),
    ];
    const matches = records.filter((record) => !normalized || record.searchable.toLowerCase().includes(normalized));
    if (!matches.length) {
      target.append(textElement("div", "empty-state", "No matching records found."));
      return;
    }
    matches.forEach((record) => {
      const card = document.createElement("article");
      card.className = "record-card";
      card.append(textElement("span", "record-type", record.type));
      card.append(textElement("h2", "", record.title));
      card.append(textElement("p", "muted", record.detail));
      target.append(card);
    });
  }

  document.getElementById("quick-search").addEventListener("input", (event) => {
    renderQuickSearch(event.target.value);
  });

  async function loadGrievances() {
    showStatus("grievance-status", "");
    try {
      const { problems, priorities } = await loadProblemData();
      const rankById = new Map(priorities.map((problem) => [problem.id, problem]));
      const rows = problems.map((problem) => ({
        ...problem,
        priority: rankById.get(problem.id)?.priority,
        score: rankById.get(problem.id)?.score,
      }));
      renderList("grievance-list", rows, { withPriority: true });
    } catch (error) {
      showStatus("grievance-status", error.message, true);
    }
  }

  function renderSummaryTable(problems) {
    const target = document.getElementById("village-summary");
    target.replaceChildren();
    if (!problems.length) {
      target.append(textElement("div", "empty-state", "No village problem reports are available to summarize."));
      return;
    }
    const groups = new Map();
    problems.forEach((problem) => {
      const current = groups.get(problem.village) || { reports: 0, affected: 0, categories: new Set() };
      current.reports += 1;
      current.affected += Number(problem.affected_residents);
      current.categories.add(problem.category);
      groups.set(problem.village, current);
    });
    const table = document.createElement("table");
    table.className = "data-table";
    const head = document.createElement("thead");
    const headerRow = document.createElement("tr");
    ["Village", "Problem reports", "Affected residents (reported)", "Categories"].forEach((label) => {
      headerRow.append(textElement("th", "", label));
    });
    head.append(headerRow);
    table.append(head);
    const body = document.createElement("tbody");
    [...groups.entries()].sort((a, b) => b[1].reports - a[1].reports).forEach(([village, summary]) => {
      const row = document.createElement("tr");
      [
        village,
        summary.reports,
        summary.affected.toLocaleString(),
        [...summary.categories].join(", "),
      ].forEach((value) => row.append(textElement("td", "", value)));
      body.append(row);
    });
    table.append(body);
    target.append(table);
  }

  async function loadReports() {
    showStatus("reports-status", "");
    try {
      const { problems, priorities } = await loadProblemData();
      const high = priorities.filter((problem) => problem.priority === "High").length;
      const summary = document.getElementById("reports-summary");
      summary.replaceChildren();
      [
        ["Problem reports", problems.length],
        ["High priority", high],
        ["Villages represented", new Set(problems.map((problem) => problem.village)).size],
        ["AI-linked report pairs", new Set(problems.flatMap((problem) =>
          (problem.related || []).map((related) => [problem.id, related.id].sort((a, b) => a - b).join(":"))
        )).size],
      ].forEach(([label, value]) => {
        const card = document.createElement("article");
        card.className = "metric-card static-metric";
        card.append(textElement("span", "", label));
        card.append(textElement("strong", "", value));
        summary.append(card);
      });
      renderSummaryTable(problems);
    } catch (error) {
      showStatus("reports-status", error.message, true);
    }
  }

  function csvCell(value) {
    let text = String(value ?? "");
    if (/^[=+\-@]/.test(text)) text = `'${text}`;
    return `"${text.replace(/"/g, '""')}"`;
  }

  document.getElementById("export-records").addEventListener("click", async () => {
    showStatus("reports-status", "");
    try {
      const { problems, priorities } = await loadProblemData();
      const ranks = new Map(priorities.map((problem) => [problem.id, problem]));
      const columns = ["Village", "Title", "Category", "Urgency", "Public impact", "Affected residents", "Priority", "Score", "Created at"];
      const rows = problems.map((problem) => {
        const rank = ranks.get(problem.id) || {};
        return [
          problem.village, problem.title, problem.category, problem.urgency,
          problem.public_impact, problem.affected_residents, rank.priority || "",
          rank.score ?? "", problem.created_at,
        ].map(csvCell).join(",");
      });
      const csv = [columns.map(csvCell).join(","), ...rows].join("\r\n");
      const url = URL.createObjectURL(new Blob(["\uFEFF", csv], { type: "text/csv;charset=utf-8" }));
      const link = document.createElement("a");
      link.href = url;
      link.download = "village-problem-report.csv";
      link.click();
      URL.revokeObjectURL(url);
      showStatus("reports-status", `Exported ${problems.length} live problem records.`);
    } catch (error) {
      showStatus("reports-status", error.message, true);
    }
  });

  async function loadAnalysis() {
    showStatus("analysis-status", "");
    try {
      problemsCache = await getJson("/api/problems");
      renderList("analysis-list", problemsCache, { withRelated: true });
    } catch (error) {
      showStatus("analysis-status", error.message, true);
    }
  }

  async function loadPriorities() {
    showStatus("priority-status", "");
    try {
      prioritiesCache = await getJson("/api/priorities");
      renderList("priority-list", prioritiesCache, { withPriority: true });
    } catch (error) {
      showStatus("priority-status", error.message, true);
    }
  }

  const problemForm = document.getElementById("problem-form");
  problemForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const values = Object.fromEntries(new FormData(problemForm));
    for (const key of ["urgency", "public_impact", "affected_residents"]) values[key] = Number(values[key]);
    try {
      await getJson("/api/problems", {
        method: "POST",
        body: JSON.stringify(values),
      });
      problemForm.reset();
      showStatus("form-status", "Problem report saved. It will appear in the overview, grievance tracker, and priority views.");
      await loadOverview();
    } catch (error) {
      showStatus("form-status", error.message, true);
    }
  });

  const startButton = document.getElementById("start-listening");
  const voiceStatus = document.getElementById("voice-state");
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  startButton.addEventListener("click", () => {
    showStatus("voice-status", "");
    if (!Recognition) {
      showStatus("voice-status", "Tamil speech recognition is not available in this browser. Try a browser that supports the Web Speech API.", true);
      return;
    }
    const recognition = new Recognition();
    recognition.lang = "ta-IN";
    recognition.interimResults = false;
    recognition.maxAlternatives = 1;
    startButton.classList.add("listening");
    voiceStatus.textContent = "கேட்கிறது…";
    recognition.onresult = async (event) => {
      const transcript = event.results[0][0].transcript;
      document.getElementById("voice-transcript").textContent = `நீங்கள் கேட்டது: ${transcript}`;
      document.getElementById("voice-transcript").hidden = false;
      const navigation = [
        { keys: ["dashboard", "முகப்பு"], view: "overview" },
        { keys: ["முன்னுரிமை", "priority"], view: "priorities" },
        { keys: ["குரல்", "உதவியாளர்", "voice"], view: "voice" },
        { keys: ["பதிவு செய்", "பதிவு செய்ய", "report"], view: "submit" },
        { keys: ["புகார்", "பிரச்சினை", "problem"], view: "analysis" },
      ];
      const spoken = transcript.toLowerCase();
      const target = navigation.find((item) => item.keys.some((key) => spoken.includes(key)));
      if (target) showView(target.view);
      try {
        const response = await getJson("/api/voice", {
          method: "POST",
          body: JSON.stringify({ transcript }),
        });
        const answer = document.getElementById("voice-answer");
        answer.textContent = response.answer;
        answer.hidden = false;
        if ("speechSynthesis" in window) {
          const utterance = new SpeechSynthesisUtterance(response.answer);
          utterance.lang = "ta-IN";
          window.speechSynthesis.speak(utterance);
        }
      } catch (error) {
        showStatus("voice-status", error.message, true);
      }
    };
    recognition.onerror = (event) => showStatus("voice-status", `Speech recognition failed: ${event.error}`, true);
    recognition.onend = () => {
      startButton.classList.remove("listening");
      voiceStatus.textContent = "கேள்வி கேட்க மைக்ரோஃபோனை அழுத்தவும்";
    };
    recognition.start();
  });

  renderSchemeMiniCards();
  loadOverview();
})();
