// ---------- fetch helper: redirect to /login on session expiry ----------

async function apiFetch(url, options) {
  const res = await fetch(url, options);
  if (res.status === 401) {
    window.location.href = "/login";
    throw new Error("Unauthorized");
  }
  return res;
}

function setStatus(el, text, kind) {
  el.textContent = text;
  el.className = "status" + (kind ? " " + kind : "");
}

// ---------- Toast notifications ----------
// Single-slot toast: a later call reuses the same element (last-shown-wins),
// which is fine since simultaneous saves are an edge case here.

let toastTimeoutId = null;

function showToast(message, kind) {
  const container = document.getElementById("toast-container");
  if (!container) return;

  let toastEl = container.querySelector(".toast");
  if (!toastEl) {
    toastEl = document.createElement("div");
    container.appendChild(toastEl);
  }

  toastEl.textContent = message;
  toastEl.className = "toast" + (kind ? " " + kind : "");

  // Force a reflow so the is-visible transition re-triggers even if a toast
  // is already showing when a new one comes in.
  toastEl.classList.remove("is-visible");
  void toastEl.offsetWidth;
  toastEl.classList.add("is-visible");

  if (toastTimeoutId) clearTimeout(toastTimeoutId);
  toastTimeoutId = setTimeout(() => {
    toastEl.classList.remove("is-visible");
  }, 3000);
}

function escapeHtml(str) {
  if (!str && str !== 0) return "";
  const div = document.createElement("div");
  div.textContent = str;
  return div.innerHTML;
}

// Plays a brief fade/slide-in animation on a detail row's inner content
// div when it's being revealed. Never touches the `hidden` attribute or the
// row's own display — that stays fully authoritative for show/hide.
function animateDetailEntry(detailRow, wasExpanded) {
  if (wasExpanded) return; // collapsing — nothing to animate in
  const inner = detailRow.querySelector(".invoice-detail");
  if (!inner) return;
  inner.classList.remove("detail-entering");
  void inner.offsetWidth;
  inner.classList.add("detail-entering");
  inner.addEventListener(
    "animationend",
    () => inner.classList.remove("detail-entering"),
    { once: true }
  );
}

// Animates a number counting up from its current displayed value (or 0) to
// `target` over `duration` ms, using a simple ease-out curve.
function animateCountUp(el, target, duration = 550) {
  const start = Number(el.textContent.replace(/[^\d.-]/g, "")) || 0;
  if (start === target) {
    el.textContent = String(target);
    return;
  }
  const startTime = performance.now();
  function step(now) {
    const t = Math.min(1, (now - startTime) / duration);
    const eased = 1 - Math.pow(1 - t, 3);
    const value = Math.round(start + (target - start) * eased);
    el.textContent = String(value);
    if (t < 1) requestAnimationFrame(step);
  }
  requestAnimationFrame(step);
}

// ---------- Sidebar navigation ----------

const navItems = document.querySelectorAll(".nav-item");
const views = document.querySelectorAll(".view");
const viewTitle = document.getElementById("view-title");
const VIEW_TITLES = {
  upload: "Nahrát fakturu",
  invoices: "Faktury",
  suppliers: "Dodavatelé",
  dashboard: "Přehled",
};
const VIEW_LOADERS = {
  invoices: () => { loadSuppliersIntoFilter(); loadInvoices(); },
  suppliers: loadSuppliers,
  dashboard: loadDashboard,
};

// Whether the Faktury view is the one currently shown. Used after a save
// completes to decide whether the invoices table needs re-fetching (see
// refreshInvoicesViewIfVisible below).
function isInvoicesViewVisible() {
  const section = document.getElementById("view-invoices");
  return !!section && !section.hidden;
}

function showView(name) {
  navItems.forEach((btn) => btn.classList.toggle("active", btn.dataset.view === name));
  views.forEach((section) => {
    const isTarget = section.id === "view-" + name;
    section.hidden = !isTarget;
    if (isTarget) {
      section.classList.remove("view-entering");
      // Force a reflow so the animation re-triggers even if the class was
      // already present/removed in the same tick.
      void section.offsetWidth;
      section.classList.add("view-entering");
      section.addEventListener(
        "animationend",
        () => section.classList.remove("view-entering"),
        { once: true }
      );
    }
  });
  viewTitle.textContent = VIEW_TITLES[name] || "";
  if (VIEW_LOADERS[name]) VIEW_LOADERS[name]();
}

navItems.forEach((btn) => {
  btn.addEventListener("click", () => showView(btn.dataset.view));
});

// ---------- Mobile nav drawer ----------

const hamburgerBtn = document.getElementById("hamburger-btn");
const sidebarEl = document.getElementById("sidebar");
const drawerOverlay = document.getElementById("drawer-overlay");

function openDrawer() {
  if (!sidebarEl || !drawerOverlay || !hamburgerBtn) return;
  sidebarEl.classList.add("open");
  drawerOverlay.classList.add("open");
  drawerOverlay.hidden = false;
  hamburgerBtn.setAttribute("aria-expanded", "true");
}

function closeDrawer() {
  if (!sidebarEl || !drawerOverlay || !hamburgerBtn) return;
  sidebarEl.classList.remove("open");
  drawerOverlay.classList.remove("open");
  drawerOverlay.hidden = true;
  hamburgerBtn.setAttribute("aria-expanded", "false");
}

if (hamburgerBtn) {
  hamburgerBtn.addEventListener("click", () => {
    if (sidebarEl.classList.contains("open")) {
      closeDrawer();
    } else {
      openDrawer();
    }
  });
}

if (drawerOverlay) {
  drawerOverlay.addEventListener("click", closeDrawer);
}

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") closeDrawer();
});

// ---------- Generic confirm modal ----------

const confirmModal = document.getElementById("confirm-modal");
const confirmModalTitle = document.getElementById("confirm-modal-title");
const confirmModalBody = document.getElementById("confirm-modal-body");
const confirmModalCancel = document.getElementById("confirm-modal-cancel");
const confirmModalConfirm = document.getElementById("confirm-modal-confirm");
let confirmModalOnConfirm = null;

function openConfirmModal({ title, body, confirmLabel, onConfirm }) {
  if (!confirmModal) return;
  confirmModalTitle.textContent = title || "";
  confirmModalBody.textContent = body || "";
  confirmModalConfirm.textContent = confirmLabel || "Smazat";
  confirmModalOnConfirm = onConfirm || null;
  confirmModal.hidden = false;
  requestAnimationFrame(() => confirmModal.classList.add("open"));
}

function closeConfirmModal() {
  if (!confirmModal) return;
  confirmModal.classList.remove("open");
  confirmModal.hidden = true;
  confirmModalOnConfirm = null;
}

if (confirmModalCancel) {
  confirmModalCancel.addEventListener("click", closeConfirmModal);
}

if (confirmModalConfirm) {
  confirmModalConfirm.addEventListener("click", async () => {
    const action = confirmModalOnConfirm;
    closeConfirmModal();
    if (action) await action();
  });
}

if (confirmModal) {
  confirmModal.addEventListener("click", (e) => {
    if (e.target === confirmModal) closeConfirmModal();
  });
}

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && confirmModal && !confirmModal.hidden) closeConfirmModal();
});

navItems.forEach((btn) => {
  btn.addEventListener("click", closeDrawer);
});

// ---------- Upload (multi-file) ----------

const fileInput = document.getElementById("file-input");
const cameraInput = document.getElementById("camera-input");
const dropzone = document.getElementById("dropzone");
const dropzoneTitle = document.getElementById("dropzone-title");
const dropzoneDefaultText = "Přetáhněte faktury sem, nebo vyberte níže";
const uploadForm = document.getElementById("upload-form");
const uploadBtn = document.getElementById("upload-btn");
const statusEl = document.getElementById("status");
const reviewCards = document.getElementById("review-cards");
const reviewCardTemplate = document.getElementById("review-card-template");
const progressWrap = document.getElementById("progress-wrap");
const progressFill = document.getElementById("progress-bar-fill");
const progressLabel = document.getElementById("progress-label");
const skipReviewCheckbox = document.getElementById("skip-review-checkbox");
const bulkSaveLog = document.getElementById("bulk-save-log");
const bulkReviewActions = document.getElementById("bulk-review-actions");
const saveAllBtn = document.getElementById("save-all-btn");
const uploadMoreBtn = document.getElementById("upload-more-btn");

