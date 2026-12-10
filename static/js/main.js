/* Smart Community Problem Solver - Frontend Interactivity */

function getCsrfToken() {
  const meta = document.querySelector('meta[name="csrf-token"]');
  return meta ? meta.getAttribute("content") : "";
}

// Attach loading indicator to forms with [data-loading-form]
document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll("form[data-loading-form]").forEach((form) => {
    form.addEventListener("submit", () => {
      if (!form.checkValidity()) return;
      const btn = form.querySelector('button[type="submit"]');
      if (btn) {
        btn.disabled = true;
        const label = btn.getAttribute("data-loading-text") || "Processing...";
        btn.innerHTML = `<span class="spinner-border spinner-border-sm me-2" role="status" aria-hidden="true"></span>${label}`;
      }
    });
  });
});

// Image upload preview & client validation (JPG, JPEG, PNG, <= 5MB)
function initImageUploadPreview(inputId, previewContainerId, previewImgId, errorId) {
  const input = document.getElementById(inputId);
  const container = document.getElementById(previewContainerId);
  const img = document.getElementById(previewImgId);
  const errEl = document.getElementById(errorId);
  if (!input) return;

  input.addEventListener("change", () => {
    if (errEl) errEl.textContent = "";
    const file = input.files && input.files[0];
    if (!file) {
      if (container) container.classList.add("d-none");
      return;
    }

    const validTypes = ["image/jpeg", "image/png"];
    const ext = file.name.split(".").pop().toLowerCase();
    const validExts = ["jpg", "jpeg", "png"];

    if (!validTypes.includes(file.type) && !validExts.includes(ext)) {
      if (errEl) errEl.textContent = "Only JPG, JPEG, and PNG images are allowed.";
      input.value = "";
      if (container) container.classList.add("d-none");
      return;
    }

    const maxSize = 5 * 1024 * 1024;
    if (file.size > maxSize) {
      if (errEl) errEl.textContent = "Image exceeds the 5 MB file size limit.";
      input.value = "";
      if (container) container.classList.add("d-none");
      return;
    }

    const reader = new FileReader();
    reader.onload = (e) => {
      if (img && container) {
        img.src = e.target.result;
        container.classList.remove("d-none");
      }
    };
    reader.readAsDataURL(file);
  });
}

