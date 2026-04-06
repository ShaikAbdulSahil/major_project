const analyzeResult = document.getElementById("analyzeResult");
const deployResult = document.getElementById("deployResult");
const logPanel = document.getElementById("logPanel");
const jobsPanel = document.getElementById("jobsPanel");
const testResults = document.getElementById("testResults");
const incidentReport = document.getElementById("incidentReport");
const generatedTest = document.getElementById("generatedTest");

function pretty(obj) {
    return JSON.stringify(obj, null, 2);
}

async function asJsonSafe(res) {
    const text = await res.text();
    try {
        return JSON.parse(text);
    } catch (_) {
        return { raw: text };
    }
}

async function runAnalyze() {
    const payload = {
        repo_url: document.getElementById("repoUrl").value.trim(),
        app_instance: document.getElementById("appInstance").value.trim(),
    };

    analyzeResult.textContent = "Running analyze...";
    const res = await fetch("/api/analyze_repo", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
    });

    const body = await asJsonSafe(res);
    analyzeResult.textContent = `HTTP ${res.status}\n${pretty(body)}`;
    await loadLogs();
    await loadReports();
}

async function runDeploy() {
    const payload = {
        repo_name: document.getElementById("repoName").value.trim(),
        target_owner: document.getElementById("targetOwner").value.trim(),
        target_repo: document.getElementById("targetRepo").value.trim(),
        workflow_filename: document.getElementById("workflowFilename").value.trim(),
        branch: document.getElementById("branch").value.trim(),
    };

    deployResult.textContent = "Triggering deploy...";
    const res = await fetch("/api/deploy", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
    });

    const body = await asJsonSafe(res);
    deployResult.textContent = `HTTP ${res.status}\n${pretty(body)}`;
    await loadJobs();
    await loadLogs();
}

async function loadLogs() {
    const res = await fetch("/api/ui/logs?limit=250");
    const data = await res.json();
    logPanel.textContent = (data.logs || []).join("\n");
}

function renderJobs(jobs) {
    if (!jobs.length) {
        jobsPanel.innerHTML = "<div style='padding:0.7rem'>No deploy jobs yet.</div>";
        return;
    }

    const rows = jobs
        .map((job) => {
            const status = job.status || "unknown";
            const safeError = job.error ? String(job.error).replace(/</g, "&lt;") : "";
            return `
        <tr>
          <td>${job.job_id || "-"}</td>
          <td class="status-${status}">${status}</td>
          <td>${job.owner || "-"}/${job.repo || "-"}</td>
          <td>${job.workflow || "-"}</td>
          <td>${job.branch || "-"}</td>
          <td>${safeError || "-"}</td>
        </tr>
      `;
        })
        .join("");

    jobsPanel.innerHTML = `
    <table>
      <thead>
        <tr>
          <th>Job ID</th>
          <th>Status</th>
          <th>Target</th>
          <th>Workflow</th>
          <th>Branch</th>
          <th>Error</th>
        </tr>
      </thead>
      <tbody>${rows}</tbody>
    </table>
  `;
}

async function loadJobs() {
    const res = await fetch("/api/ui/deploy_jobs");
    const data = await res.json();
    renderJobs(data.jobs || []);
}

async function loadReports() {
    const repo = document.getElementById("reportRepo").value.trim();
    const res = await fetch(`/api/ui/reports/${encodeURIComponent(repo)}`);
    const data = await res.json();

    testResults.textContent = data.test_results ? pretty(data.test_results) : "No test_results.json found.";
    incidentReport.textContent = data.incident_report ? pretty(data.incident_report) : "No detailed_incident_report.json found.";
    generatedTest.textContent = data.generated_test || "No generated test file found.";
}

async function refreshAll() {
    await Promise.all([loadLogs(), loadJobs(), loadReports()]);
}

document.getElementById("runAnalyze").addEventListener("click", runAnalyze);
document.getElementById("runDeploy").addEventListener("click", runDeploy);
document.getElementById("refreshLogs").addEventListener("click", loadLogs);
document.getElementById("refreshJobs").addEventListener("click", loadJobs);
document.getElementById("loadReports").addEventListener("click", loadReports);

refreshAll();
setInterval(loadLogs, 5000);
setInterval(loadJobs, 5000);