let selectedFiles = [];
const stagedFilesList = document.getElementById("staged-files-list");

// Tracks object URLs created for review-card thumbnails (keyed by the card
// element) so they can be revoked once a card is saved/discarded/cleared,
// avoiding a memory leak from URL.createObjectURL().
const cardThumbUrls = new Map();

function revokeCardThumb(card) {
  const url = cardThumbUrls.get(card);
  if (url) {
    URL.revokeObjectURL(url);
    cardThumbUrls.delete(card);
  }
}

function updateBulkReviewActionsVisibility() {
  const hasPendingCards = Array.from(reviewCards.children).some(
    (card) => !card.classList.contains("is-saved")
  );
  bulkReviewActions.hidden = !hasPendingCards;
}

function describeSelectedFiles(files) {
  if (files.length === 0) return dropzoneDefaultText;
  if (files.length === 1) return files[0].name;
  return `${files.length} souborů vybráno`;
}

// A file "identity" for dedupe purposes — name+size+lastModified is good
// enough to recognize "the same file dropped twice" without hashing content.
function fileKey(file) {
  return `${file.name}::${file.size}::${file.lastModified}`;
}

function renderStagedFiles() {
  dropzoneTitle.textContent = describeSelectedFiles(selectedFiles);
  uploadBtn.disabled = selectedFiles.length === 0;

  stagedFilesList.innerHTML = "";
  stagedFilesList.hidden = selectedFiles.length === 0;
  selectedFiles.forEach((file, index) => {
    const li = document.createElement("li");
    li.className = "staged-file-chip";
    const name = document.createElement("span");
    name.className = "staged-file-name";
    name.textContent = file.name;
    name.title = file.name;
    const removeBtn = document.createElement("button");
    removeBtn.type = "button";
    removeBtn.className = "staged-file-remove";
    removeBtn.setAttribute("aria-label", `Odebrat ${file.name}`);
    removeBtn.textContent = "×";
    removeBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      selectedFiles.splice(index, 1);
      renderStagedFiles();
    });
    li.appendChild(name);
    li.appendChild(removeBtn);
    stagedFilesList.appendChild(li);
  });
}

// Accumulates newly picked/dropped files onto the existing selection instead
// of replacing it, so dragging files in one at a time (or picking the file
// dialog multiple times) builds up a batch rather than only keeping the last
// drop. Note: do NOT assign `files` onto fileInput.files here — directly
// assigning a FileList to a different <input type="file"> element's .files
// property is not reliably supported across browsers (notably Safari/iOS
// WebKit, which can silently no-op it). selectedFiles is the single source
// of truth for what gets uploaded, independent of which input (file picker,
// camera capture, or drag-drop) produced the FileList.
function useSelectedFiles(files) {
  if (!files || !files.length) return;
  const existingKeys = new Set(selectedFiles.map(fileKey));
  for (const file of Array.from(files)) {
    const key = fileKey(file);
    if (existingKeys.has(key)) continue;
    existingKeys.add(key);
    selectedFiles.push(file);
  }
  renderStagedFiles();
}

fileInput.addEventListener("change", () => {
  useSelectedFiles(fileInput.files);
  fileInput.value = "";
});

// Camera capture input funnels into the same fileInput/upload path — tapping
// "Vyfotit" on a phone opens the native camera viewfinder directly (via
// capture="environment"), but the resulting photo is handled exactly like
// any other selected file.
cameraInput.addEventListener("change", async () => {
  const count = cameraInput.files ? cameraInput.files.length : 0;
  useSelectedFiles(cameraInput.files);
  cameraInput.value = "";
  if (count > 0) {
    await processSelectedFiles();
  }
});

["dragover", "dragenter"].forEach((evt) =>
  dropzone.addEventListener(evt, (e) => {
    e.preventDefault();
    dropzone.classList.add("dragover");
  })
);
["dragleave", "drop"].forEach((evt) =>
  dropzone.addEventListener(evt, (e) => {
    e.preventDefault();
    dropzone.classList.remove("dragover");
  })
);
dropzone.addEventListener("drop", (e) => {
  useSelectedFiles(e.dataTransfer.files);
});
dropzone.addEventListener("click", (e) => {
  if (e.target.closest(".dropzone-actions") || e.target.closest(".staged-files-list")) return;
  fileInput.click();
});

function setProgress(pct, label) {
  progressWrap.style.display = "block";
  progressFill.style.width = pct + "%";
  progressLabel.textContent = label;
}

function finishProgress() {
  progressFill.style.width = "100%";
  progressLabel.textContent = "Hotovo";
  setTimeout(() => {
    progressWrap.style.display = "none";
  }, 600);
}

function fieldsToSavePayload(uploadResult, fields) {
  fields = fields || {};
  return {
    invoice_id: uploadResult.invoice_id,
    original_filename: uploadResult.original_filename,
    stored_filename: uploadResult.stored_filename,
    raw_text: uploadResult.raw_text,
    extraction_method: uploadResult.extraction_method,
    fields: {
      dodavatel: {
        nazev: fields.dodavatel?.nazev || "",
        ico: fields.dodavatel?.ico || "",
        dic: fields.dodavatel?.dic || "",
      },
      odberatel: {
        nazev: fields.odberatel?.nazev || "",
        ico: fields.odberatel?.ico || "",
        dic: fields.odberatel?.dic || "",
      },
      castka: parseFloat(fields.castka) || 0,
      mena: fields.mena || "",
      datum_vystaveni: fields.datum_vystaveni || "",
      datum_splatnosti: fields.datum_splatnosti || "",
      variabilni_symbol: fields.variabilni_symbol || "",
      jazyk: fields.jazyk || "",
      popis: fields.popis || "",
      castka_dph: fields.castka_dph,
      datum_zdanitelneho_plneni: fields.datum_zdanitelneho_plneni || "",
      extraction_status: fields.extraction_status || "ok",
      extraction_note: fields.extraction_note || "",
    },
  };
}

function addBulkSaveLogEntry(filename, ok, message) {
  const li = document.createElement("li");
  li.className = ok ? "ok" : "error";
  li.innerHTML = `<span class="bulk-save-filename">${escapeHtml(filename)}</span><span>${escapeHtml(message)}</span>`;
  bulkSaveLog.prepend(li);
}

// A save (per-card or skip-review) is a fire-and-forget POST from the
// user's point of view — nothing blocks them from switching to the Faktury
// tab while it's still in flight. If that happens, the tab's own GET
// /api/invoices can land (and render) BEFORE the save's INSERT is
// committed, leaving the table showing pre-save data until a manual
// refresh. Re-running the invoices loaders here, once the save genuinely
// completes, closes that race regardless of which load actually "won".
function refreshInvoicesViewIfVisible() {
  if (isInvoicesViewVisible()) {
    loadSuppliersIntoFilter();
    loadInvoices();
  }
}

async function saveWithoutReview(uploadResult) {
  try {
    const res = await apiFetch("/api/save", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(fieldsToSavePayload(uploadResult, uploadResult.fields)),
    });
    const data = await res.json();
    if (!res.ok) {
      addBulkSaveLogEntry(uploadResult.original_filename, false, data.error || "Uložení selhalo.");
      return false;
    }
    addBulkSaveLogEntry(uploadResult.original_filename, true, "Uloženo do databáze.");
    refreshInvoicesViewIfVisible();
    return true;
  } catch (err) {
    addBulkSaveLogEntry(uploadResult.original_filename, false, "Chyba sítě: " + err.message);
    return false;
  }
}

