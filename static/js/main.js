// static/js/main.js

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

    btn.disabled = true;
    btnText.textContent = "Analyzing...";
    btnIcon.textContent = "⟳";
    hideError();
    showStatus();
    activateStep("step1");

    try {
        // Start the actual request
        const fetchPromise = fetch("/api/index-repo", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ url })
        });

        // Animate steps for UX while waiting
        setTimeout(() => activateStep("step2"), 1500);
        setTimeout(() => activateStep("step3"), 4000);
        setTimeout(() => activateStep("step4"), 7000);

        const response = await fetchPromise;
        const data = await response.json();

        if (!response.ok) throw new Error(data.error || "Something went wrong");

        // All done
        ["step1","step2","step3","step4"].forEach(s => doneStep(s));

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
    return url.replace("https://github.com/", "").replace(/\/$/, "").split("/").slice(0,2).join("/");
}

function showStatus() { document.getElementById("statusArea")?.classList.remove("hidden"); }
function hideStatus() { document.getElementById("statusArea")?.classList.add("hidden"); }

function showError(msg) {
    const el = document.getElementById("errorArea");
    if (el) { el.textContent = "⚠ " + msg; el.classList.remove("hidden"); }
}

function hideError() { document.getElementById("errorArea")?.classList.add("hidden"); }

function activateStep(id) {
    const steps = ["step1","step2","step3","step4"];
    const idx = steps.indexOf(id);
    steps.slice(0, idx).forEach(s => doneStep(s));
    const el = document.getElementById(id);
    if (el) el.classList.add("active");
}

function doneStep(id) {
    const el = document.getElementById(id);
    if (!el) return;
    el.classList.remove("active");
    el.classList.add("done");
}

document.getElementById("repoUrl")?.addEventListener("keydown", (e) => {
    if (e.key === "Enter") handleIndex();
});

// ── LOAD INDEXED REPOS ON HOME PAGE ──────────────────────

async function loadIndexedRepos() {
    const container = document.getElementById("indexedRepos");
    if (!container) return;

    try {
        const response = await fetch("/api/list-repos");
        const data = await response.json();

        if (!data.repos || data.repos.length === 0) {
            container.innerHTML = `
                <p style="color:var(--text-dim);font-size:0.85rem;text-align:center;padding:1rem 0">
                    No repositories indexed yet
                </p>`;
            return;
        }

        container.innerHTML = data.repos.map(repo => `
            <div class="repo-card" onclick="goToChat('${repo.full_name}')">
                <div class="repo-card-header">
                    <span class="repo-card-name">⬡ ${repo.full_name}</span>
                    <span class="repo-card-lang">${repo.language}</span>
                </div>
                <p class="repo-card-desc">${repo.description.slice(0, 80)}${repo.description.length > 80 ? '...' : ''}</p>
                <div class="repo-card-stats">
                    <span>📄 ${repo.total_files} files</span>
                    <span>🧩 ${repo.total_chunks} chunks</span>
                    <span>⭐ ${repo.stars}</span>
                </div>
            </div>
        `).join("");

    } catch (err) {
        console.error("Failed to load repos:", err);
    }
}

function goToChat(repoFullName) {
    window.location.href = `/chat?repo=${encodeURIComponent(repoFullName)}`;
}

// Load repos when home page loads
if (document.getElementById("indexedRepos")) {
    loadIndexedRepos();
}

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

    input.value = "";
    input.style.height = "auto";

    const welcome = document.querySelector(".welcome-message");
    if (welcome) welcome.remove();

    appendMessage("user", query);
    const thinkingId = appendThinking();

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
            appendAIMessage(`Error: ${data.error}`, []);
        } else {
            appendAIMessage(data.answer, data.file_references || []);
        }

    } catch (err) {
        removeThinking(thinkingId);
        appendAIMessage(`Connection error: ${err.message}`, []);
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
                <span class="ref-lines">:${ref.lines}</span>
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

function removeThinking(id) { document.getElementById(id)?.remove(); }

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

// ── TEXT FORMATTING ───────────────────────────────────────

function formatText(text) {
    return text
        // Code blocks ```lang\ncode\n```
        .replace(/```[\w]*\n?([\s\S]*?)```/g, '<pre><code>$1</code></pre>')
        // Inline code
        .replace(/`([^`]+)`/g, '<code>$1</code>')
        // Markdown links [text](url) → just show text
        .replace(/\[([^\]]+)\]\([^)]+\)/g, '<span style="color:var(--accent-2)">$1</span>')
        // Bold
        .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
        // H3
        .replace(/^### (.+)$/gm, '<strong style="font-size:1.05em;display:block;margin:0.75em 0 0.25em;color:var(--text)">$1</strong>')
        // H2
        .replace(/^## (.+)$/gm, '<strong style="font-size:1.1em;display:block;margin:1em 0 0.25em;color:var(--accent)">$1</strong>')
        // H1
        .replace(/^# (.+)$/gm, '<strong style="font-size:1.2em;display:block;margin:1em 0 0.5em;color:var(--accent)">$1</strong>')
        // Bullet points
        .replace(/^[\*\-] (.+)$/gm, '<span style="display:block;padding-left:1em;margin:0.2em 0">• $1</span>')
        // Numbered lists  
        .replace(/^\d+\. (.+)$/gm, (match, p1, offset, str) => {
            const num = match.match(/^(\d+)/)[1];
            return `<span style="display:block;padding-left:1em;margin:0.2em 0"><span style="color:var(--accent);margin-right:0.5em">${num}.</span>${p1}</span>`;
        })
        // Line breaks
        .replace(/\n/g, '<br>');
}

// ── MODAL ─────────────────────────────────────────────────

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