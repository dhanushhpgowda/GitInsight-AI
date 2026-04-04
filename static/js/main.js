// static/js/main.js
// PURPOSE: Handles all frontend interactions
// Index page: repo indexing with progress steps
// Chat page: sending messages, displaying responses, file references

const REPO_KEY = "gitinsight_repo";

// ── INDEX PAGE ────────────────────────────────────────────

async function handleIndex() {
    const url = document.getElementById("repoUrl")?.value?.trim();
    if (!url) return showError("Please enter a GitHub repository URL");

    if (!url.startsWith("https://github.com/")) {
        return showError("Please enter a valid GitHub URL (https://github.com/...)");
    }

    const btn = document.getElementById("indexBtn");
    const btnText = document.getElementById("btnText");
    const btnIcon = document.getElementById("btnIcon");

    // Disable button + show steps
    btn.disabled = true;
    btnText.textContent = "Analyzing...";
    btnIcon.textContent = "⟳";
    hideError();
    showStatus();

    // Animate steps one by one
    activateStep("step1");

    try {
        const response = await fetch("/api/index-repo", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ url })
        });

        // Simulate step progression for UX
        setTimeout(() => activateStep("step2"), 800);
        setTimeout(() => activateStep("step3"), 2000);
        setTimeout(() => activateStep("step4"), 4000);

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.error || "Something went wrong");
        }

        // Mark all steps done
        ["step1","step2","step3","step4"].forEach(s => doneStep(s));

        // Extract owner/repo and redirect to chat
        const repoFullName = extractRepoName(url);
        localStorage.setItem(REPO_KEY, repoFullName);

        setTimeout(() => {
            window.location.href = `/chat?repo=${encodeURIComponent(repoFullName)}`;
        }, 800);

    } catch (err) {
        btn.disabled = false;
        btnText.textContent = "Analyze Repository";
        btnIcon.textContent = "→";
        hideStatus();
        showError(err.message);
    }
}

function extractRepoName(url) {
    // https://github.com/owner/repo → owner/repo
    return url.replace("https://github.com/", "").replace(/\/$/, "").split("/").slice(0,2).join("/");
}

function showStatus() {
    document.getElementById("statusArea")?.classList.remove("hidden");
}

function hideStatus() {
    document.getElementById("statusArea")?.classList.add("hidden");
}

function showError(msg) {
    const el = document.getElementById("errorArea");
    if (el) { el.textContent = msg; el.classList.remove("hidden"); }
}

function hideError() {
    document.getElementById("errorArea")?.classList.add("hidden");
}

function activateStep(id) {
    const el = document.getElementById(id);
    if (!el) return;
    // Mark previous steps as done
    const steps = ["step1","step2","step3","step4"];
    const idx = steps.indexOf(id);
    steps.slice(0, idx).forEach(s => doneStep(s));
    el.classList.add("active");
}

function doneStep(id) {
    const el = document.getElementById(id);
    if (!el) return;
    el.classList.remove("active");
    el.classList.add("done");
    const dot = el.querySelector(".step-dot");
    if (dot) dot.textContent = "";
}

// Allow pressing Enter on input to trigger index
document.getElementById("repoUrl")?.addEventListener("keydown", (e) => {
    if (e.key === "Enter") handleIndex();
});


// ── CHAT PAGE ────────────────────────────────────────────

const repoFullName = new URLSearchParams(window.location.search).get("repo") || "";

function handleKeyDown(e) {
    if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        sendMessage();
    }
}

async function sendMessage() {
    const input = document.getElementById("queryInput");
    const query = input?.value?.trim();
    if (!query || !repoFullName) return;

    // Clear input + auto-resize
    input.value = "";
    input.style.height = "auto";

    // Remove welcome message
    const welcome = document.querySelector(".welcome-message");
    if (welcome) welcome.remove();

    // Add user message
    appendMessage("user", query);

    // Add thinking indicator
    const thinkingId = appendThinking();

    // Disable send button
    const sendBtn = document.getElementById("sendBtn");
    if (sendBtn) sendBtn.disabled = true;

    try {
        const response = await fetch("/api/chat", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ query, repo_full_name: repoFullName })
        });

        const data = await response.json();
        removeThinking(thinkingId);

        if (!response.ok) {
            appendMessage("ai", `Error: ${data.error}`);
        } else {
            appendAIMessage(data.answer, data.file_references || []);
        }

    } catch (err) {
        removeThinking(thinkingId);
        appendMessage("ai", `Connection error: ${err.message}`);
    } finally {
        if (sendBtn) sendBtn.disabled = false;
        input.focus();
    }
}

function appendMessage(role, text) {
    const container = document.getElementById("chatMessages");
    if (!container) return;

    const div = document.createElement("div");
    div.className = `message ${role}`;
    div.innerHTML = `
        <div class="message-avatar">${role === "user" ? "U" : "⬡"}</div>
        <div class="message-content">
            <div class="message-text">${formatText(text)}</div>
        </div>
    `;
    container.appendChild(div);
    scrollToBottom();
}