async function processSelectedFiles() {
  const files = selectedFiles;
  if (!files.length) return;

  const skipReview = skipReviewCheckbox.checked;

  uploadBtn.disabled = true;
  setStatus(statusEl, "", "");

  let succeeded = 0;
  let saved = 0;
  const errors = [];

  for (let i = 0; i < files.length; i++) {
    const file = files[i];
    setProgress(
      Math.round(((i + 0.5) / files.length) * 100),
      `Zpracovávám (${i + 1}/${files.length}): ${file.name}`
    );

    const formData = new FormData();
    formData.append("file", file);

    try {
      const res = await apiFetch("/api/upload", { method: "POST", body: formData });
      const data = await res.json();
      if (!res.ok) {
        errors.push(`${file.name}: ${data.error || "zpracování se nezdařilo."}`);
        continue;
      }
      succeeded++;
      if (skipReview) {
        if (await saveWithoutReview(data)) saved++;
      } else {
        addReviewCard(data, file);
      }
    } catch (err) {
      errors.push(`${file.name}: chyba sítě.`);
    }
  }

  finishProgress();
  if (succeeded) {
    const summary = skipReview
      ? `Zpracováno a uloženo ${saved} z ${files.length} faktur.`
      : `Zpracováno ${succeeded} z ${files.length} faktur — zkontrolujte údaje níže a uložte je do databáze.`;
    setStatus(statusEl, summary + (errors.length ? ` (${errors.length} se nezdařilo)` : ""), errors.length ? "error" : "ok");
    (skipReview ? bulkSaveLog : reviewCards).scrollIntoView({ behavior: "smooth" });
  } else if (errors.length) {
    setStatus(statusEl, errors.join(" | "), "error");
  }

  uploadBtn.disabled = false;
  fileInput.value = "";
  cameraInput.value = "";
  selectedFiles = [];
  renderStagedFiles();
}

uploadForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!selectedFiles.length) return;
  await processSelectedFiles();
});

// Per-card metadata (the original upload result + extraction fields) keyed
// by the card's root element — lets saveReviewCard() and the bulk "save all"
// handler rebuild the /api/save payload for any card without re-threading
// extra arguments through event handlers.
const cardMeta = new Map();

// Builds the /api/save payload from a card's current input values and posts
// it. Used both by a single card's own save button and by the bulk "Uložit
// všechny faktury" action, so the save logic exists in exactly one place.
// Returns true on success, false on failure (network or server error).
async function saveReviewCard(card) {
  const meta = cardMeta.get(card);
  if (!meta) return false;
  const { uploadResult, f } = meta;

  const saveStatusEl = card.querySelector(".js-save-status");
  const saveBtn = card.querySelector(".js-save-btn");
  const discardBtn = card.querySelector(".js-discard-btn");

  saveBtn.disabled = true;
  setStatus(saveStatusEl, "Ukládám…", "loading");

  // The review card shows Základ (bez DPH) / DPH / Celkem, but the backend
  // contract is unchanged: castka = total incl. DPH, castka_dph = the VAT
  // amount. Celkem itself is a derived display value, not read here.
  const zaklad = parseFloat(card.querySelector(".js-zaklad").value) || 0;
  const dph = parseFloat(card.querySelector(".js-castka-dph").value) || 0;

  const payload = {
    invoice_id: uploadResult.invoice_id,
    original_filename: uploadResult.original_filename,
    stored_filename: uploadResult.stored_filename,
    raw_text: uploadResult.raw_text || "",
    extraction_method: uploadResult.extraction_method,
    fields: {
      dodavatel: {
        nazev: card.querySelector(".js-dod-nazev").value,
        ico: card.querySelector(".js-dod-ico").value,
        dic: card.querySelector(".js-dod-dic").value,
      },
      odberatel: {
        nazev: card.querySelector(".js-odb-nazev").value,
        ico: card.querySelector(".js-odb-ico").value,
        dic: card.querySelector(".js-odb-dic").value,
      },
      castka: zaklad + dph,
      mena: card.querySelector(".js-mena").value,
      datum_vystaveni: card.querySelector(".js-vystaveni").value,
      datum_splatnosti: card.querySelector(".js-splatnost").value,
      variabilni_symbol: card.querySelector(".js-vs").value,
      jazyk: card.querySelector(".js-jazyk").value,
      popis: card.querySelector(".js-popis").value,
      // castka_dph/datum_zdanitelneho_plneni are now editable in the review
      // card (see .js-castka-dph/.js-dzp) — read from those inputs rather
      // than passing through the raw extraction result unverified.
      // extraction_status/extraction_note have no editable input (by design)
      // and are passed through from the original extraction result (f).
      castka_dph: parseFloat(card.querySelector(".js-castka-dph").value) || null,
      datum_zdanitelneho_plneni: card.querySelector(".js-dzp").value || "",
      extraction_status: f.extraction_status || "ok",
      extraction_note: f.extraction_note || "",
    },
  };

  try {
    const res = await apiFetch("/api/save", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) {
      setStatus(saveStatusEl, data.error || "Uložení selhalo.", "error");
      showToast(data.error || "Uložení selhalo.", "error");
      saveBtn.disabled = false;
      return false;
    }
    setStatus(saveStatusEl, "Uloženo do databáze.", "ok");
    showToast("Faktura uložena do databáze.", "ok");
    saveBtn.textContent = "Uloženo";
    discardBtn.textContent = "Zavřít";
    card.classList.add("is-saved");
    saveBtn.classList.add("btn-pulse");
    saveBtn.addEventListener("animationend", () => saveBtn.classList.remove("btn-pulse"), { once: true });
    revokeCardThumb(card);
    refreshInvoicesViewIfVisible();
    return true;
  } catch (err) {
    setStatus(saveStatusEl, "Chyba sítě: " + err.message, "error");
    showToast("Chyba sítě: " + err.message, "error");
    saveBtn.disabled = false;
    return false;
  }
}

function addReviewCard(uploadResult, file) {
  const node = reviewCardTemplate.content.cloneNode(true);
  const card = node.querySelector(".result-card");
  const f = uploadResult.fields || {};
  cardMeta.set(card, { uploadResult, f });

  card.querySelector(".result-card-filename").textContent = uploadResult.original_filename || "";
  card.querySelector(".js-dod-nazev").value = f.dodavatel?.nazev || "";
  card.querySelector(".js-dod-ico").value = f.dodavatel?.ico || "";
  card.querySelector(".js-dod-dic").value = f.dodavatel?.dic || "";
  card.querySelector(".js-odb-nazev").value = f.odberatel?.nazev || "";
  card.querySelector(".js-odb-ico").value = f.odberatel?.ico || "";
  card.querySelector(".js-odb-dic").value = f.odberatel?.dic || "";

  // castka from extraction is the invoice TOTAL (incl. DPH); castka_dph is
  // the VAT amount. The review card shows Základ (bez DPH) instead of the
  // total directly, so derive it here; Celkem stays live-synced to
  // Základ + DPH via the input listeners below.
  const zakladInput = card.querySelector(".js-zaklad");
  const dphInput = card.querySelector(".js-castka-dph");
  const celkemInput = card.querySelector(".js-castka");
  const totalVal = parseFloat(f.castka) || 0;
  const dphVal = f.castka_dph === null || f.castka_dph === undefined || f.castka_dph === "" ? null : parseFloat(f.castka_dph);
  zakladInput.value = totalVal - (dphVal || 0);
  dphInput.value = dphVal ?? "";
  celkemInput.value = totalVal;

  function recomputeCelkem() {
    const zaklad = parseFloat(zakladInput.value) || 0;
    const dph = parseFloat(dphInput.value) || 0;
    celkemInput.value = (zaklad + dph).toFixed(2);
  }
  zakladInput.addEventListener("input", recomputeCelkem);
  dphInput.addEventListener("input", recomputeCelkem);

  card.querySelector(".js-mena").value = f.mena || "";
  card.querySelector(".js-vystaveni").value = f.datum_vystaveni || "";
  card.querySelector(".js-splatnost").value = f.datum_splatnosti || "";
  card.querySelector(".js-dzp").value = f.datum_zdanitelneho_plneni || "";
  card.querySelector(".js-vs").value = f.variabilni_symbol || "";
  card.querySelector(".js-jazyk").value = f.jazyk || "";
  card.querySelector(".js-popis").value = f.popis || "";

  const warningEl = card.querySelector(".js-extraction-warning");
  const extractionStatus = f.extraction_status || "ok";
  if (extractionStatus !== "ok") {
    const prefix =
      extractionStatus === "unreadable"
        ? "Faktura se nepovedlo přečíst."
        : "Extrakce může být nepřesná, zkontrolujte prosím údaje.";
    warningEl.textContent = f.extraction_note ? `${prefix} ${f.extraction_note}` : prefix;
    warningEl.hidden = false;
  }

  // Thumbnail of the originally uploaded file, shown inside "Zobrazit
  // všechna pole". Built from the in-memory File object passed in by
  // processSelectedFiles() — no re-fetch from the server. Images get a real
  // <img> preview; everything else (PDFs, etc.) gets a generic document
  // icon. Either way, clicking opens the original file in a new tab.
  const thumbWrap = card.querySelector(".js-thumb-wrap");
  if (file && thumbWrap) {
    const objectUrl = URL.createObjectURL(file);
    cardThumbUrls.set(card, objectUrl);

    const link = document.createElement("a");
    link.className = "review-thumb-link";
    link.href = objectUrl;
    link.target = "_blank";
    link.rel = "noopener";

    if (file.type && file.type.startsWith("image/")) {
      const img = document.createElement("img");
      img.className = "review-thumb-img";
      img.src = objectUrl;
      img.alt = uploadResult.original_filename || "Náhled faktury";
      link.appendChild(img);
    } else {
      const icon = document.createElement("span");
      icon.className = "review-thumb-icon";
      icon.textContent = "📄";
      icon.setAttribute("aria-hidden", "true");
      link.appendChild(icon);
    }

    const label = document.createElement("span");
    label.className = "review-thumb-label";
    label.textContent = "Zobrazit originál";
    link.appendChild(label);

    thumbWrap.appendChild(link);
  }

  const saveBtn = card.querySelector(".js-save-btn");
  const discardBtn = card.querySelector(".js-discard-btn");

  saveBtn.addEventListener("click", () => saveReviewCard(card).then(() => updateBulkReviewActionsVisibility()));

  discardBtn.addEventListener("click", () => {
    revokeCardThumb(card);
    cardMeta.delete(card);
    card.remove();
    updateBulkReviewActionsVisibility();
  });

  reviewCards.appendChild(node);
  updateBulkReviewActionsVisibility();
}

