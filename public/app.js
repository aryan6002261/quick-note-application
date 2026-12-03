const ALLOWED_TAGS = ["general", "idea", "work", "personal", "todo"];

const state = {
  notes: [],
  activeTag: "all",
  searchQuery: "",
  editingId: null,
  storage: "sqlite",
  persistent: true,
  flowLog: [],
};

const els = {
  noteForm: document.getElementById("noteForm"),
  noteTitle: document.getElementById("noteTitle"),
  noteContent: document.getElementById("noteContent"),
  charCounter: document.getElementById("charCounter"),
  formFeedback: document.getElementById("formFeedback"),
  saveBtn: document.getElementById("saveBtn"),
  saveBtnText: document.getElementById("saveBtnText"),
  clearBtn: document.getElementById("clearBtn"),
  refreshBtn: document.getElementById("refreshBtn"),
  searchInput: document.getElementById("searchInput"),
  filterPills: document.querySelectorAll("[data-filter-tag]"),
  notesList: document.getElementById("notesList"),
  notesCount: document.getElementById("notesCount"),
  emptyState: document.getElementById("emptyState"),
  storageBadge: document.getElementById("storageBadge"),
  storageText: document.getElementById("storageText"),
  themeToggle: document.getElementById("themeToggle"),
  themeLabel: document.getElementById("themeLabel"),
  lastRequestSummary: document.getElementById("lastRequestSummary"),
  flowLogList: document.getElementById("flowLogList"),
  toast: document.getElementById("toast"),
};

let toastTimer = null;
let searchDebounceTimer = null;

function showToast(message) {
  if (toastTimer) {
    clearTimeout(toastTimer);
  }
  els.toast.textContent = message;
  els.toast.hidden = false;
  toastTimer = setTimeout(() => {
    els.toast.hidden = true;
  }, 2600);
}

function setFormFeedback(message, isOk = false) {
  els.formFeedback.textContent = message;
  els.formFeedback.classList.toggle("is-ok", isOk);
}

function updateCharCounter() {
  const len = els.noteContent.value.length;
  els.charCounter.textContent = `${len.toLocaleString()} / 10,000`;
}

function getSelectedTag() {
  const checked = els.noteForm.querySelector('input[name="tag"]:checked');
  return checked ? checked.value : "general";
}

function formatTimestamp(isoString) {
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) {
    return isoString;
  }
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

function updateStorageBadge(storage, persistent) {
  state.storage = storage;
  state.persistent = persistent;
  els.storageBadge.classList.remove("is-ready", "is-ephemeral", "is-error");

  if (storage === "postgres") {
    els.storageBadge.classList.add("is-ready");
    els.storageText.textContent = "PostgreSQL · Persistent";
    els.storageBadge.title = "Notes are stored in PostgreSQL via DATABASE_URL.";
    return;
  }

  if (persistent) {
    els.storageBadge.classList.add("is-ready");
    els.storageText.textContent = "SQLite · Local DB";
    els.storageBadge.title = "Notes are stored in a local SQLite database file.";
  } else {
    els.storageBadge.classList.add("is-ephemeral");
    els.storageText.textContent = "SQLite · /tmp (ephemeral)";
    els.storageBadge.title =
      "Running on Vercel without DATABASE_URL; /tmp SQLite resets on cold starts.";
  }
}

function recordFlow(method, url, status, durationMs, detail) {
  const entry = {
    method,
    url,
    status,
    durationMs,
    detail,
    time: new Date().toLocaleTimeString(),
  };
  state.flowLog.unshift(entry);
  if (state.flowLog.length > 10) {
    state.flowLog.length = 10;
  }

  els.lastRequestSummary.textContent = `${method} ${url} → ${status} (${durationMs} ms)`;
  els.flowLogList.textContent = "";

  for (const item of state.flowLog) {
    const li = document.createElement("li");
    li.className = "flow-log-item";
    if (item.status >= 400 || item.status === 0) {
      li.classList.add("is-err");
    }

    const left = document.createElement("span");
    left.textContent = `[${item.time}] ${item.method} ${item.url} → ${item.status} (${item.durationMs} ms)`;

    const right = document.createElement("span");
    right.textContent = item.detail;

    li.append(left, right);
    els.flowLogList.appendChild(li);
  }
}