// Report Complaint Page: Map + AI Live Prediction + Duplicate Check
function initReportComplaintPage() {
  const mapEl = document.getElementById("reportMap");
  if (!mapEl) return;

  initImageUploadPreview("imageInput", "imagePreviewContainer", "imagePreview", "imageError");

  // Default incident datetime to local current time if empty
  const dtInput = document.getElementById("incident_datetime");
  if (dtInput && !dtInput.value) {
    const now = new Date();
    now.setMinutes(now.getMinutes() - now.getTimezoneOffset());
    dtInput.value = now.toISOString().slice(0, 16);
  }

  // Initialize Leaflet Map
  const latInput = document.getElementById("latitude");
  const lngInput = document.getElementById("longitude");
  const initialLat = parseFloat(latInput.value) || 20.5937;
  const initialLng = parseFloat(lngInput.value) || 78.9629;
  const initialZoom = latInput.value ? 15 : 5;

  const map = L.map("reportMap").setView([initialLat, initialLng], initialZoom);
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: "&copy; OpenStreetMap contributors",
  }).addTo(map);

  let marker = null;
  function setMarker(lat, lng, zoom = 15) {
    const roundedLat = Number(lat).toFixed(6);
    const roundedLng = Number(lng).toFixed(6);
    latInput.value = roundedLat;
    lngInput.value = roundedLng;
    if (marker) {
      marker.setLatLng([lat, lng]);
    } else {
      marker = L.marker([lat, lng], { draggable: true }).addTo(map);
      marker.on("dragend", (ev) => {
        const pos = ev.target.getLatLng();
        latInput.value = pos.lat.toFixed(6);
        lngInput.value = pos.lng.toFixed(6);
        scheduleDuplicateCheck();
      });
    }
    map.setView([lat, lng], zoom);
    scheduleDuplicateCheck();
  }

  if (latInput.value && lngInput.value) {
    setMarker(initialLat, initialLng, 15);
  }

  map.on("click", (e) => {
    setMarker(e.latlng.lat, e.latlng.lng, Math.max(map.getZoom(), 14));
  });

  const detectBtn = document.getElementById("detectLocationBtn");
  if (detectBtn) {
    detectBtn.addEventListener("click", () => {
      if (!navigator.geolocation) {
        alert("Geolocation is not supported by your browser. Please click on the map to pin the location.");
        return;
      }
      detectBtn.disabled = true;
      detectBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-1"></span>Locating...';
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          setMarker(pos.coords.latitude, pos.coords.longitude, 16);
          detectBtn.disabled = false;
          detectBtn.innerHTML = '<i class="bi bi-crosshair me-1"></i>Use My Current Location';
        },
        () => {
          alert("Unable to retrieve your current location. Please click directly on the map.");
          detectBtn.disabled = false;
          detectBtn.innerHTML = '<i class="bi bi-crosshair me-1"></i>Use My Current Location';
        },
        { timeout: 8000 }
      );
    });
  }

  // Live AI Classification & Priority Prediction
  const titleInput = document.getElementById("title");
  const descInput = document.getElementById("description");
  const catSelect = document.getElementById("category_id");
  const locationInput = document.getElementById("location");
  const analyzeBtn = document.getElementById("analyzeAiBtn");
  const aiPanel = document.getElementById("aiResultBox");
  const aiCatSpan = document.getElementById("aiPredictedCategory");
  const aiConfSpan = document.getElementById("aiConfidence");
  const aiPriSpan = document.getElementById("aiPredictedPriority");
  const aiReasonEl = document.getElementById("aiPriorityReason");
  const applyCatBtn = document.getElementById("applyAiCategoryBtn");
  const dupBox = document.getElementById("duplicateWarningBox");
  const dupList = document.getElementById("duplicateList");

  let suggestedCatId = null;
  let aiTimer = null;
  let dupTimer = null;

  async function runAiPrediction() {
    const title = (titleInput?.value || "").trim();
    const description = (descInput?.value || "").trim();
    if (`${title} ${description}`.trim().length < 8) return;

    const selectedOption = catSelect?.options[catSelect.selectedIndex];
    const categoryName = selectedOption && selectedOption.value ? selectedOption.text : "";

    try {
      const resp = await fetch("/api/ai/predict", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": getCsrfToken(),
        },
        body: JSON.stringify({ title, description, category_name: categoryName }),
      });
      if (!resp.ok) return;
      const data = await resp.json();

      aiPanel.classList.remove("d-none");
      aiCatSpan.textContent = data.predicted_category;
      aiConfSpan.textContent = `${Math.round((data.category_confidence || 0) * 100)}% confidence`;
      aiPriSpan.textContent = data.predicted_priority;
      aiPriSpan.className = "badge badge-status " + (
        data.predicted_priority === "High"
          ? "priority-high"
          : data.predicted_priority === "Low"
            ? "priority-low"
            : "priority-medium"
      );

      if (data.priority_details && data.priority_details.reasons) {
        aiReasonEl.textContent = data.priority_details.reasons.join(" ");
      }
      suggestedCatId = data.predicted_category_id;
      if (applyCatBtn && suggestedCatId) {
        applyCatBtn.classList.remove("d-none");
      }
    } catch (err) {
      console.error("AI prediction failed:", err);
    }
  }

  async function runDuplicateCheck() {
    const title = (titleInput?.value || "").trim();
    const description = (descInput?.value || "").trim();
    const location = (locationInput?.value || "").trim();
    if (`${title} ${description}`.trim().length < 8 || (!location && !latInput.value)) {
      dupBox.classList.add("d-none");
      return;
    }

    try {
      const resp = await fetch("/api/ai/check-duplicate", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": getCsrfToken(),
        },
        body: JSON.stringify({
          title,
          description,
          location,
          latitude: latInput.value || null,
          longitude: lngInput.value || null,
        }),
      });
      if (!resp.ok) return;
      const data = await resp.json();
      const dups = data.duplicates || [];

      if (dups.length === 0) {
        dupBox.classList.add("d-none");
        dupList.innerHTML = "";
        return;
      }

      dupList.innerHTML = dups
        .map(
          (d) =>
            `<li class="mb-1">
              <strong>${d.complaint_id}</strong> — ${escapeHtml(d.title)}
              <span class="badge bg-secondary ms-1">${escapeHtml(d.status)}</span>
              <span class="text-muted small d-block">
                ${escapeHtml(d.location)} &bull; ${Math.round(d.similarity * 100)}% text match (${escapeHtml(d.area_reason)})
              </span>
            </li>`
        )
        .join("");
      dupBox.classList.remove("d-none");
    } catch (err) {
      console.error("Duplicate check failed:", err);
    }
  }

  function scheduleAiPrediction() {
    clearTimeout(aiTimer);
    aiTimer = setTimeout(runAiPrediction, 550);
  }

  function scheduleDuplicateCheck() {
    clearTimeout(dupTimer);
    dupTimer = setTimeout(runDuplicateCheck, 650);
  }

  [titleInput, descInput].forEach((el) => {
    if (el) {
      el.addEventListener("input", () => {
        scheduleAiPrediction();
        scheduleDuplicateCheck();
      });
    }
  });
  if (locationInput) locationInput.addEventListener("input", scheduleDuplicateCheck);
  if (catSelect) catSelect.addEventListener("change", runAiPrediction);
  if (analyzeBtn) analyzeBtn.addEventListener("click", runAiPrediction);

  if (applyCatBtn) {
    applyCatBtn.addEventListener("click", () => {
      if (suggestedCatId && catSelect) {
        catSelect.value = String(suggestedCatId);
        runAiPrediction();
      }
    });
  }
}

function escapeHtml(str) {
  return String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}

document.addEventListener("DOMContentLoaded", initReportComplaintPage);