saveAllBtn.addEventListener("click", async () => {
  saveAllBtn.disabled = true;
  const cards = Array.from(reviewCards.querySelectorAll(".result-card")).filter(
    (card) => !card.classList.contains("is-saved")
  );
  for (const card of cards) {
    await saveReviewCard(card);
  }
  saveAllBtn.disabled = false;
  updateBulkReviewActionsVisibility();
});

uploadMoreBtn.addEventListener("click", () => {
  reviewCards.querySelectorAll(".result-card").forEach((card) => {
    revokeCardThumb(card);
    cardMeta.delete(card);
  });
  reviewCards.innerHTML = "";
  bulkSaveLog.innerHTML = "";
  updateBulkReviewActionsVisibility();

  selectedFiles = [];
  fileInput.value = "";
  cameraInput.value = "";
  renderStagedFiles();
  setStatus(statusEl, "", "");
  progressWrap.style.display = "none";
});

// ---------- Invoices view: filters + table ----------

const filterQ = document.getElementById("filter-q");
const filterSupplier = document.getElementById("filter-supplier");
const filterMena = document.getElementById("filter-mena");
const filterDateFrom = document.getElementById("filter-date-from");
const filterDateTo = document.getElementById("filter-date-to");
const filterResetBtn = document.getElementById("filter-reset-btn");
const filterSearchBtn = document.getElementById("filter-search-btn");
const exportCsvLink = document.getElementById("export-csv-link");
const invoicesTbody = document.getElementById("invoices-tbody");
const deleteAllBtn = document.getElementById("delete-all-btn");
const presetThisMonthBtn = document.getElementById("preset-this-month-btn");
const presetLastMonthBtn = document.getElementById("preset-last-month-btn");
const presetThisYearBtn = document.getElementById("preset-this-year-btn");
const invoiceSummaryEl = document.getElementById("invoice-summary");

function currentFilterParams() {
  const params = new URLSearchParams();
  if (filterQ.value) params.set("q", filterQ.value);
  if (filterSupplier.value) params.set("supplier", filterSupplier.value);
  if (filterMena.value) params.set("mena", filterMena.value);
  if (filterDateFrom.value) params.set("date_from", filterDateFrom.value);
  if (filterDateTo.value) params.set("date_to", filterDateTo.value);
  return params;
}

function updateExportLink() {
  const params = currentFilterParams();
  const qs = params.toString();
  exportCsvLink.href = "/api/invoices/export.csv" + (qs ? "?" + qs : "");
}

[filterQ, filterSupplier, filterMena, filterDateFrom, filterDateTo].forEach((el) => {
  el.addEventListener("input", () => {
    updateExportLink();
    loadInvoices();
  });
});

// Native <input type="date"> doesn't reliably fire "input" while typing a
// date segment-by-segment (day/month/year) with the keyboard — some
// browsers only commit the value on blur, via "change". Listen for that too
// so a typed date gets applied as soon as it's valid, and additionally
// handle Enter explicitly so it always applies whatever is currently in the
// field (matching picking a date from the calendar popup, which already
// works via the "input" listener above).
[filterDateFrom, filterDateTo].forEach((el) => {
  el.addEventListener("change", () => {
    updateExportLink();
    loadInvoices();
  });
  el.addEventListener("keydown", (e) => {
    if (e.key !== "Enter") return;
    e.preventDefault();
    updateExportLink();
    loadInvoices();
    el.blur();
  });
});

// The free-text search starts collapsed to just the circular icon (matching
// the reference design) and expands into a pill with the text input when
// the user means to use it — clicked, focused, or already holding a value
// (e.g. after a page reload) — collapsing back once it's empty and unfocused.
const filterbarSearch = document.getElementById("filterbar-search");
function setSearchExpanded(expanded) {
  if (filterbarSearch) filterbarSearch.classList.toggle("is-active", expanded);
}
if (filterSearchBtn) {
  filterSearchBtn.addEventListener("click", () => {
    if (filterbarSearch && !filterbarSearch.classList.contains("is-active")) {
      setSearchExpanded(true);
      filterQ.focus();
      return;
    }
    updateExportLink();
    loadInvoices();
  });
}
filterQ.addEventListener("focus", () => setSearchExpanded(true));
filterQ.addEventListener("blur", () => {
  if (!filterQ.value) setSearchExpanded(false);
});
if (filterQ.value) setSearchExpanded(true);

// Native <details> has no built-in click-outside-to-close behavior, so the
// "Filtrovat dle" panel otherwise stays open until its own <summary> is
// clicked again. Close it on any outside click while it's open; clicks
// inside it (the summary toggle itself, or its filter fields) are left
// alone via the closest() containment check.
document.addEventListener("click", (e) => {
  document.querySelectorAll("details.filterbar-more[open]").forEach((details) => {
    if (!details.contains(e.target)) {
      details.removeAttribute("open");
    }
  });
});

filterResetBtn.addEventListener("click", () => {
  filterQ.value = "";
  filterSupplier.value = "";
  filterMena.value = "";
  filterDateFrom.value = "";
  filterDateTo.value = "";
  setSearchExpanded(false);
  updateExportLink();
  loadInvoices();
});

