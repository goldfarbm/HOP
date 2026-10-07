'use strict';
const chooseRoot = document.getElementById('choose-root');
if (chooseRoot) {
  chooseRoot.addEventListener('click', async () => {
    const status = document.getElementById('folder-picker-status');
    chooseRoot.disabled = true;
    status.textContent = 'Choose a folder in the desktop dialog…';
    try {
      const body = new URLSearchParams({csrf: document.querySelector('[name="csrf"]').value});
      const response = await fetch('/folder-picker', {method: 'POST', body});
      if (!(response.headers.get('content-type') || '').includes('application/json')) {
        throw new Error('The dialog request failed. Reload the page or enter the path manually.');
      }
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || 'Unable to open the folder dialog.');
      if (result.path) {
        const root = document.getElementById('project-root');
        root.value = result.path;
        root.dispatchEvent(new Event('change', {bubbles: true}));
        status.textContent = 'Folder selected. Save project to store this path.';
      } else {
        status.textContent = 'Selection cancelled. Root directory was left unchanged.';
      }
    } catch (error) {
      status.textContent = error.message;
    } finally {
      chooseRoot.disabled = false;
    }
  });
}