async function apiRequest(method, url, body = null) {
  const started = performance.now();
  const options = {
    method,
    headers: { Accept: "application/json" },
  };
  if (body !== null) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }

  let response;
  try {
    response = await fetch(url, options);
  } catch (err) {
    const ms = Math.round(performance.now() - started);
    recordFlow(method, url, 0, ms, "Network error");
    throw new Error("Could not reach the Python backend.");
  }

  const ms = Math.round(performance.now() - started);
  const data = await response.json().catch(() => ({}));

  if (!response.ok) {
    recordFlow(method, url, response.status, ms, data.error || "Request failed");
    throw new Error(data.error || `Request failed with status ${response.status}`);
  }

  const summary =
    typeof data.count === "number"
      ? `${data.count} note(s) from ${data.storage || state.storage}`
      : data.note
        ? `Note #${data.note.id} saved`
        : data.deleted_id
          ? `Deleted #${data.deleted_id}`
          : "OK";
  recordFlow(method, url, response.status, ms, summary);
  return data;
}

function buildEditForm(note) {
  const form = document.createElement("form");
  form.className = "inline-edit-form";

  const titleInput = document.createElement("input");
  titleInput.type = "text";
  titleInput.maxLength = 120;
  titleInput.value = note.title;
  titleInput.placeholder = "Title (optional)";
  titleInput.setAttribute("aria-label", "Edit note title");

  const tagSelect = document.createElement("select");
  tagSelect.setAttribute("aria-label", "Edit note tag");
  for (const tag of ALLOWED_TAGS) {
    const opt = document.createElement("option");
    opt.value = tag;
    opt.textContent = tag.charAt(0).toUpperCase() + tag.slice(1);
    if (tag === note.tag) {
      opt.selected = true;
    }
    tagSelect.appendChild(opt);
  }

  const contentArea = document.createElement("textarea");
  contentArea.maxLength = 10000;
  contentArea.required = true;
  contentArea.value = note.content;
  contentArea.setAttribute("aria-label", "Edit note content");

  const actions = document.createElement("div");
  actions.className = "inline-edit-actions";

  const cancelBtn = document.createElement("button");
  cancelBtn.type = "button";
  cancelBtn.className = "btn btn-ghost btn-sm";
  cancelBtn.textContent = "Cancel";
  cancelBtn.addEventListener("click", () => {
    state.editingId = null;
    renderNotes();
  });

  const saveEditBtn = document.createElement("button");
  saveEditBtn.type = "submit";
  saveEditBtn.className = "btn btn-primary btn-sm";
  saveEditBtn.textContent = "Update";

  actions.append(cancelBtn, saveEditBtn);
  form.append(titleInput, tagSelect, contentArea, actions);

  const submitUpdate = async () => {
    const newContent = contentArea.value.trim();
    if (!newContent) {
      showToast("Note content cannot be empty.");
      contentArea.focus();
      return;
    }

    saveEditBtn.disabled = true;
    try {
      const data = await apiRequest("PATCH", `/api/notes/${note.id}`, {
        title: titleInput.value.trim(),
        content: newContent,
        tag: tagSelect.value,
      });
      state.editingId = null;
      const idx = state.notes.findIndex((n) => n.id === note.id);
      if (idx !== -1) {
        state.notes[idx] = data.note;
      }
      await loadNotes();
      showToast("Note updated.");
    } catch (err) {
      showToast(err.message);
      saveEditBtn.disabled = false;
    }
  };

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    submitUpdate();
  });

  form.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      state.editingId = null;
      renderNotes();
    } else if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
      event.preventDefault();
      submitUpdate();
    }
  });

  queueMicrotask(() => contentArea.focus());
  return form;
}