function toIsoDate(d) {
  const year = d.getFullYear();
  const month = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function applyDateRangePreset(from, to) {
  filterDateFrom.value = toIsoDate(from);
  filterDateTo.value = toIsoDate(to);
  updateExportLink();
  loadInvoices();
}

presetThisMonthBtn.addEventListener("click", () => {
  const now = new Date();
  const from = new Date(now.getFullYear(), now.getMonth(), 1);
  const to = new Date(now.getFullYear(), now.getMonth() + 1, 0);
  applyDateRangePreset(from, to);
});

presetLastMonthBtn.addEventListener("click", () => {
  const now = new Date();
  const from = new Date(now.getFullYear(), now.getMonth() - 1, 1);
  const to = new Date(now.getFullYear(), now.getMonth(), 0);
  applyDateRangePreset(from, to);
});

presetThisYearBtn.addEventListener("click", () => {
  const now = new Date();
  const from = new Date(now.getFullYear(), 0, 1);
  const to = new Date(now.getFullYear(), 11, 31);
  applyDateRangePreset(from, to);
});

function formatCzk(value) {
  if (value === null || value === undefined) return "—";
  return Number(value).toLocaleString("cs-CZ", { maximumFractionDigits: 2 });
}

function formatDph(value) {
  if (value === null || value === undefined || value === "") return "—";
  return formatCzk(value);
}

// Flag emoji per currency code, purely decorative (quick visual scan aid,
// same idea as ČNB's exchange-rate table) — unknown currencies fall back to
// a neutral money icon rather than showing nothing.
const CURRENCY_FLAGS = {
  CZK: "🇨🇿",
  EUR: "🇪🇺",
  USD: "🇺🇸",
  GBP: "🇬🇧",
  CHF: "🇨🇭",
  PLN: "🇵🇱",
  HUF: "🇭🇺",
  JPY: "🇯🇵",
  CNY: "🇨🇳",
  CAD: "🇨🇦",
  AUD: "🇦🇺",
  SEK: "🇸🇪",
  NOK: "🇳🇴",
  DKK: "🇩🇰",
};
function currencyFlag(mena) {
  return CURRENCY_FLAGS[mena] || "💱";
}

function renderInvoiceSummary(invoices) {
  const groups = new Map();
  for (const inv of invoices) {
    const mena = inv.mena || "?";
    if (!groups.has(mena)) {
      groups.set(mena, { gross: 0, dph: 0, count: 0, dphCount: 0 });
    }
    const g = groups.get(mena);
    g.count += 1;
    if (inv.castka !== null && inv.castka !== undefined && inv.castka !== "") {
      g.gross += Number(inv.castka);
    }
    if (inv.castka_dph !== null && inv.castka_dph !== undefined && inv.castka_dph !== "") {
      g.dph += Number(inv.castka_dph);
      g.dphCount += 1;
    }
  }

  invoiceSummaryEl.innerHTML = "";

  if (!groups.size) {
    invoiceSummaryEl.innerHTML = `<div class="invoice-summary-item"><span class="invoice-summary-label">Celkem</span><span class="invoice-summary-value">—</span></div>`;
    return;
  }

  // CZK leads (it's the home currency — the one the dashboard/FX view is
  // blended into) and gets the prominent styling; everything else follows
  // in alphabetical order, styled smaller/secondary.
  const sortedMeny = Array.from(groups.keys()).sort((a, b) => {
    if (a === "CZK") return -1;
    if (b === "CZK") return 1;
    return a.localeCompare(b);
  });

  for (const mena of sortedMeny) {
    const g = groups.get(mena);
    // Not every invoice has a recorded DPH value (older records predate DPH
    // tracking, or genuinely have no VAT line). Sum whatever DPH IS known
    // rather than blanking the whole total just because some invoices lack
    // it — an invoice with unknown DPH simply contributes its full amount
    // toward "bez DPH", same as it already does toward "s DPH".
    const bezDphText = g.count ? formatCzk(g.gross - g.dph) : "—";
    const dphText = g.dphCount ? formatCzk(g.dph) : "—";
    const grossText = formatCzk(g.gross);
    const isPrimary = mena === "CZK";

    const group = document.createElement("div");
    group.className = "invoice-summary-currency" + (isPrimary ? " invoice-summary-currency--primary" : " invoice-summary-currency--secondary");
    group.innerHTML = `
      <span class="invoice-summary-flag" aria-hidden="true">${currencyFlag(mena)}</span>
      <div class="invoice-summary-item">
        <span class="invoice-summary-label">${escapeHtml(mena)} Základ</span>
        <span class="invoice-summary-value">${bezDphText}</span>
      </div>
      <div class="invoice-summary-item">
        <span class="invoice-summary-label">${escapeHtml(mena)} DPH</span>
        <span class="invoice-summary-value">${dphText}</span>
      </div>
      <div class="invoice-summary-item">
        <span class="invoice-summary-label">${escapeHtml(mena)} Celkem</span>
        <span class="invoice-summary-value">${grossText} ${escapeHtml(mena)}</span>
      </div>
    `;
    invoiceSummaryEl.appendChild(group);
  }
}

async function loadInvoices() {
  const params = currentFilterParams();
  const qs = params.toString();
  const res = await apiFetch("/api/invoices" + (qs ? "?" + qs : ""));
  const data = await res.json();
  invoicesTbody.innerHTML = "";

  renderInvoiceSummary(data.invoices);

  if (!data.invoices.length) {
    invoicesTbody.innerHTML = `<tr class="empty-row"><td colspan="7">Žádné faktury neodpovídají zvoleným filtrům.</td></tr>`;
    return;
  }

  for (const inv of data.invoices) {
    const tr = document.createElement("tr");
    tr.className = "invoice-row";
    const dzp = inv.datum_zdanitelneho_plneni || inv.datum_vystaveni;

    const hasDph = inv.castka_dph !== null && inv.castka_dph !== undefined && inv.castka_dph !== "";
    const hasCastka = inv.castka !== null && inv.castka !== undefined && inv.castka !== "";
    // Základ is derivable from castka alone when DPH is unknown (it just
    // equals the full amount) — only fall through to "—" when castka
    // itself is unknown, not whenever DPH happens to be null.
    const bezDph = hasCastka ? Number(inv.castka) - (hasDph ? Number(inv.castka_dph) : 0) : null;

    const hasCzk = inv.castka_czk !== null && inv.castka_czk !== undefined && inv.castka_czk !== "";
    let czkTitle = "";
    if (hasCzk) {
      if (inv.mena === "CZK") {
        czkTitle = "CZK, bez přepočtu";
      } else if (Number(inv.castka)) {
        const rate = Number(inv.castka_czk) / Number(inv.castka);
        czkTitle = `Kurz ČNB k datu vystavení: 1 ${inv.mena} = ${rate.toLocaleString("cs-CZ", { maximumFractionDigits: 4 })} Kč`;
      } else {
        czkTitle = "kurz nedostupný";
      }
    }

    tr.innerHTML = `
      <td class="expand-cell"><button type="button" class="expand-toggle" data-id="${inv.id}" aria-expanded="false" title="Zobrazit detail">&#9656;</button></td>
      <td data-label="Datum zdanitelného plnění">${escapeHtml(dzp)}</td>
      <td data-label="Dodavatel">${escapeHtml(inv.dodavatel_nazev)}</td>
      <td data-label="Základ">${bezDph !== null ? formatCzk(bezDph) + " " + escapeHtml(inv.mena) : "—"}</td>
      <td data-label="DPH">${formatDph(inv.castka_dph)}</td>
      <td data-label="Celkem">${formatCzk(inv.castka)} ${escapeHtml(inv.mena)}</td>
      <td data-label="Kč (ekv.)"${czkTitle ? ` title="${escapeHtml(czkTitle)}"` : ""}>${hasCzk ? formatCzk(inv.castka_czk) + " Kč" : "—"}</td>
    `;
    invoicesTbody.appendChild(tr);

    const detailTr = document.createElement("tr");
    detailTr.className = "invoice-detail-row";
    detailTr.hidden = true;
    const detailTd = document.createElement("td");
    detailTd.colSpan = 7;
    detailTd.innerHTML = `
      <div class="invoice-detail">
        <div class="invoice-detail-row-item">
          <span class="invoice-detail-label">Popis</span>
          <span class="invoice-detail-value">${escapeHtml(inv.popis) || "—"}</span>
        </div>
        <div class="invoice-detail-grid">
          <div class="invoice-detail-row-item">
            <span class="invoice-detail-label">Dodavatel IČO</span>
            <span class="invoice-detail-value">${escapeHtml(inv.dodavatel_ico) || "—"}</span>
          </div>
          <div class="invoice-detail-row-item">
            <span class="invoice-detail-label">Dodavatel DIČ</span>
            <span class="invoice-detail-value">${escapeHtml(inv.dodavatel_dic) || "—"}</span>
          </div>
          <div class="invoice-detail-row-item">
            <span class="invoice-detail-label">Odběratel</span>
            <span class="invoice-detail-value">${escapeHtml(inv.odberatel_nazev) || "—"}</span>
          </div>
          <div class="invoice-detail-row-item">
            <span class="invoice-detail-label">Odběratel IČO</span>
            <span class="invoice-detail-value">${escapeHtml(inv.odberatel_ico) || "—"}</span>
          </div>
          <div class="invoice-detail-row-item">
            <span class="invoice-detail-label">Odběratel DIČ</span>
            <span class="invoice-detail-value">${escapeHtml(inv.odberatel_dic) || "—"}</span>
          </div>
          <div class="invoice-detail-row-item">
            <span class="invoice-detail-label">Variabilní symbol</span>
            <span class="invoice-detail-value">${escapeHtml(inv.variabilni_symbol) || "—"}</span>
          </div>
          <div class="invoice-detail-row-item">
            <span class="invoice-detail-label">Jazyk</span>
            <span class="invoice-detail-value">${escapeHtml(inv.jazyk) || "—"}</span>
          </div>
          <div class="invoice-detail-row-item">
            <span class="invoice-detail-label">Datum vystavení</span>
            <span class="invoice-detail-value">${escapeHtml(inv.datum_vystaveni) || "—"}</span>
          </div>
          <div class="invoice-detail-row-item">
            <span class="invoice-detail-label">Datum splatnosti</span>
            <span class="invoice-detail-value">${escapeHtml(inv.datum_splatnosti) || "—"}</span>
          </div>
        </div>
        <div class="invoice-detail-actions">
          <a class="btn btn-secondary btn-small" href="/api/invoices/${inv.id}/document" target="_blank" rel="noopener">Zobrazit originál</a>
          <button type="button" class="btn btn-secondary btn-small js-edit-invoice-btn" data-id="${inv.id}">Upravit</button>
          <button type="button" class="btn btn-danger btn-small btn-quiet-danger js-delete-invoice-btn" data-id="${inv.id}">Smazat</button>
        </div>
      </div>
    `;
    detailTr.appendChild(detailTd);
    invoicesTbody.appendChild(detailTr);

    detailTd.querySelector(".js-edit-invoice-btn").addEventListener("click", (e) => {
      e.stopPropagation();
      openEditInvoiceModal(inv);
    });
    detailTd.querySelector(".js-delete-invoice-btn").addEventListener("click", (e) => {
      e.stopPropagation();
      openConfirmModal({
        title: "Opravdu smazat tuto fakturu?",
        body: "Tuto akci nelze vrátit zpět.",
        confirmLabel: "Smazat",
        onConfirm: async () => {
          const res = await apiFetch(`/api/invoices/${inv.id}`, { method: "DELETE" });
          if (res.ok) {
            showToast("Faktura smazána.", "ok");
          } else {
            const data = await res.json().catch(() => ({}));
            showToast(data.error || "Smazání se nezdařilo.", "error");
          }
          loadSuppliersIntoFilter();
          loadInvoices();
          loadSuppliers();
        },
      });
    });
  }

  function toggleInvoiceRow(row) {
    const btn = row.querySelector(".expand-toggle");
    const detailRow = row.nextElementSibling;
    if (!detailRow || !detailRow.classList.contains("invoice-detail-row")) return;
    const expanded = btn.getAttribute("aria-expanded") === "true";
    detailRow.hidden = expanded;
    btn.setAttribute("aria-expanded", String(!expanded));
    btn.innerHTML = expanded ? "&#9656;" : "&#9662;";
    row.classList.toggle("expanded", !expanded);
    animateDetailEntry(detailRow, expanded);
  }

  invoicesTbody.querySelectorAll(".expand-toggle").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      toggleInvoiceRow(btn.closest("tr"));
    });
  });

  invoicesTbody.querySelectorAll(".invoice-row").forEach((row) => {
    row.addEventListener("click", (e) => {
      if (e.target.closest(".invoice-detail-row") || e.target.closest("a")) return;
      toggleInvoiceRow(row);
    });
  });
}

