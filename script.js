// D5M Hosting Platform - Enhanced Frontend Logic with Live Logs
let currentProjectId = null;
let currentFile = null;
let logInterval = null;
let deploymentLogInterval = null;

// Safe JSON parsing helper
async function safeFetchJSON(url, options = {}) {
    try {
        const response = await fetch(url, options);
        
        // Check HTTP status
        if (!response.ok) {
            throw new Error(`HTTP ${response.status}: ${response.statusText}`);
        }
        
        // Check content type
        const contentType = response.headers.get("content-type");
        if (!contentType || !contentType.includes("application/json")) {
            const text = await response.text();
            console.error("Non-JSON response:", text.substring(0, 200));
            throw new Error("Server returned non-JSON response (possibly HTML error page)");
        }
        
        // Parse JSON
        const data = await response.json();
        return { success: true, data };
        
    } catch (error) {
        console.error("Fetch error:", error);
        return { 
            success: false, 
            error: error.message || "Network error",
            data: { success: false, message: error.message || "Network error" }
        };
    }
}

function showModal(modalId) {
    document.getElementById(modalId).classList.add('active');
}

function closeModal(modalId) {
    document.getElementById(modalId).classList.remove('active');
    if (modalId === 'logsModal') {
        stopLiveLogs();
    }
}

function showAlert(containerId, message, type) {
    const container = document.getElementById(containerId);
    if (container) {
        container.innerHTML = `<div class="alert alert-${type}">${message}</div>`;
        setTimeout(() => {
            container.innerHTML = '';
        }, 5000);
    }
}

// Live deployment logs
function startDeploymentLogs(projectId) {
    const logsContainer = document.getElementById('liveLogs');
    const statusContainer = document.getElementById('deploymentStatus');
    
    if (!logsContainer || !statusContainer) return;
    
    logsContainer.style.display = 'block';
    statusContainer.style.display = 'block';
    statusContainer.innerHTML = `
        <div class="deployment-status deploying">
            <div class="spinner"></div>
            <span>Deploying project...</span>
        </div>
    `;
    
    logsContainer.textContent = '🚀 Starting deployment...\n';
    
    let logCounter = 0;
    deploymentLogInterval = setInterval(async () => {
        try {
            const response = await fetch(`/api/project/${projectId}/logs`);
            
            // Check if response is OK
            if (!response.ok) {
                throw new Error(`HTTP error! status: ${response.status}`);
            }
            
            // Check content type
            const contentType = response.headers.get("content-type");
            if (!contentType || !contentType.includes("application/json")) {
                console.error("Response is not JSON");
                stopDeploymentLogs(false);
                return;
            }
            
            const data = await response.json();
            
            if (data.success && data.logs) {
                logsContainer.textContent = data.logs;
                logsContainer.scrollTop = logsContainer.scrollHeight;
                
                // Check if deployment completed
                if (data.logs.includes('Container') || logCounter > 15) {
                    stopDeploymentLogs(true);
                }
            }
            logCounter++;
        } catch (error) {
            console.error('Error fetching deployment logs:', error);
            if (logCounter > 5) {
                stopDeploymentLogs(false);
            }
        }
    }, 1000);
}

function stopDeploymentLogs(success = false) {
    if (deploymentLogInterval) {
        clearInterval(deploymentLogInterval);
        deploymentLogInterval = null;
    }
    
    const statusContainer = document.getElementById('deploymentStatus');
    if (!statusContainer) return;
    
    if (success) {
        statusContainer.innerHTML = `
            <div class="deployment-status success">
                <span>✅ Deployment successful!</span>
            </div>
        `;
        setTimeout(() => {
            location.reload();
        }, 2000);
    }
}

// View project logs
function viewLogs(projectId) {
    currentProjectId = projectId;
    showModal('logsModal');
    refreshLogs(true);
    startLiveLogs();
}

function startLiveLogs() {
    stopLiveLogs();
    logInterval = setInterval(() => {
        refreshLogs(false);
    }, 2000);
}

function stopLiveLogs() {
    if (logInterval) {
        clearInterval(logInterval);
        logInterval = null;
    }
}

