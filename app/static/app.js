(() => {
  const PRESETS = {
    balanced: {
      resolution: "1080p",
      fps: "60",
      interpolation: "fast",
      sharpen: 45,
      denoise: 25,
      color_boost: 20,
      codec: "h264",
    },
    ultra: {
      resolution: "2160p",
      fps: "60",
      interpolation: "smooth",
      sharpen: 55,
      denoise: 30,
      color_boost: 25,
      codec: "h264",
    },
    smooth: {
      resolution: "original",
      fps: "60",
      interpolation: "smooth",
      sharpen: 40,
      denoise: 15,
      color_boost: 15,
      codec: "h264",
    },
    clean: {
      resolution: "1080p",
      fps: "original",
      interpolation: "fast",
      sharpen: 35,
      denoise: 35,
      color_boost: 20,
      codec: "h264",
    },
  };

  const state = {
    jobId: null,
    originalInfo: null,
    enhancedInfo: null,
    inputUrl: null,
    outputUrl: null,
    downloadUrl: null,
    beforeUrl: null,
    afterUrl: null,
    pollTimer: null,
    viewMode: "compare",
  };

  // DOM refs
  const fileInput = document.getElementById("fileInput");
  const dropzone = document.getElementById("dropzone");
  const stageTitle = document.getElementById("stageTitle");
  const changeFileBtn = document.getElementById("changeFileBtn");
  const viewToggle = document.getElementById("viewToggle");
  const tabCompare = document.getElementById("tabCompare");
  const tabEnhanced = document.getElementById("tabEnhanced");
  const tabOriginal = document.getElementById("tabOriginal");
  const videoFrame = document.getElementById("videoFrame");
  const videoPlayer = document.getElementById("videoPlayer");
  const compareWrap = document.getElementById("compareWrap");
  const beforeImg = document.getElementById("beforeImg");
  const afterImg = document.getElementById("afterImg");
  const afterLayer = document.getElementById("afterLayer");
  const compareDivider = document.getElementById("compareDivider");
  const compareKnob = document.getElementById("compareKnob");
  const compareRange = document.getElementById("compareRange");
  const specsGrid = document.getElementById("specsGrid");
  const specResolution = document.getElementById("specResolution");
  const specFps = document.getElementById("specFps");
  const specDuration = document.getElementById("specDuration");
  const specSize = document.getElementById("specSize");

  const presetBtns = Array.from(document.querySelectorAll(".preset-btn"));
  const resolutionSelect = document.getElementById("resolutionSelect");
  const fpsSelect = document.getElementById("fpsSelect");
  const interpSelect = document.getElementById("interpSelect");
  const codecSelect = document.getElementById("codecSelect");
  const sharpenRange = document.getElementById("sharpenRange");
  const denoiseRange = document.getElementById("denoiseRange");
  const colorRange = document.getElementById("colorRange");
  const sharpenVal = document.getElementById("sharpenVal");
  const denoiseVal = document.getElementById("denoiseVal");
  const colorVal = document.getElementById("colorVal");

  const progressBox = document.getElementById("progressBox");
  const progressText = document.getElementById("progressText");
  const progressPct = document.getElementById("progressPct");
  const progressFill = document.getElementById("progressFill");
  const errorBox = document.getElementById("errorBox");
  const enhanceBtn = document.getElementById("enhanceBtn");
  const downloadBtn = document.getElementById("downloadBtn");

  function showError(msg) {
    errorBox.textContent = msg;
    errorBox.classList.remove("hidden");
  }

  function clearError() {
    errorBox.textContent = "";
    errorBox.classList.add("hidden");
  }

  function formatBytes(bytes) {
    if (!bytes) return "0 MB";
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  }

  function formatDuration(sec) {
    const total = Math.max(0, Math.round(sec || 0));
    const m = Math.floor(total / 60);
    const s = total % 60;
    return `${m}:${String(s).padStart(2, "0")}`;
  }

  function updateSliderLabels() {
    sharpenVal.textContent = `${sharpenRange.value}%`;
    denoiseVal.textContent = `${denoiseRange.value}%`;
    colorVal.textContent = `${colorRange.value}%`;
  }

  function clearPresetHighlight() {
    presetBtns.forEach((b) => b.classList.remove("active"));
  }

  function applyPreset(key) {
    const p = PRESETS[key];
    if (!p) return;
    resolutionSelect.value = p.resolution;
    fpsSelect.value = p.fps;
    interpSelect.value = p.interpolation;
    codecSelect.value = p.codec;
    sharpenRange.value = String(p.sharpen);
    denoiseRange.value = String(p.denoise);
    colorRange.value = String(p.color_boost);
    updateSliderLabels();
    presetBtns.forEach((b) => b.classList.toggle("active", b.dataset.preset === key));
  }

  presetBtns.forEach((btn) => {
    btn.addEventListener("click", () => applyPreset(btn.dataset.preset));
  });

  [resolutionSelect, fpsSelect, interpSelect, codecSelect].forEach((el) => {
    el.addEventListener("change", clearPresetHighlight);
  });

  [sharpenRange, denoiseRange, colorRange].forEach((el) => {
    el.addEventListener("input", () => {
      updateSliderLabels();
      clearPresetHighlight();
    });
  });

  function updateCompareSplit(pct) {
    const val = Math.max(0, Math.min(100, Number(pct)));
    afterLayer.style.clipPath = `inset(0 0 0 ${val}%)`;
    compareDivider.style.left = `${val}%`;
    compareKnob.style.left = `${val}%`;
  }

  compareRange.addEventListener("input", (e) => updateCompareSplit(e.target.value));

  function renderSpecs() {
    const orig = state.originalInfo;
    const enh = state.enhancedInfo;
    if (!orig) {
      specsGrid.classList.add("hidden");
      return;
    }
    specsGrid.classList.remove("hidden");

    const origRes = `${orig.display_width}×${orig.display_height}`;
    const origFps = `${Math.round(orig.fps)} fps`;

    if (enh) {
      const enhRes = `${enh.display_width}×${enh.display_height}`;
      const enhFps = `${Math.round(enh.fps)} fps`;
      specResolution.textContent = origRes === enhRes ? enhRes : `${origRes} → ${enhRes}`;
      specResolution.classList.toggle("upgraded", enh.display_width * enh.display_height > orig.display_width * orig.display_height);
      specFps.textContent = origFps === enhFps ? enhFps : `${origFps} → ${enhFps}`;
      specFps.classList.toggle("upgraded", enh.fps > orig.fps + 1);
      specDuration.textContent = formatDuration(enh.duration);
      specSize.textContent = `${formatBytes(orig.size_bytes)} → ${formatBytes(enh.size_bytes)}`;
    } else {
      specResolution.textContent = origRes;
      specResolution.classList.remove("upgraded");
      specFps.textContent = origFps;
      specFps.classList.remove("upgraded");
      specDuration.textContent = formatDuration(orig.duration);
      specSize.textContent = formatBytes(orig.size_bytes);
    }
  }

  function setViewMode(mode) {
    state.viewMode = mode;
    tabCompare.classList.toggle("active", mode === "compare");
    tabEnhanced.classList.toggle("active", mode === "enhanced");
    tabOriginal.classList.toggle("active", mode === "original");
    tabCompare.setAttribute("aria-selected", String(mode === "compare"));
    tabEnhanced.setAttribute("aria-selected", String(mode === "enhanced"));
    tabOriginal.setAttribute("aria-selected", String(mode === "original"));

    if (mode === "compare" && state.beforeUrl && state.afterUrl) {
      videoPlayer.pause();
      videoFrame.classList.add("hidden");
      compareWrap.classList.remove("hidden");
    } else if (mode === "enhanced" && state.outputUrl) {
      compareWrap.classList.add("hidden");
      videoFrame.classList.remove("hidden");
      if (videoPlayer.getAttribute("src") !== state.outputUrl) {
        videoPlayer.src = state.outputUrl;
      }
    } else if (state.inputUrl) {
      compareWrap.classList.add("hidden");
      videoFrame.classList.remove("hidden");
      if (videoPlayer.getAttribute("src") !== state.inputUrl) {
        videoPlayer.src = state.inputUrl;
      }
    }
  }

  tabCompare.addEventListener("click", () => setViewMode("compare"));
  tabEnhanced.addEventListener("click", () => setViewMode("enhanced"));
  tabOriginal.addEventListener("click", () => setViewMode("original"));

  // File picking & drag/drop
  dropzone.addEventListener("click", () => fileInput.click());
  dropzone.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      fileInput.click();
    }
  });
  changeFileBtn.addEventListener("click", () => fileInput.click());

  ["dragenter", "dragover"].forEach((evtName) => {
    dropzone.addEventListener(evtName, (e) => {
      e.preventDefault();
      dropzone.classList.add("is-dragover");
    });
  });

  ["dragleave", "drop"].forEach((evtName) => {
    dropzone.addEventListener(evtName, (e) => {
      e.preventDefault();
      dropzone.classList.remove("is-dragover");
    });
  });

  dropzone.addEventListener("drop", (e) => {
    const file = e.dataTransfer?.files?.[0];
    if (file) uploadFile(file);
  });

  fileInput.addEventListener("change", () => {
    const file = fileInput.files?.[0];
    if (file) uploadFile(file);
    fileInput.value = "";
  });

  function stopPolling() {
    if (state.pollTimer) {
      clearInterval(state.pollTimer);
      state.pollTimer = null;
    }
  }

  async function uploadFile(file) {
    clearError();
    stopPolling();
    downloadBtn.classList.add("hidden");
    viewToggle.classList.add("hidden");
    compareWrap.classList.add("hidden");

    stageTitle.textContent = `جاري رفع ${file.name}...`;
    enhanceBtn.disabled = true;
    progressBox.classList.remove("hidden");
    progressFill.classList.remove("done");
    progressFill.style.width = "15%";
    progressPct.textContent = "...";
    progressText.textContent = "جاري رفع الفيديو وقراءة مواصفاته...";

    const form = new FormData();
    form.append("file", file);

    try {
      const res = await fetch("/api/upload", { method: "POST", body: form });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || "تعذر رفع الفيديو.");
      }

      state.jobId = data.job_id;
      state.originalInfo = data.original_info;
      state.enhancedInfo = null;
      state.inputUrl = data.input_url;
      state.outputUrl = null;
      state.downloadUrl = null;
      state.beforeUrl = data.before_url;
      state.afterUrl = null;

      stageTitle.textContent = data.filename;
      dropzone.classList.add("hidden");
      changeFileBtn.classList.remove("hidden");
      progressBox.classList.add("hidden");
      enhanceBtn.disabled = false;
      enhanceBtn.textContent = "تحسين الفيديو الآن";

      setViewMode("original");
      renderSpecs();
    } catch (err) {
      progressBox.classList.add("hidden");
      stageTitle.textContent = "اختر مقطع فيديو للبدء";
      showError(err.message || "حدث خطأ غير متوقع أثناء الرفع.");
    }
  }

  async function startEnhance() {
    if (!state.jobId) return;
    clearError();
    stopPolling();

    downloadBtn.classList.add("hidden");
    enhanceBtn.disabled = true;
    enhanceBtn.textContent = "جاري التحسين...";
    progressBox.classList.remove("hidden");
    progressFill.classList.remove("done");
    progressFill.style.width = "2%";
    progressPct.textContent = "2%";
    progressText.textContent = "جاري بدء المعالجة...";

    const form = new FormData();
    form.append("resolution", resolutionSelect.value);
    form.append("fps", fpsSelect.value);
    form.append("interpolation", interpSelect.value);
    form.append("sharpen", sharpenRange.value);
    form.append("denoise", denoiseRange.value);
    form.append("color_boost", colorRange.value);
    form.append("codec", codecSelect.value);

    try {
      const res = await fetch(`/api/jobs/${state.jobId}/enhance`, {
        method: "POST",
        body: form,
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || "تعذر بدء المعالجة.");
      }

      state.pollTimer = setInterval(pollJob, 900);
      pollJob();
    } catch (err) {
      enhanceBtn.disabled = false;
      enhanceBtn.textContent = "تحسين الفيديو الآن";
      progressBox.classList.add("hidden");
      showError(err.message || "تعذر بدء عملية التحسين.");
    }
  }

  async function pollJob() {
    if (!state.jobId) return;
    try {
      const res = await fetch(`/api/jobs/${state.jobId}`);
      if (!res.ok) return;
      const job = await res.json();

      const pct = Math.max(0, Math.min(100, Math.round(job.progress || 0)));
      progressFill.style.width = `${pct}%`;
      progressPct.textContent = `${pct}%`;
      progressText.textContent = job.message || "جاري المعالجة...";

      if (job.status === "completed") {
        stopPolling();
        progressFill.classList.add("done");
        progressFill.style.width = "100%";
        progressPct.textContent = "100%";
        enhanceBtn.disabled = false;
        enhanceBtn.textContent = "إعادة التحسين بإعدادات أخرى";

        state.enhancedInfo = job.enhanced_info;
        state.outputUrl = `${job.output_url}&t=${Date.now()}`;
        state.downloadUrl = job.download_url;
        state.beforeUrl = job.before_url ? `${job.before_url}?t=${Date.now()}` : null;
        state.afterUrl = job.after_url ? `${job.after_url}?t=${Date.now()}` : null;

        downloadBtn.href = state.downloadUrl;
        downloadBtn.classList.remove("hidden");
        viewToggle.classList.remove("hidden");

        if (state.beforeUrl && state.afterUrl) {
          beforeImg.src = state.beforeUrl;
          afterImg.src = state.afterUrl;
          compareRange.value = "50";
          updateCompareSplit(50);
          setViewMode("compare");
        } else {
          setViewMode("enhanced");
        }

        renderSpecs();
      } else if (job.status === "failed") {
        stopPolling();
        progressBox.classList.add("hidden");
        enhanceBtn.disabled = false;
        enhanceBtn.textContent = "إعادة المحاولة";
        showError(job.message || "فشلت معالجة الفيديو.");
      }
    } catch {
      // Keep polling on transient network blip
    }
  }

  enhanceBtn.addEventListener("click", startEnhance);
  updateSliderLabels();
  updateCompareSplit(50);
})();