// ---------- Invoices view: edit modal ----------

const editModal = document.getElementById("edit-modal");
const editModalCancel = document.getElementById("edit-modal-cancel");
const editModalSave = document.getElementById("edit-modal-save");
const editModalStatus = document.getElementById("edit-modal-status");
const editDodNazev = document.getElementById("edit-dod-nazev");
const editDodIco = document.getElementById("edit-dod-ico");
const editDodDic = document.getElementById("edit-dod-dic");
const editOdbNazev = document.getElementById("edit-odb-nazev");
const editOdbIco = document.getElementById("edit-odb-ico");
const editOdbDic = document.getElementById("edit-odb-dic");
const editZaklad = document.getElementById("edit-zaklad");
const editCastkaDph = document.getElementById("edit-castka-dph");
const editCastka = document.getElementById("edit-castka");
const editMena = document.getElementById("edit-mena");
const editVystaveni = document.getElementById("edit-vystaveni");
const editSplatnost = document.getElementById("edit-splatnost");
const editDzp = document.getElementById("edit-dzp");
const editVs = document.getElementById("edit-vs");
const editJazyk = document.getElementById("edit-jazyk");
const editPopis = document.getElementById("edit-popis");

let editingInvoice = null;

function recomputeEditCelkem() {
  const zaklad = parseFloat(editZaklad.value) || 0;
  const dph = parseFloat(editCastkaDph.value) || 0;
  editCastka.value = (zaklad + dph).toFixed(2);
}
editZaklad.addEventListener("input", recomputeEditCelkem);
editCastkaDph.addEventListener("input", recomputeEditCelkem);

function openEditInvoiceModal(inv) {
  if (!editModal) return;
  editingInvoice = inv;
  setStatus(editModalStatus, "", "");

  editDodNazev.value = inv.dodavatel_nazev || "";
  editDodIco.value = inv.dodavatel_ico || "";
  editDodDic.value = inv.dodavatel_dic || "";
  editOdbNazev.value = inv.odberatel_nazev || "";
  editOdbIco.value = inv.odberatel_ico || "";
  editOdbDic.value = inv.odberatel_dic || "";

  const totalVal = parseFloat(inv.castka) || 0;
  const dphVal = inv.castka_dph === null || inv.castka_dph === undefined || inv.castka_dph === "" ? null : parseFloat(inv.castka_dph);
  editZaklad.value = totalVal - (dphVal || 0);
  editCastkaDph.value = dphVal ?? "";
  editCastka.value = totalVal;

  editMena.value = inv.mena || "";
  editVystaveni.value = inv.datum_vystaveni || "";
  editSplatnost.value = inv.datum_splatnosti || "";
  editDzp.value = inv.datum_zdanitelneho_plneni || "";
  editVs.value = inv.variabilni_symbol || "";
  editJazyk.value = inv.jazyk || "";
  editPopis.value = inv.popis || "";

  editModal.hidden = false;
  requestAnimationFrame(() => editModal.classList.add("open"));
}

function closeEditInvoiceModal() {
  if (!editModal) return;
  editModal.classList.remove("open");
  editModal.hidden = true;
  editingInvoice = null;
}

if (editModalCancel) editModalCancel.addEventListener("click", closeEditInvoiceModal);
if (editModal) {
  editModal.addEventListener("click", (e) => {
    if (e.target === editModal) closeEditInvoiceModal();
  });
}
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && editModal && !editModal.hidden) closeEditInvoiceModal();
});

if (editModalSave) {
  editModalSave.addEventListener("click", async () => {
    if (!editingInvoice) return;
    const zaklad = parseFloat(editZaklad.value) || 0;
    const dph = parseFloat(editCastkaDph.value) || 0;

    editModalSave.disabled = true;
    setStatus(editModalStatus, "Ukládám…", "loading");

    const payload = {
      invoice_id: editingInvoice.id,
      original_filename: editingInvoice.original_filename,
      stored_filename: editingInvoice.stored_filename,
      raw_text: editingInvoice.raw_text || "",
      extraction_method: editingInvoice.extraction_method,
      fields: {
        dodavatel: { nazev: editDodNazev.value, ico: editDodIco.value, dic: editDodDic.value },
        odberatel: { nazev: editOdbNazev.value, ico: editOdbIco.value, dic: editOdbDic.value },
        castka: zaklad + dph,
        mena: editMena.value,
        datum_vystaveni: editVystaveni.value,
        datum_splatnosti: editSplatnost.value,
        variabilni_symbol: editVs.value,
        jazyk: editJazyk.value,
        popis: editPopis.value,
        castka_dph: parseFloat(editCastkaDph.value) || null,
        datum_zdanitelneho_plneni: editDzp.value || "",
        extraction_status: editingInvoice.extraction_status || "ok",
        extraction_note: editingInvoice.extraction_note || "",
      },
    };

    try {
      const res = await apiFetch("/api/save", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) {
        setStatus(editModalStatus, data.error || "Uložení selhalo.", "error");
        showToast(data.error || "Uložení selhalo.", "error");
        editModalSave.disabled = false;
        return;
      }
      showToast("Faktura upravena.", "ok");
      editModalSave.disabled = false;
      closeEditInvoiceModal();
      loadSuppliersIntoFilter();
      loadInvoices();
      loadSuppliers();
    } catch (err) {
      setStatus(editModalStatus, "Chyba sítě: " + err.message, "error");
      showToast("Chyba sítě: " + err.message, "error");
      editModalSave.disabled = false;
    }
  });
}

