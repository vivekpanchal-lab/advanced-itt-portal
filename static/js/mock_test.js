/* Timed Mock Examination Engine with Server-Side Answer Persistence & Auto-Submit */
(function () {
  const root = document.getElementById("mockExamApp");
  if (!root) return;

  const testId = root.dataset.testId;
  const questions = JSON.parse(root.dataset.questions || "[]");
  let remainingSeconds = parseInt(root.dataset.remainingSeconds || "0", 10);
  let idx = 0;

  const elTimer = document.getElementById("examTimer");
  const elQNum = document.getElementById("examQNum");
  const elQMeta = document.getElementById("examQMeta");
  const elQText = document.getElementById("examQText");
  const elQOptions = document.getElementById("examQOptions");
  const elPalette = document.getElementById("examPalette");
  const elMarkBtn = document.getElementById("btnMarkReview");
  const elClearBtn = document.getElementById("btnClearResp");
  const elPrevBtn = document.getElementById("btnExamPrev");
  const elNextBtn = document.getElementById("btnExamNext");
  const elSubmitForm = document.getElementById("examSubmitForm");
  const elTimedOutInput = document.getElementById("timedOutInput");
  const elSaveStatus = document.getElementById("saveStatus");

  function fmtTime(sec) {
    const s = Math.max(0, sec);
    const m = Math.floor(s / 60);
    const r = s % 60;
    return `${String(m).padStart(2, "0")}:${String(r).padStart(2, "0")}`;
  }

  async function persistAnswer(q) {
    if (elSaveStatus) elSaveStatus.textContent = "Saving...";
    try {
      const res = await fetch(`/mock-test/api/${testId}/save`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": window.getCsrfToken(),
        },
        body: JSON.stringify({
          order: q.order,
          selected_option: q.selected_option || "",
          marked_for_review: q.marked_for_review,
        }),
      });
      if (res.status === 401) {
        alert('You were logged out because your account was signed in on another device.');
        window.location.href = '/auth/login';
        return;
      }
      if (elSaveStatus) elSaveStatus.textContent = "Saved";
    } catch (_e) {
      if (elSaveStatus) elSaveStatus.textContent = "Offline - will retry";
    }
  }

  function renderPalette() {
    elPalette.innerHTML = "";
    questions.forEach((q, i) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "q-palette-btn";
      if (i === idx) b.classList.add("current");
      if (q.marked_for_review) b.classList.add("review");
      else if (q.selected_option) b.classList.add("answered");
      b.textContent = q.order;
      b.addEventListener("click", () => {
        idx = i;
        renderQuestion();
      });
      elPalette.appendChild(b);
    });
  }

  function renderQuestion() {
    const q = questions[idx];
    elQNum.textContent = `Question ${q.order} of ${questions.length}`;
    elQMeta.textContent = `${q.module} · ${q.chapter}`;
    elQText.textContent = q.question_text;

    elMarkBtn.className = q.marked_for_review
      ? "btn btn-warning btn-sm"
      : "btn btn-outline-warning btn-sm";
    elMarkBtn.textContent = q.marked_for_review ? "Marked for Review" : "Mark for Review";

    elQOptions.innerHTML = "";
    q.options.forEach((opt) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "option-btn mb-2" + (q.selected_option === opt.key ? " selected" : "");
      btn.innerHTML = `<span class="option-key">${opt.key}</span><span></span>`;
      btn.querySelector("span:last-child").textContent = opt.text;
      btn.addEventListener("click", () => {
        q.selected_option = opt.key;
        renderQuestion();
        persistAnswer(q);
      });
      elQOptions.appendChild(btn);
    });

    elPrevBtn.disabled = idx === 0;
    elNextBtn.disabled = idx === questions.length - 1;
    renderPalette();
  }

  elMarkBtn?.addEventListener("click", () => {
    const q = questions[idx];
    q.marked_for_review = !q.marked_for_review;
    renderQuestion();
    persistAnswer(q);
  });

  elClearBtn?.addEventListener("click", () => {
    const q = questions[idx];
    q.selected_option = null;
    renderQuestion();
    persistAnswer(q);
  });

  elPrevBtn?.addEventListener("click", () => {
    if (idx > 0) {
      idx -= 1;
      renderQuestion();
    }
  });

  elNextBtn?.addEventListener("click", () => {
    if (idx < questions.length - 1) {
      idx += 1;
      renderQuestion();
    }
  });

  // Countdown timer with automatic server submission on timeout
  elTimer.textContent = fmtTime(remainingSeconds);
  const interval = setInterval(() => {
    remainingSeconds -= 1;
    elTimer.textContent = fmtTime(remainingSeconds);
    if (remainingSeconds <= 300) {
      elTimer.classList.add("bg-danger", "text-white");
    }
    if (remainingSeconds <= 0) {
      clearInterval(interval);
      if (elTimedOutInput) elTimedOutInput.value = "1";
      elSubmitForm.submit();
    }
  }, 1000);

  renderQuestion();
})();