function appendAIMessage(answer, fileRefs) {
    const container = document.getElementById("chatMessages");
    if (!container) return;

    let refsHTML = "";
    if (fileRefs && fileRefs.length > 0) {
        const badges = fileRefs.map(ref => `
            <span class="ref-badge" title="${ref.file_path} · Lines ${ref.lines}">
                <span class="ref-icon">📄</span>
                ${ref.file_name}
                <span style="opacity:0.5; font-size:0.7em">${ref.lines}</span>
            </span>
        `).join("");

        refsHTML = `
            <div class="file-references">
                <div class="refs-label">Sources · ${fileRefs.length} file${fileRefs.length > 1 ? "s" : ""}</div>
                <div class="refs-list">${badges}</div>
            </div>
        `;
    }

    const div = document.createElement("div");
    div.className = "message ai";
    div.innerHTML = `
        <div class="message-avatar">⬡</div>
        <div class="message-content">
            <div class="message-text">${formatText(answer)}</div>
            ${refsHTML}
        </div>
    `;
    container.appendChild(div);
    scrollToBottom();
}

function appendThinking() {
    const container = document.getElementById("chatMessages");
    const id = "thinking-" + Date.now();
    const div = document.createElement("div");
    div.className = "message ai";
    div.id = id;
    div.innerHTML = `
        <div class="message-avatar">⬡</div>
        <div class="message-content">
            <div class="thinking">
                <span></span><span></span><span></span>
            </div>
        </div>
    `;
    container.appendChild(div);
    scrollToBottom();
    return id;
}

function removeThinking(id) {
    document.getElementById(id)?.remove();
}

function scrollToBottom() {
    const container = document.getElementById("chatMessages");
    if (container) container.scrollTop = container.scrollHeight;
}

function askSuggestion(btn) {
    const input = document.getElementById("queryInput");
    if (input) {
        input.value = btn.textContent.trim();
        sendMessage();
    }
}

// ── TEXT FORMATTING ──────────────────────────────────────

function formatText(text) {
    // Convert markdown-like formatting to HTML
    return text
        // Code blocks ```lang\ncode\n```
        .replace(/```[\w]*\n?([\s\S]*?)```/g, '<pre><code>$1</code></pre>')
        // Inline code `code`
        .replace(/`([^`]+)`/g, '<code>$1</code>')
        // Bold **text**
        .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
        // Headers ### text
        .replace(/^### (.+)$/gm, '<strong style="font-size:1.05em;display:block;margin:0.75em 0 0.25em">$1</strong>')
        .replace(/^## (.+)$/gm, '<strong style="font-size:1.1em;display:block;margin:1em 0 0.25em;color:var(--accent)">$1</strong>')
        .replace(/^# (.+)$/gm, '<strong style="font-size:1.2em;display:block;margin:1em 0 0.5em;color:var(--accent)">$1</strong>')
        // Bullet points
        .replace(/^\* (.+)$/gm, '<span style="display:block;padding-left:1em">• $1</span>')
        .replace(/^- (.+)$/gm, '<span style="display:block;padding-left:1em">• $1</span>')
        // Numbered lists
        .replace(/^\d+\. (.+)$/gm, '<span style="display:block;padding-left:1em">$1</span>')
        // Line breaks
        .replace(/\n/g, '<br>');
}

// ── MODAL (Architecture / README) ────────────────────────

async function generateArchitecture() {
    if (!repoFullName) return;
    openModal("🏗️ Architecture Analysis", "Analyzing repository structure...");

    try {
        const response = await fetch("/api/architecture", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ repo_full_name: repoFullName })
        });
        const data = await response.json();
        updateModal(data.explanation || data.error || "No data returned");
    } catch (err) {
        updateModal("Error: " + err.message);
    }
}

async function generateReadme() {
    if (!repoFullName) return;
    openModal("📄 Generated README", "Generating README...");

    try {
        const response = await fetch("/api/generate-readme", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ repo_full_name: repoFullName })
        });
        const data = await response.json();
        updateModal(data.readme || data.error || "No data returned");
    } catch (err) {
        updateModal("Error: " + err.message);
    }
}

function openModal(title, body) {
    document.getElementById("modalTitle").textContent = title;
    document.getElementById("modalBody").textContent = body;
    document.getElementById("modalOverlay").classList.add("active");
}

function updateModal(content) {
    document.getElementById("modalBody").textContent = content;
}

function closeModal() {
    document.getElementById("modalOverlay")?.classList.remove("active");
}

// Auto-resize textarea
document.getElementById("queryInput")?.addEventListener("input", function() {
    this.style.height = "auto";
    this.style.height = Math.min(this.scrollHeight, 150) + "px";
});