deleteAllBtn.addEventListener("click", () => {
  openConfirmModal({
    title: "Opravdu smazat všechny uložené faktury?",
    body: "Tuto akci nelze vrátit zpět.",
    confirmLabel: "Smazat",
    onConfirm: async () => {
      await apiFetch("/api/invoices/delete_all", { method: "POST" });
      loadSuppliersIntoFilter();
      loadInvoices();
      loadSuppliers();
    },
  });
});

async function loadSuppliersIntoFilter() {
  const res = await apiFetch("/api/suppliers");
  const data = await res.json();
  const current = filterSupplier.value;
  filterSupplier.innerHTML = '<option value="">Všichni</option>';
  for (const s of data.suppliers) {
    const opt = document.createElement("option");
    opt.value = s.id;
    opt.textContent = `${s.nazev || "(bez názvu)"} (${s.invoice_count})`;
    filterSupplier.appendChild(opt);
  }
  filterSupplier.value = current;

  const currencies = new Set();
  const res2 = await apiFetch("/api/dashboard");
  const dash = await res2.json();
  dash.by_currency.forEach((row) => { if (row.mena) currencies.add(row.mena); });
  const currentMena = filterMena.value;
  filterMena.innerHTML = '<option value="">Všechny</option>';
  for (const mena of currencies) {
    const opt = document.createElement("option");
    opt.value = mena;
    opt.textContent = mena;
    filterMena.appendChild(opt);
  }
  filterMena.value = currentMena;
}

// ---------- Suppliers view ----------

const suppliersTbody = document.getElementById("suppliers-tbody");

async function loadSuppliers() {
  const res = await apiFetch("/api/suppliers");
  const data = await res.json();
  suppliersTbody.innerHTML = "";

  if (!data.suppliers.length) {
    suppliersTbody.innerHTML = `<tr class="empty-row"><td colspan="6">Zatím žádní dodavatelé — uložte první fakturu.</td></tr>`;
    return;
  }

  for (const s of data.suppliers) {
    const tr = document.createElement("tr");
    tr.className = "invoice-row";
    const hasDph = s.celkem_dph !== null && s.celkem_dph !== undefined;
    const bezDph = hasDph ? Number(s.celkem) - Number(s.celkem_dph) : null;
    tr.innerHTML = `
      <td class="expand-cell"><button type="button" class="expand-toggle" data-id="${s.id}" aria-expanded="false" title="Zobrazit detaily">&#9656;</button></td>
      <td data-label="Název">${escapeHtml(s.nazev)}</td>
      <td data-label="Základ">${bezDph !== null ? formatCzk(bezDph) + " Kč" : "—"}</td>
      <td class="dph-positive" data-label="DPH">${hasDph ? formatCzk(s.celkem_dph) + " Kč" : "—"}</td>
      <td data-label="Celkem">${s.celkem !== null && s.celkem !== undefined ? formatCzk(s.celkem) + " Kč" : "—"}</td>
      <td data-label="Počet faktur">${s.invoice_count}</td>
    `;
    suppliersTbody.appendChild(tr);

    const detailTr = document.createElement("tr");
    detailTr.className = "invoice-detail-row";
    detailTr.hidden = true;
    const detailTd = document.createElement("td");
    detailTd.colSpan = 6;
    detailTd.innerHTML = `
      <div class="invoice-detail">
        <div class="invoice-detail-grid">
          <div class="invoice-detail-row-item">
            <span class="invoice-detail-label">IČO</span>
            <span class="invoice-detail-value">${escapeHtml(s.ico) || "—"}</span>
          </div>
          <div class="invoice-detail-row-item">
            <span class="invoice-detail-label">DIČ</span>
            <span class="invoice-detail-value">${escapeHtml(s.dic) || "—"}</span>
          </div>
          <div class="invoice-detail-row-item">
            <span class="invoice-detail-label">První faktura</span>
            <span class="invoice-detail-value">${s.first_seen ? new Date(s.first_seen).toLocaleDateString("cs-CZ") : "—"}</span>
          </div>
          <div class="invoice-detail-row-item">
            <span class="invoice-detail-label">Poslední faktura</span>
            <span class="invoice-detail-value">${s.last_seen ? new Date(s.last_seen).toLocaleDateString("cs-CZ") : "—"}</span>
          </div>
        </div>
      </div>
    `;
    detailTr.appendChild(detailTd);
    suppliersTbody.appendChild(detailTr);
  }

  suppliersTbody.querySelectorAll(".expand-toggle").forEach((btn) => {
    btn.addEventListener("click", () => {
      const row = btn.closest("tr");
      const detailRow = row.nextElementSibling;
      if (!detailRow || !detailRow.classList.contains("invoice-detail-row")) return;
      const expanded = btn.getAttribute("aria-expanded") === "true";
      detailRow.hidden = expanded;
      btn.setAttribute("aria-expanded", String(!expanded));
      btn.innerHTML = expanded ? "&#9656;" : "&#9662;";
      row.classList.toggle("expanded", !expanded);
      animateDetailEntry(detailRow, expanded);
    });
  });
}

// ---------- Dashboard view ----------

const dashboardStats = document.getElementById("dashboard-stats");
const dashboardMonthCzkTbody = document.getElementById("dashboard-month-czk-tbody");
const dashboardMonthYearSelect = document.getElementById("dashboard-month-year-select");
const dashboardCurrencyTbody = document.getElementById("dashboard-currency-tbody");
const dashboardSupplierChartCanvas = document.getElementById("dashboard-supplier-chart");
const dashboardSupplierLegend = document.getElementById("dashboard-supplier-legend");
const dashboardPresetThisMonthBtn = document.getElementById("dashboard-preset-this-month-btn");
const dashboardPresetLastMonthBtn = document.getElementById("dashboard-preset-last-month-btn");
const dashboardPresetThisYearBtn = document.getElementById("dashboard-preset-this-year-btn");
const dashboardPresetAllTimeBtn = document.getElementById("dashboard-preset-all-time-btn");
const dashboardCurrencyPresetThisMonthBtn = document.getElementById("dashboard-currency-preset-this-month-btn");
const dashboardCurrencyPresetLastMonthBtn = document.getElementById("dashboard-currency-preset-last-month-btn");
const dashboardCurrencyPresetThisYearBtn = document.getElementById("dashboard-currency-preset-this-year-btn");
const dashboardCurrencyPresetAllTimeBtn = document.getElementById("dashboard-currency-preset-all-time-btn");

let dashboardSupplierRange = { date_from: "", date_to: "" };
let dashboardSupplierChart = null;
let dashboardCurrencyRange = { date_from: "", date_to: "" };
let dashboardMonthData = [];

const MONTH_NAMES_CS = [
  "Leden", "Únor", "Březen", "Duben", "Květen", "Červen",
  "Červenec", "Srpen", "Září", "Říjen", "Listopad", "Prosinec",
];

const SUPPLIER_CHART_COLORS = [
  "#4f6df5", "#f5a623", "#2bb673", "#e5484d", "#9b59f6",
  "#17a2b8", "#d4a017", "#ff7f50", "#6c757d", "#20c997",
];
const SUPPLIER_OTHERS_COLOR = "#9ca3af";

function dashboardSupplierParams() {
  const params = new URLSearchParams();
  if (dashboardSupplierRange.date_from) params.set("date_from", dashboardSupplierRange.date_from);
  if (dashboardSupplierRange.date_to) params.set("date_to", dashboardSupplierRange.date_to);
  return params;
}

function dashboardCurrencyParams() {
  const params = new URLSearchParams();
  if (dashboardCurrencyRange.date_from) params.set("date_from", dashboardCurrencyRange.date_from);
  if (dashboardCurrencyRange.date_to) params.set("date_to", dashboardCurrencyRange.date_to);
  return params;
}

