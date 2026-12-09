(function () {
  const form = document.getElementById("generate-form");
  const promptInput = document.getElementById("prompt-input");
  const languageSelect = document.getElementById("language-select");
  const voiceSelect = document.getElementById("voice-select");
  const aspectSelect = document.getElementById("aspect-select");
  const generateBtn = document.getElementById("generate-btn");

  const progressPanel = document.getElementById("progress-panel");
  const statusDot = document.getElementById("status-dot");
  const progressStepLabel = document.getElementById("progress-step-label");
  const progressPctLabel = document.getElementById("progress-pct-label");
  const progressFill = document.getElementById("progress-fill");
  const stepsTimeline = document.getElementById("steps-timeline");
  const errorBox = document.getElementById("error-box");
  const errorMessage = document.getElementById("error-message");
  const retryBtn = document.getElementById("retry-btn");

  const resultPanel = document.getElementById("result-panel");
  const resultTitle = document.getElementById("result-title");
  const resultConcept = document.getElementById("result-concept");
  const downloadBtn = document.getElementById("download-btn");
  const videoPlayer = document.getElementById("video-player");
  const videoMetaGrid = document.getElementById("video-meta-grid");
  const scenesGrid = document.getElementById("scenes-grid");

  const ALL_STEPS = [
    "Understanding Prompt",
    "Creating Professional Script",
    "Generating Characters",
    "Generating Voiceover",
    "Adding Background Music",
    "Creating Scene 1",
    "Creating Scene 2",
    "Creating Scene 3",
    "Creating Scene 4",
    "Rendering Final Video",
    "Video Ready"
  ];

  let activeJobId = null;
  let pollTimer = null;

  function escapeHtml(text) {
    return String(text ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function renderTimeline(currentIndex, isDone, isFailed) {
    stepsTimeline.innerHTML = ALL_STEPS.map((label, idx) => {
      let cls = "step-pill";
      if (isDone || idx < currentIndex) cls += " done";
      else if (!isFailed && idx === currentIndex) cls += " active";
      return `<li class="${cls}">${escapeHtml(label)}</li>`;
    }).join("");
  }

  function showProgress(job) {
    progressPanel.hidden = false;
    errorBox.hidden = true;
    statusDot.className = "status-dot";
    if (job.status === "completed") statusDot.classList.add("done");
    if (job.status === "failed") statusDot.classList.add("failed");

    progressStepLabel.textContent = job.step || "Processing...";
    const pct = Number(job.progress_pct || 0);
    progressPctLabel.textContent = `${pct}%`;
    progressFill.style.width = `${pct}%`;
    renderTimeline(Number(job.step_index || 0), job.status === "completed", job.status === "failed");

    if (job.status === "failed") {
      errorBox.hidden = false;
      errorMessage.textContent = job.error || "Animation generation failed. Please try again.";
    }
  }

  function showResult(job) {
    const plan = job.plan || {};
    const info = job.video_info || {};
    const langLabel = job.language === "hi" ? "Hindi (हिन्दी)" : "English";

    resultTitle.textContent = plan.title || "Your 20-Second Animated Story";
    resultConcept.textContent = plan.enhanced_concept || "";

    videoPlayer.src = job.video_url;
    videoPlayer.load();
    downloadBtn.href = job.download_url;
    downloadBtn.setAttribute("download", `ai-animation-${job.job_id}.mp4`);

    const sizeMb = info.file_size_bytes ? (info.file_size_bytes / (1024 * 1024)).toFixed(2) : "--";
    videoMetaGrid.innerHTML = `
      <div class="meta-box"><span>Total Duration</span><strong>${escapeHtml(info.duration_seconds || 20)}s (4 × 5s)</strong></div>
      <div class="meta-box"><span>Resolution</span><strong>${escapeHtml(info.resolution || "1920x1080")} (${escapeHtml(info.aspect_ratio || "16:9")})</strong></div>
      <div class="meta-box"><span>Language &amp; Voice</span><strong>${escapeHtml(langLabel)}</strong></div>
      <div class="meta-box"><span>Format &amp; Size</span><strong>MP4 (H.264/AAC) · ${escapeHtml(sizeMb)} MB</strong></div>
    `;

    const scenes = plan.scenes || [];
    scenesGrid.innerHTML = scenes
      .map(
        (sc) => `
        <article class="scene-card">
          <span class="scene-time">Scene ${escapeHtml(sc.scene_number)} · ${escapeHtml(sc.start_sec)}s – ${escapeHtml(sc.end_sec)}s</span>
          <h4>${escapeHtml(sc.title)}</h4>
          <p>${escapeHtml(sc.narration)}</p>
        </article>
      `
      )
      .join("");

    resultPanel.hidden = false;
  }

  function stopPolling() {
    if (pollTimer) {
      clearInterval(pollTimer);
      pollTimer = null;
    }
  }

  async function pollJob(jobId) {
    try {
      const resp = await fetch(`/api/jobs/${encodeURIComponent(jobId)}`, { cache: "no-store" });
      if (!resp.ok) throw new Error("Unable to fetch job status.");
      const job = await resp.json();
      showProgress(job);

      if (job.status === "completed") {
        stopPolling();
        generateBtn.disabled = false;
        generateBtn.textContent = "✨ Generate Animation";
        showResult(job);
      } else if (job.status === "failed") {
        stopPolling();
        generateBtn.disabled = false;
        generateBtn.textContent = "✨ Generate Animation";
      }
    } catch (err) {
      stopPolling();
      generateBtn.disabled = false;
      generateBtn.textContent = "✨ Generate Animation";
      errorBox.hidden = false;
      errorMessage.textContent = err.message;
    }
  }

  async function startGeneration(endpoint, payload) {
    stopPolling();
    resultPanel.hidden = true;
    generateBtn.disabled = true;
    generateBtn.textContent = "⏳ Generating 20s Video...";

    try {
      const resp = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: payload ? JSON.stringify(payload) : undefined
      });
      const data = await resp.json();
      if (!resp.ok) {
        throw new Error(data.detail || "Failed to start animation job.");
      }
      activeJobId = data.job_id;
      showProgress(data);
      pollTimer = setInterval(() => pollJob(activeJobId), 800);
    } catch (err) {
      generateBtn.disabled = false;
      generateBtn.textContent = "✨ Generate Animation";
      progressPanel.hidden = false;
      statusDot.className = "status-dot failed";
      progressStepLabel.textContent = "Failed";
      errorBox.hidden = false;
      errorMessage.textContent = err.message;
    }
  }

  document.querySelectorAll(".chip-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      promptInput.value = btn.dataset.sample || "";
      if (btn.dataset.lang) languageSelect.value = btn.dataset.lang;
      promptInput.focus();
    });
  });

  form.addEventListener("submit", (e) => {
    e.preventDefault();
    const prompt = promptInput.value.trim();
    if (!prompt) return;
    startGeneration("/api/generate", {
      prompt,
      language: languageSelect.value,
      voice_gender: voiceSelect.value,
      aspect_ratio: aspectSelect.value
    });
  });

  retryBtn.addEventListener("click", () => {
    if (!activeJobId) return;
    startGeneration(`/api/jobs/${encodeURIComponent(activeJobId)}/retry`, null);
  });
})();