async function refreshLogs(showLoading = false) {
    if (!currentProjectId) return;
    
    const logsContent = document.getElementById('logsContent');
    if (!logsContent) return;
    
    if (showLoading) {
        logsContent.textContent = 'Loading logs...';
    }
    
    try {
        const response = await fetch(`/api/project/${currentProjectId}/logs`);
        
        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }
        
        const contentType = response.headers.get("content-type");
        if (!contentType || !contentType.includes("application/json")) {
            throw new Error("Response is not JSON");
        }
        
        const data = await response.json();
        
        if (data.success) {
            if (logsContent.textContent !== (data.logs || 'No logs available')) {
                const isAtBottom = logsContent.scrollHeight - logsContent.scrollTop <= logsContent.clientHeight + 50;
                logsContent.textContent = data.logs || 'No logs available';
                if (isAtBottom || showLoading) {
                    logsContent.scrollTop = logsContent.scrollHeight;
                }
            }
        } else if (showLoading) {
            logsContent.textContent = 'Error loading logs: ' + data.message;
        }
    } catch (error) {
        if (showLoading) {
            logsContent.textContent = 'Error loading logs: ' + error.message;
        }
    }
}

// Manage project files
function manageFiles(projectId) {
    currentProjectId = projectId;
    showModal('filesModal');
    loadFiles();
}

async function loadFiles() {
    const filesList = document.getElementById('filesList');
    if (!filesList) return;
    
    filesList.innerHTML = 'Loading files...';
    
    try {
        const response = await fetch(`/api/project/${currentProjectId}/files`);
        
        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }
        
        const data = await response.json();
        
        if (data.success) {
            filesList.innerHTML = '';
            data.files.forEach(file => {
                const div = document.createElement('div');
                div.className = 'file-item';
                div.textContent = file;
                div.onclick = () => loadFileContent(file);
                filesList.appendChild(div);
            });
        } else {
            filesList.innerHTML = 'Error: ' + data.message;
        }
    } catch (error) {
        filesList.innerHTML = 'Error: ' + error.message;
    }
}

async function loadFileContent(filepath) {
    const editor = document.getElementById('codeEditor');
    const fileNameLabel = document.getElementById('currentFileName');
    
    if (!editor || !fileNameLabel) return;
    
    editor.value = 'Loading...';
    currentFile = filepath;
    fileNameLabel.textContent = '📝 Editing: ' + filepath;
    
    document.querySelectorAll('.file-item').forEach(item => {
        item.classList.remove('active');
        if (item.textContent === filepath) {
            item.classList.add('active');
        }
    });
    
    try {
        const response = await fetch(`/api/project/${currentProjectId}/file_content?filepath=${encodeURIComponent(filepath)}`);
        
        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }
        
        const data = await response.json();
        
        if (data.success) {
            editor.value = data.content;
        } else {
            editor.value = 'Error: ' + data.message;
        }
    } catch (error) {
        editor.value = 'Error: ' + error.message;
    }
}

async function saveFile() {
    if (!currentFile) {
        showAlert('editorAlert', 'Please select a file first', 'error');
        return;
    }
    
    const editor = document.getElementById('codeEditor');
    if (!editor) return;
    
    const content = editor.value;
    
    const saveBtn = event.target;
    saveBtn.disabled = true;
    saveBtn.innerHTML = '💾 SAVING & RESTARTING...';
    
    try {
        const response = await fetch(`/api/project/${currentProjectId}/save_file`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ filepath: currentFile, content: content })
        });
        
        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }
        
        const data = await response.json();
        
        if (data.success) {
            showAlert('editorAlert', '✅ ' + data.message, 'success');
            setTimeout(() => {
                closeModal('filesModal');
                location.reload();
            }, 2000);
        } else {
            showAlert('editorAlert', 'Error: ' + data.message, 'error');
            saveBtn.disabled = false;
            saveBtn.innerHTML = '💾 SAVE FILE & RESTART PROJECT';
        }
    } catch (error) {
        showAlert('editorAlert', 'Error: ' + error.message, 'error');
        saveBtn.disabled = false;
        saveBtn.innerHTML = '💾 SAVE FILE & RESTART PROJECT';
    }
}

// Package management
function managePackages(projectId) {
    currentProjectId = projectId;
    showModal('packagesModal');
}