function renderSupplierChart(bySupplier) {
  const totals = new Map();
  for (const row of bySupplier) {
    const name = row.supplier_nazev || "(neznámý)";
    const prev = totals.get(name) || { total: 0, invoice_count: 0 };
    prev.total += row.total;
    prev.invoice_count += row.invoice_count || 0;
    totals.set(name, prev);
  }
  const sorted = [...totals.entries()].sort((a, b) => b[1].total - a[1].total);
  const grandTotal = sorted.reduce((sum, [, v]) => sum + v.total, 0);

  const kept = [];
  let othersTotal = 0;
  let othersCount = 0;
  for (const [name, v] of sorted) {
    const share = grandTotal > 0 ? v.total / grandTotal : 0;
    if (share >= 0.05) {
      kept.push({ name, total: v.total, invoice_count: v.invoice_count });
    } else {
      othersTotal += v.total;
      othersCount += v.invoice_count;
    }
  }
  if (othersTotal > 0 || othersCount > 0) {
    kept.push({ name: "Ostatní", total: othersTotal, invoice_count: othersCount, isOthers: true });
  }

  const labels = kept.map((e) => e.name);
  const values = kept.map((e) => e.total);
  const colors = kept.map((e, i) => (e.isOthers ? SUPPLIER_OTHERS_COLOR : SUPPLIER_CHART_COLORS[i % SUPPLIER_CHART_COLORS.length]));

  dashboardSupplierLegend.innerHTML = kept.length
    ? kept
        .map(
          (e, i) => `
      <li>
        <span class="supplier-legend-swatch" style="background-color: ${colors[i]}"></span>
        <span class="supplier-legend-name">${escapeHtml(e.name)}</span>
        <span class="supplier-legend-amount">${formatCzk(e.total)}</span>
        <span class="supplier-legend-count">${e.invoice_count}×</span>
      </li>`
        )
        .join("")
    : `<li>Zatím žádná data.</li>`;

  if (dashboardSupplierChart) {
    dashboardSupplierChart.data.labels = labels;
    dashboardSupplierChart.data.datasets[0].data = values;
    dashboardSupplierChart.data.datasets[0].backgroundColor = colors;
    dashboardSupplierChart.update();
    return;
  }

  dashboardSupplierChart = new Chart(dashboardSupplierChartCanvas, {
    type: "doughnut",
    data: {
      labels,
      datasets: [
        {
          data: values,
          backgroundColor: colors,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { display: false },
        tooltip: {
          callbacks: {
            label: (ctx) => `${ctx.label}: ${formatCzk(ctx.parsed)}`,
          },
        },
      },
    },
  });
}

async function loadDashboardSupplierChart() {
  const res = await apiFetch("/api/dashboard?" + dashboardSupplierParams().toString());
  const dash = await res.json();
  renderSupplierChart(dash.by_supplier);
}

function setDashboardSupplierRange(from, to) {
  dashboardSupplierRange = { date_from: from ? toIsoDate(from) : "", date_to: to ? toIsoDate(to) : "" };
  loadDashboardSupplierChart();
}

dashboardPresetThisMonthBtn.addEventListener("click", () => {
  const now = new Date();
  setDashboardSupplierRange(new Date(now.getFullYear(), now.getMonth(), 1), new Date(now.getFullYear(), now.getMonth() + 1, 0));
});

dashboardPresetLastMonthBtn.addEventListener("click", () => {
  const now = new Date();
  setDashboardSupplierRange(new Date(now.getFullYear(), now.getMonth() - 1, 1), new Date(now.getFullYear(), now.getMonth(), 0));
});

dashboardPresetThisYearBtn.addEventListener("click", () => {
  const now = new Date();
  setDashboardSupplierRange(new Date(now.getFullYear(), 0, 1), new Date(now.getFullYear(), 11, 31));
});

dashboardPresetAllTimeBtn.addEventListener("click", () => {
  setDashboardSupplierRange(null, null);
});

function renderDashboardCurrencyTable(byCurrency) {
  dashboardCurrencyTbody.innerHTML = byCurrency.length
    ? byCurrency
        .map(
          (row) =>
            `<tr><td data-label="Měna">${escapeHtml(row.mena) || "—"}</td><td data-label="Celkem">${formatCzk(row.total)}</td><td data-label="Faktur">${row.invoice_count}</td></tr>`
        )
        .join("")
    : `<tr class="empty-row"><td colspan="3">Zatím žádná data.</td></tr>`;
}

async function loadDashboardCurrencyTable() {
  const res = await apiFetch("/api/dashboard?" + dashboardCurrencyParams().toString());
  const dash = await res.json();
  renderDashboardCurrencyTable(dash.by_currency);
}

function setDashboardCurrencyRange(from, to) {
  dashboardCurrencyRange = { date_from: from ? toIsoDate(from) : "", date_to: to ? toIsoDate(to) : "" };
  loadDashboardCurrencyTable();
}

dashboardCurrencyPresetThisMonthBtn.addEventListener("click", () => {
  const now = new Date();
  setDashboardCurrencyRange(new Date(now.getFullYear(), now.getMonth(), 1), new Date(now.getFullYear(), now.getMonth() + 1, 0));
});

dashboardCurrencyPresetLastMonthBtn.addEventListener("click", () => {
  const now = new Date();
  setDashboardCurrencyRange(new Date(now.getFullYear(), now.getMonth() - 1, 1), new Date(now.getFullYear(), now.getMonth(), 0));
});

dashboardCurrencyPresetThisYearBtn.addEventListener("click", () => {
  const now = new Date();
  setDashboardCurrencyRange(new Date(now.getFullYear(), 0, 1), new Date(now.getFullYear(), 11, 31));
});

dashboardCurrencyPresetAllTimeBtn.addEventListener("click", () => {
  setDashboardCurrencyRange(null, null);
});

function renderDashboardMonthTable(selectedYear) {
  const rows = selectedYear === "all" ? dashboardMonthData : dashboardMonthData.filter((row) => row.month.slice(0, 4) === selectedYear);

  dashboardMonthCzkTbody.innerHTML = rows.length
    ? rows
        .map((row) => {
          const [yearStr, monthStr] = row.month.split("-");
          const monthIdx = parseInt(monthStr, 10) - 1;
          const monthLabel = MONTH_NAMES_CS[monthIdx] ? `${MONTH_NAMES_CS[monthIdx]} ${yearStr}` : row.month;
          const hasDph = row.total_dph !== null && row.total_dph !== undefined;
          const bezDphText = hasDph ? formatCzk(row.total_czk - row.total_dph) : "—";
          const dphText = hasDph ? formatCzk(row.total_dph) : "—";
          const grossText = formatCzk(row.total_czk);
          return `<tr><td data-label="Měsíc">${escapeHtml(monthLabel)}</td><td data-label="Základ">${bezDphText}</td><td data-label="DPH">${dphText}</td><td data-label="Celkem">${grossText}</td></tr>`;
        })
        .join("")
    : `<tr class="empty-row"><td colspan="4">Zatím žádná data.</td></tr>`;
}

function populateDashboardMonthYearSelect() {
  const years = [...new Set(dashboardMonthData.map((row) => row.month.slice(0, 4)))].sort((a, b) => b.localeCompare(a));
  const defaultYear = years.length ? years[0] : "all";
  dashboardMonthYearSelect.innerHTML =
    `<option value="all">Všechny roky</option>` + years.map((y) => `<option value="${y}">${y}</option>`).join("");
  dashboardMonthYearSelect.value = defaultYear;
  return defaultYear;
}

dashboardMonthYearSelect.addEventListener("change", () => {
  renderDashboardMonthTable(dashboardMonthYearSelect.value);
});

async function loadDashboard() {
  const [dashRes, suppliersRes] = await Promise.all([
    apiFetch("/api/dashboard?" + dashboardSupplierParams().toString()),
    apiFetch("/api/suppliers"),
  ]);
  const dash = await dashRes.json();
  const suppliers = await suppliersRes.json();

  const totalInvoices = dash.by_currency.reduce((sum, row) => sum + row.invoice_count, 0);

  dashboardStats.innerHTML = `
    <div class="stat-card">
      <div class="stat-label">Celkem faktur</div>
      <div class="stat-value" data-stat="total-invoices">0</div>
    </div>
    <div class="stat-card">
      <div class="stat-label">Dodavatelé</div>
      <div class="stat-value" data-stat="total-suppliers">0</div>
    </div>
  `;
  animateCountUp(dashboardStats.querySelector('[data-stat="total-invoices"]'), totalInvoices);
  animateCountUp(dashboardStats.querySelector('[data-stat="total-suppliers"]'), suppliers.suppliers.length);

  dashboardMonthData = dash.by_month_czk;
  const defaultYear = populateDashboardMonthYearSelect();
  renderDashboardMonthTable(defaultYear);

  loadDashboardCurrencyTable();

  renderSupplierChart(dash.by_supplier);
}

// ---------- Init ----------

updateExportLink();
showView("upload");