function renderNotes() {
  els.notesList.textContent = "";
  els.notesCount.textContent = String(state.notes.length);

  if (state.notes.length === 0) {
    els.emptyState.hidden = false;
    return;
  }
  els.emptyState.hidden = true;

  for (const note of state.notes) {
    const card = document.createElement("article");
    card.className = "note-card";
    if (note.pinned) {
      card.classList.add("is-pinned");
    }

    if (state.editingId === note.id) {
      card.appendChild(buildEditForm(note));
      els.notesList.appendChild(card);
      continue;
    }

    const header = document.createElement("div");
    header.className = "note-card-header";

    const badges = document.createElement("div");
    badges.className = "note-badges";

    const tagBadge = document.createElement("span");
    tagBadge.className = "badge badge-tag";
    tagBadge.textContent = note.tag;
    badges.appendChild(tagBadge);

    if (note.pinned) {
      const pinBadge = document.createElement("span");
      pinBadge.className = "badge badge-pin";
      pinBadge.textContent = "Pinned";
      badges.appendChild(pinBadge);
    }

    header.appendChild(badges);
    card.appendChild(header);

    if (note.title) {
      const titleEl = document.createElement("h3");
      titleEl.className = "note-title";
      titleEl.textContent = note.title;
      card.appendChild(titleEl);
    }

    const bodyEl = document.createElement("p");
    bodyEl.className = "note-content";
    bodyEl.textContent = note.content;
    card.appendChild(bodyEl);

    const footer = document.createElement("div");
    footer.className = "note-footer";

    const timeEl = document.createElement("time");
    timeEl.className = "note-time";
    timeEl.dateTime = note.updated_at;
    timeEl.textContent = formatTimestamp(note.updated_at);

    const actions = document.createElement("div");
    actions.className = "note-actions";

    const pinBtn = document.createElement("button");
    pinBtn.type = "button";
    pinBtn.className = "card-action-btn";
    pinBtn.textContent = note.pinned ? "Unpin" : "Pin";
    pinBtn.addEventListener("click", () => togglePin(note));

    const editBtn = document.createElement("button");
    editBtn.type = "button";
    editBtn.className = "card-action-btn";
    editBtn.textContent = "Edit";
    editBtn.addEventListener("click", () => {
      state.editingId = note.id;
      renderNotes();
    });

    const deleteBtn = document.createElement("button");
    deleteBtn.type = "button";
    deleteBtn.className = "card-action-btn is-danger";
    deleteBtn.textContent = "Delete";
    deleteBtn.addEventListener("click", () => deleteNote(note.id));

    actions.append(pinBtn, editBtn, deleteBtn);
    footer.append(timeEl, actions);
    card.appendChild(footer);

    els.notesList.appendChild(card);
  }
}

async function loadNotes() {
  const params = new URLSearchParams();
  if (state.searchQuery) {
    params.set("q", state.searchQuery);
  }
  if (state.activeTag && state.activeTag !== "all") {
    params.set("tag", state.activeTag);
  }
  const qs = params.toString();
  const url = qs ? `/api/notes?${qs}` : "/api/notes";

  try {
    const data = await apiRequest("GET", url);
    state.notes = Array.isArray(data.notes) ? data.notes : [];
    if (data.storage) {
      updateStorageBadge(data.storage, Boolean(data.persistent));
    }
    renderNotes();
  } catch (err) {
    els.storageBadge.classList.add("is-error");
    els.storageText.textContent = "Backend offline";
    showToast(err.message);
  }
}

