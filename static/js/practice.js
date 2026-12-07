/* Interactive MCQ Practice Engine with Backend Free-Trial Enforcement */
(function () {
  const root = document.getElementById("practiceApp");
  if (!root) return;

  const questions = JSON.parse(root.dataset.questions || "[]");
  const mode = root.dataset.mode || "practice";
  const subscriptionUrl = root.dataset.subscriptionUrl || "/subscription/";

  let idx = 0;
  let selectedOption = null;
  let answeredMap = {}; // id -> response payload
  let qStartTime = Date.now();
  let sessionStats = { attempted: 0, correct: 0, wrong: 0, ungraded: 0 };

  const elProgress = document.getElementById("qProgress");
  const elMeta = document.getElementById("qMeta");
  const elText = document.getElementById("qText");
  const elOptions = document.getElementById("qOptions");
  const elFeedback = document.getElementById("qFeedback");
  const elSubmit = document.getElementById("btnSubmitAns");
  const elPrev = document.getElementById("btnPrevQ");
  const elNext = document.getElementById("btnNextQ");
  const elBookmark = document.getElementById("btnBookmark");
  const elScore = document.getElementById("sessionScore");
  const elTrialBadge = document.getElementById("trialRemainingBadge");
  const elUpgradeBox = document.getElementById("trialUpgradeBanner");
  const elSummaryBox = document.getElementById("practiceSummaryBox");
  const elCard = document.getElementById("practiceCard");

  function renderQuestion() {
    if (!questions.length) return;
    const q = questions[idx];
    qStartTime = Date.now();
    selectedOption = answeredMap[q.id] ? answeredMap[q.id].selected_option : null;

    elProgress.textContent = `Question ${idx + 1} of ${questions.length}`;
    elMeta.textContent = `${q.module} · ${q.chapter}` + (q.book_page ? ` (Book p.${q.book_page})` : "");
    elText.textContent = q.question_text;

    elBookmark.innerHTML = q.is_bookmarked
      ? '<i class="bi bi-bookmark-fill text-warning"></i> Bookmarked'
      : '<i class="bi bi-bookmark"></i> Bookmark';

    elOptions.innerHTML = "";
    const prevResp = answeredMap[q.id];

    q.options.forEach((opt) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "option-btn mb-2";
      if (selectedOption === opt.key) btn.classList.add("selected");
      if (prevResp) {
        btn.disabled = true;
        if (prevResp.correct_option && opt.key === prevResp.correct_option) {
          btn.classList.add("correct");
        } else if (opt.key === prevResp.selected_option && prevResp.is_correct === false) {
          btn.classList.add("wrong");
        }
      }
      btn.innerHTML = `<span class="option-key">${opt.key}</span><span></span>`;
      btn.querySelector("span:last-child").textContent = opt.text;
      btn.addEventListener("click", () => {
        if (answeredMap[q.id]) return;
        selectedOption = opt.key;
        elOptions.querySelectorAll(".option-btn").forEach((b) => b.classList.remove("selected"));
        btn.classList.add("selected");
        elSubmit.disabled = false;
      });
      elOptions.appendChild(btn);
    });

    elSubmit.disabled = Boolean(prevResp) || !selectedOption;
    elPrev.disabled = idx === 0;
    elNext.textContent = idx === questions.length - 1 ? "Finish Session" : "Next Question";
    renderFeedback(prevResp);
  }

  function renderFeedback(resp) {
    if (!resp) {
      elFeedback.className = "d-none";
      elFeedback.innerHTML = "";
      return;
    }
    elFeedback.classList.remove("d-none");
    if (resp.needs_manual_review || !resp.correct_option) {
      elFeedback.className = "alert alert-warning mt-3 mb-0";
      elFeedback.innerHTML =
        `<strong>Pending Official Answer Key:</strong> This ICAI module question does not have a printed answer key in the source PDF and is flagged for administrator verification. Your selection (${resp.selected_option}) has been recorded.`;
    } else if (resp.is_correct) {
      elFeedback.className = "alert alert-success mt-3 mb-0";
      elFeedback.innerHTML =
        `<strong>Correct!</strong> Official ICAI Answer: <strong>Option ${resp.correct_option}</strong>.` +
        (resp.explanation ? `<div class="mt-1 small">${resp.explanation}</div>` : "");
    } else {
      elFeedback.className = "alert alert-danger mt-3 mb-0";
      elFeedback.innerHTML =
        `<strong>Incorrect.</strong> You selected Option ${resp.selected_option}. Official ICAI Answer: <strong>Option ${resp.correct_option}</strong>.` +
        (resp.explanation ? `<div class="mt-1 small">${resp.explanation}</div>` : "");
    }
  }

  async function submitAnswer() {
    const q = questions[idx];
    if (!selectedOption || answeredMap[q.id]) return;
    elSubmit.disabled = true;
    const elapsed = Math.max(1, Math.round((Date.now() - qStartTime) / 1000));

    try {
      const res = await fetch("/api/mcq/attempt", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": window.getCsrfToken(),
        },
        body: JSON.stringify({
          mcq_id: q.id,
          selected_option: selectedOption,
          time_spent_seconds: elapsed,
          mode: mode,
        }),
      });
      const data = await res.json();

      if (res.status === 401 || data.session_expired) {
        alert(data.message || 'Logged out because your account was signed in on another device.');
        window.location.href = '/auth/login';
        return;
      }

      if (res.status === 402 || data.trial_exhausted) {
        if (data.ok) {
          answeredMap[q.id] = data;
          updateStats(data);
          renderQuestion();
        }
        if (elTrialBadge) elTrialBadge.textContent = "0 trial attempts left";
        if (elUpgradeBox) {
          elUpgradeBox.classList.remove("d-none");
          elUpgradeBox.scrollIntoView({ behavior: "smooth" });
        }
        return;
      }

      if (!data.ok) {
        alert(data.message || "Could not submit answer.");
        elSubmit.disabled = false;
        return;
      }

      answeredMap[q.id] = data;
      updateStats(data);
      if (elTrialBadge && typeof data.trial_remaining === "number") {
        elTrialBadge.textContent = `${data.trial_remaining} trial attempts left`;
      }
      renderQuestion();
    } catch (err) {
      alert("Network error submitting answer. Please try again.");
      elSubmit.disabled = false;
    }
  }

  function updateStats(data) {
    sessionStats.attempted += 1;
    if (data.is_correct === true) sessionStats.correct += 1;
    else if (data.is_correct === false) sessionStats.wrong += 1;
    else sessionStats.ungraded += 1;
    if (elScore) {
      elScore.textContent = `Score: ${sessionStats.correct}/${sessionStats.attempted}`;
    }
  }

  async function toggleBookmark() {
    const q = questions[idx];
    const res = await fetch("/api/mcq/bookmark", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CSRFToken": window.getCsrfToken(),
      },
      body: JSON.stringify({ mcq_id: q.id }),
    });
    const data = await res.json();
    if (data.ok) {
      q.is_bookmarked = data.bookmarked;
      renderQuestion();
    }
  }

  function showSummary() {
    elCard.classList.add("d-none");
    elSummaryBox.classList.remove("d-none");
    const graded = sessionStats.correct + sessionStats.wrong;
    const acc = graded ? Math.round((sessionStats.correct / graded) * 100) : 0;
    document.getElementById("sumAttempted").textContent = sessionStats.attempted;
    document.getElementById("sumCorrect").textContent = sessionStats.correct;
    document.getElementById("sumWrong").textContent = sessionStats.wrong;
    document.getElementById("sumAccuracy").textContent = `${acc}%`;
  }

  elSubmit?.addEventListener("click", submitAnswer);
  elBookmark?.addEventListener("click", toggleBookmark);
  elPrev?.addEventListener("click", () => {
    if (idx > 0) {
      idx -= 1;
      renderQuestion();
    }
  });
  elNext?.addEventListener("click", () => {
    if (idx < questions.length - 1) {
      idx += 1;
      renderQuestion();
    } else {
      showSummary();
    }
  });

  renderQuestion();
})();
