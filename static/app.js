// Calls your Flask API and returns { ok, status, data }. It never throws, so one place handles every error.
async function api(method, url, body) {
  const options = { method, headers: {} };
  if (body !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  try {
    const res = await fetch(url, options);
    const data = await res.json().catch(() => null);
    return { ok: res.ok, status: res.status, data };
  } catch (err) {
    return { ok: false, status: 0, data: { error: "Cannot reach the server. Is it running?" } };
  }
}

// Picks a readable message from an error reply such as {"error": "..."} or {"errors": {"name": "..."}}.
function errorText(data) {
  if (data && typeof data.error === "string") return data.error;
  if (data && data.errors && typeof data.errors === "object") return Object.values(data.errors).join(" ");
  return "Something went wrong. Please try again.";
}

// Quick Notes page.
const MAX_LENGTH = 1000;
const form = document.getElementById("note-form");
const textBox = document.getElementById("note-text");
const saveButton = document.getElementById("save");
const charCount = document.getElementById("char-count");
const message = document.getElementById("message");
const list = document.getElementById("notes");
const empty = document.getElementById("empty");
const noteCount = document.getElementById("note-count");

function showMessage(text, isError) {
  if (!text) {
    message.textContent = "";
    message.hidden = true;
    message.className = "mt-3 mb-0";
    return;
  }
  message.textContent = text;
  message.hidden = false;
  message.className = isError
    ? "alert alert-danger py-2 px-3 mt-3 mb-0 small"
    : "alert alert-success py-2 px-3 mt-3 mb-0 small";
}

function updateCharCount() {
  const len = textBox.value.length;
  charCount.textContent = `${len} / ${MAX_LENGTH}`;
  charCount.className = len >= MAX_LENGTH ? "text-danger fw-semibold" : "text-body-secondary";
}

function formatTimestamp(ts) {
  if (!ts) return "";
  const iso = ts.includes("T") ? ts : `${ts.replace(" ", "T")}Z`;
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? ts : date.toLocaleString();
}

function updateCountBadge(count) {
  noteCount.textContent = count === 1 ? "1 note" : `${count} notes`;
}

function renderNotes(notes) {
  list.replaceChildren();
  empty.hidden = notes.length > 0;
  updateCountBadge(notes.length);

  for (const note of notes) {
    const li = document.createElement("li");
    li.className = "card note-card border-0 shadow-sm";

    const cardBody = document.createElement("div");
    cardBody.className = "card-body py-3 px-4";

    const content = document.createElement("div");
    content.className = "note-text text-dark mb-2";
    content.textContent = note.text;

    const footer = document.createElement("div");
    footer.className = "d-flex align-items-center justify-content-between gap-2";

    const time = document.createElement("small");
    time.className = "text-body-secondary";
    time.textContent = formatTimestamp(note.created_at);

    const deleteBtn = document.createElement("button");
    deleteBtn.type = "button";
    deleteBtn.className = "btn btn-sm btn-outline-danger py-0 px-2";
    deleteBtn.textContent = "Delete";
    deleteBtn.setAttribute("aria-label", "Delete note");
    deleteBtn.addEventListener("click", async () => {
      deleteBtn.disabled = true;
      const res = await api("DELETE", `/notes/${note.id}`);
      if (res.ok) {
        showMessage("Note deleted.", false);
        await loadNotes();
      } else {
        showMessage(errorText(res.data), true);
        deleteBtn.disabled = false;
      }
    });

    footer.append(time, deleteBtn);
    cardBody.append(content, footer);
    li.append(cardBody);
    list.append(li);
  }
}

async function loadNotes() {
  const result = await api("GET", "/notes");
  if (result.ok && Array.isArray(result.data)) {
    renderNotes(result.data);
  } else {
    showMessage(errorText(result.data), true);
  }
}

textBox.addEventListener("input", updateCharCount);

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  saveButton.disabled = true;
  try {
    const result = await api("POST", "/notes", { text: textBox.value });
    if (result.ok) {
      textBox.value = "";
      updateCharCount();
      showMessage("Saved", false);
      await loadNotes();
      textBox.focus();
    } else {
      showMessage(errorText(result.data), true);
    }
  } finally {
    saveButton.disabled = false;
  }
});

updateCharCount();
loadNotes();