async function handleCreateNote(event) {
  event.preventDefault();
  setFormFeedback("");

  const title = els.noteTitle.value.trim();
  const content = els.noteContent.value.trim();
  const tag = getSelectedTag();

  if (!content) {
    setFormFeedback("Write a note before saving.");
    els.noteContent.focus();
    return;
  }

  els.saveBtn.disabled = true;
  els.saveBtnText.textContent = "Saving…";

  try {
    const data = await apiRequest("POST", "/api/notes", { title, content, tag });
    els.noteTitle.value = "";
    els.noteContent.value = "";
    updateCharCounter();

    // If current filter would hide the newly created note, switch to All so it displays immediately
    if (
      (state.activeTag !== "all" && state.activeTag !== data.note.tag) ||
      (state.searchQuery &&
        !`${data.note.title} ${data.note.content}`
          .toLowerCase()
          .includes(state.searchQuery.toLowerCase()))
    ) {
      state.activeTag = "all";
      state.searchQuery = "";
      els.searchInput.value = "";
      syncFilterPills();
    }

    await loadNotes();
    setFormFeedback("Saved to database.", true);
    showToast("Note saved.");
  } catch (err) {
    setFormFeedback(err.message);
  } finally {
    els.saveBtn.disabled = false;
    els.saveBtnText.textContent = "Save Note";
  }
}

async function togglePin(note) {
  try {
    await apiRequest("PATCH", `/api/notes/${note.id}`, { pinned: !note.pinned });
    await loadNotes();
    showToast(note.pinned ? "Note unpinned." : "Note pinned.");
  } catch (err) {
    showToast(err.message);
  }
}

async function deleteNote(noteId) {
  try {
    await apiRequest("DELETE", `/api/notes/${noteId}`);
    state.notes = state.notes.filter((n) => n.id !== noteId);
    renderNotes();
    showToast("Note deleted.");
  } catch (err) {
    showToast(err.message);
  }
}

function syncFilterPills() {
  for (const pill of els.filterPills) {
    const isMatch = pill.dataset.filterTag === state.activeTag;
    pill.classList.toggle("is-active", isMatch);
    pill.setAttribute("aria-selected", String(isMatch));
  }
}

function initTheme() {
  const saved = localStorage.getItem("quicknote-theme");
  if (saved === "dark" || saved === "light") {
    document.documentElement.dataset.theme = saved;
  }

  const updateBtn = () => {
    const explicit = document.documentElement.dataset.theme;
    const prefersDark = window.matchMedia("(prefers-color-scheme: dark)").matches;
    const isDark = explicit ? explicit === "dark" : prefersDark;
    els.themeToggle.setAttribute("aria-pressed", String(isDark));
    els.themeLabel.textContent = isDark ? "Dark" : "Light";
  };

  updateBtn();
  els.themeToggle.addEventListener("click", () => {
    const explicit = document.documentElement.dataset.theme;
    const prefersDark = window.matchMedia("(prefers-color-scheme: dark)").matches;
    const currentDark = explicit ? explicit === "dark" : prefersDark;
    const next = currentDark ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    localStorage.setItem("quicknote-theme", next);
    updateBtn();
  });
}

function bindEvents() {
  els.noteForm.addEventListener("submit", handleCreateNote);
  els.noteContent.addEventListener("input", () => {
    updateCharCounter();
    if (els.formFeedback.textContent) {
      setFormFeedback("");
    }
  });

  const submitShortcut = (event) => {
    if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
      event.preventDefault();
      els.noteForm.requestSubmit();
    }
  };
  els.noteContent.addEventListener("keydown", submitShortcut);
  els.noteTitle.addEventListener("keydown", submitShortcut);

  els.clearBtn.addEventListener("click", () => {
    els.noteTitle.value = "";
    els.noteContent.value = "";
    setFormFeedback("");
    updateCharCounter();
    els.noteContent.focus();
  });

  els.refreshBtn.addEventListener("click", () => {
    loadNotes();
  });

  els.searchInput.addEventListener("input", () => {
    clearTimeout(searchDebounceTimer);
    searchDebounceTimer = setTimeout(() => {
      state.searchQuery = els.searchInput.value.trim();
      loadNotes();
    }, 180);
  });

  for (const pill of els.filterPills) {
    pill.addEventListener("click", () => {
      state.activeTag = pill.dataset.filterTag || "all";
      syncFilterPills();
      loadNotes();
    });
  }
}

initTheme();
bindEvents();
updateCharCounter();
loadNotes();