async function installPackage() {
    const packageName = document.getElementById('packageName');
    const output = document.getElementById('packageOutput');
    
    if (!packageName || !output) return;
    
    if (!packageName.value.trim()) {
        showAlert('packageAlert', 'Please enter a package name', 'error');
        return;
    }
    
    output.textContent = `Installing ${packageName.value}...\n`;
    
    try {
        const response = await fetch(`/api/project/${currentProjectId}/install_package`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ package: packageName.value })
        });
        
        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }
        
        const data = await response.json();
        
        if (data.success) {
            output.textContent = `✓ Successfully installed ${packageName.value}\n\n${data.output || ''}`;
            showAlert('packageAlert', 'Package installed successfully!', 'success');
            packageName.value = '';
        } else {
            output.textContent = `✗ Failed to install ${packageName.value}\n\n${data.output || data.message}`;
            showAlert('packageAlert', 'Failed to install package', 'error');
        }
    } catch (error) {
        output.textContent = 'Error: ' + error.message;
        showAlert('packageAlert', 'Error installing package', 'error');
    }
}

async function installPackagesBulk() {
    const packagesBulk = document.getElementById('packagesBulk');
    const output = document.getElementById('packageOutput');
    
    if (!packagesBulk || !output) return;
    
    if (!packagesBulk.value.trim()) {
        showAlert('packageAlert', 'Please enter package names', 'error');
        return;
    }
    
    const packages = packagesBulk.value.split(/[\n,]/).map(p => p.trim()).filter(p => p);
    output.textContent = `Installing ${packages.length} packages...\n`;
    
    try {
        const response = await fetch(`/api/project/${currentProjectId}/install_packages_bulk`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ packages: packages })
        });
        
        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }
        
        const data = await response.json();
        
        if (data.success) {
            let outputText = `✓ ${data.message}\n\n`;
            data.results.forEach(result => {
                outputText += `${result.success ? '✓' : '✗'} ${result.package}\n`;
                if (result.output) {
                    outputText += `  ${result.output.substring(0, 200)}\n`;
                }
                outputText += '\n';
            });
            output.textContent = outputText;
            showAlert('packageAlert', data.message, 'success');
            packagesBulk.value = '';
        } else {
            let outputText = `Installation incomplete: ${data.message}\n\n`;
            if (data.results) {
                data.results.forEach(result => {
                    outputText += `${result.success ? '✓' : '✗'} ${result.package}\n`;
                    if (result.output) {
                        outputText += `  ${result.output.substring(0, 200)}\n`;
                    }
                    outputText += '\n';
                });
            }
            output.textContent = outputText;
            showAlert('packageAlert', 'Some packages failed to install', 'error');
        }
    } catch (error) {
        output.textContent = 'Error: ' + error.message;
        showAlert('packageAlert', 'Error installing packages', 'error');
    }
}

// Project actions
async function stopProject(projectId) {
    if (!confirm('Are you sure you want to stop this project?')) return;
    
    try {
        const response = await fetch(`/api/project/${projectId}/action`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ action: 'stop' })
        });
        
        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }
        
        const data = await response.json();
        
        if (data.success) {
            alert('✅ Project stopped successfully!');
            location.reload();
        } else {
            alert('Error stopping project: ' + data.message);
        }
    } catch (error) {
        alert('Error: ' + error.message);
    }
}

async function startProject(projectId) {
    try {
        const response = await fetch(`/api/project/${projectId}/action`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ action: 'start' })
        });
        
        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }
        
        const data = await response.json();
        
        if (data.success) {
            alert('✅ Project started successfully!');
            location.reload();
        } else {
            alert('Error starting project: ' + data.message);
        }
    } catch (error) {
        alert('Error: ' + error.message);
    }
}

async function restartProject(projectId) {
    if (!confirm('Are you sure you want to restart this project?')) return;
    
    try {
        const response = await fetch(`/api/project/${projectId}/action`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ action: 'restart' })
        });
        
        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }
        
        const data = await response.json();
        
        if (data.success) {
            alert('✅ Project restarted successfully!');
            setTimeout(() => location.reload(), 1000);
        } else {
            alert('Error restarting project: ' + data.message);
        }
    } catch (error) {
        alert('Error: ' + error.message);
    }
}

async function deleteProject(projectId) {
    if (!confirm('⚠️ Are you sure you want to delete this project? This action cannot be undone.')) return;
    
    try {
        const response = await fetch(`/api/project/${projectId}/action`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ action: 'delete' })
        });
        
        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }
        
        const data = await response.json();
        
        if (data.success) {
            alert('✅ Project deleted successfully');
            location.reload();
        } else {
            alert('Error deleting project: ' + data.message);
        }
    } catch (error) {
        alert('Error: ' + error.message);
    }
}

// Close modals when clicking outside
window.addEventListener('click', function(e) {
    if (e.target.classList.contains('modal')) {
        const modalId = e.target.id;
        closeModal(modalId);
    }
});

// Keyboard shortcuts
document.addEventListener('keydown', function(e) {
    if (e.key === 'Escape') {
        document.querySelectorAll('.modal.active').forEach(modal => {
            closeModal(modal.id);
        });
    }
    
    const filesModal = document.getElementById('filesModal');
    if (e.ctrlKey && e.key === 's' && filesModal && filesModal.classList.contains('active')) {
        e.preventDefault();
        saveFile();
    }
});

// Upload form handling with live logs
document.addEventListener('DOMContentLoaded', function() {
    const uploadForm = document.getElementById('uploadForm');
    const uploadZone = document.getElementById('uploadZone');
    const projectFile = document.getElementById('projectFile');
    const uploadBtn = document.getElementById('uploadBtn');

    if (!uploadForm || !uploadZone || !projectFile || !uploadBtn) {
        console.error('Upload form elements not found');
        return;
    }

    uploadZone.addEventListener('click', () => projectFile.click());
    
    uploadZone.addEventListener('dragover', (e) => {
        e.preventDefault();
        uploadZone.classList.add('dragging');
    });
    
    uploadZone.addEventListener('dragleave', () => {
        uploadZone.classList.remove('dragging');
    });
    
    uploadZone.addEventListener('drop', (e) => {
        e.preventDefault();
        uploadZone.classList.remove('dragging');
        if (e.dataTransfer.files.length) {
            projectFile.files = e.dataTransfer.files;
            const fileName = e.dataTransfer.files[0].name;
            uploadZone.innerHTML = `
                <div class="upload-icon">✓</div>
                <div style="color: var(--neon-primary); font-size: 16px;">${fileName}</div>
                <div style="color: var(--text-secondary); font-size: 12px; margin-top: 10px;">
                    Click to change file
                </div>
            `;
        }
    });
    
    projectFile.addEventListener('change', () => {
        if (projectFile.files.length) {
            const fileName = projectFile.files[0].name;
            uploadZone.innerHTML = `
                <div class="upload-icon">✓</div>
                <div style="color: var(--neon-primary); font-size: 16px;">${fileName}</div>
                <div style="color: var(--text-secondary); font-size: 12px; margin-top: 10px;">
                    Click to change file
                </div>
            `;
        }
    });

    uploadForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        
        if (!projectFile.files || projectFile.files.length === 0) {
            showAlert('uploadAlert', 'Please select a file to upload', 'error');
            return;
        }
        
        const formData = new FormData();
        formData.append('file', projectFile.files[0]);
        formData.append('project_type', document.getElementById('projectType').value);
        formData.append('python_version', document.getElementById('selectedPythonVersion').value);
        formData.append('name', document.getElementById('projectName').value);
        
        const mainFileInput = document.getElementById('mainFile');
        if (mainFileInput && mainFileInput.value) {
            formData.append('main_file', mainFileInput.value);
        }
        
        uploadBtn.disabled = true;
        uploadBtn.innerHTML = '🚀 DEPLOYING...';
        
        const result = await safeFetchJSON('/api/upload', {
            method: 'POST',
            body: formData
        });
        
        if (result.success && result.data.success) {
            showAlert('uploadAlert', `✅ Project deployed successfully on port ${result.data.port}!`, 'success');
            startDeploymentLogs(result.data.project_id);
        } else {
            const errorMsg = result.data.message || result.error || 'Unknown error';
            showAlert('uploadAlert', '❌ Error: ' + errorMsg, 'error');
            uploadBtn.disabled = false;
            uploadBtn.innerHTML = '🚀 DEPLOY PROJECT';
        }
    });
});
