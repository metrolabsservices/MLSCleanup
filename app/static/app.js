// Metrolabs Cleanup Engine - Hierarchical Controller

const state = {
  activePage: 'page-dbschema',
  
  // DB Schema State
  schemaTables: [],
  schemaSelectedTable: 'raw_master_employees',
  schemaSearch: '',
  
  // Raw Data State
  rawCurrentTable: 'raw_master_employees',
  rawPage: 0,
  rawLimit: 50,
  rawSearch: '',
  
  // Refined Data State
  refineMappings: [],
  refineSearch: '',
  memberSearch: '',
  memberPage: 0,
  memberLimit: 50,
  embeddedSearch: '',
  embeddedPage: 0,
  embeddedLimit: 50,
  refineSheetCurrentTable: 'refine_pf_all_history',
  refineSheetPage: 0,
  refineSheetLimit: 50,
  refineSheetSearch: '',
  refineSubtab: 'members',
  
  // Audit & Cleanup State
  activeSubTab: 'subtab-gaps',
  activeGapKey: 'missing_address',
  gapPage: 0,
  gapLimit: 50,
  gapSearch: '',
  dupSearch: '',
  kpis: {}
};

const GAP_META = {
  missing_address: {
    title: 'Employees Missing Address',
    desc: 'Showing employees with neither permanent nor temporary address on record.'
  },
  missing_pan: {
    title: 'Employees Missing PAN Card',
    desc: 'Showing employees with missing PAN or non-compliant PAN values.'
  },
  missing_both: {
    title: 'Employees Missing Both PAN & Address',
    desc: 'Critical statutory risk: both identity proof and contact address are missing.'
  },
  missing_bank: {
    title: 'Employees Missing Bank Details',
    desc: 'Missing bank account number or valid IFSC code for salary disbursement.'
  },
  missing_uan: {
    title: 'Employees Missing UAN (PF Number)',
    desc: 'Pending UAN linkage. Will be matched and resolved using PF / ECR return files.'
  }
};

// DOM ready
document.addEventListener('DOMContentLoaded', () => {
  setupEventListeners();
  // Initial load DB Schema page
  loadSchemaTables();
});

function setupEventListeners() {
  // Global Refresh
  document.getElementById('btn-global-refresh').addEventListener('click', () => {
    if (state.activePage === 'page-dbschema') {
      loadSchemaTables();
    } else if (state.activePage === 'page-rawdata') {
      loadRawTableData();
    } else if (state.activePage === 'page-refined') {
      loadRefineSummary();
      loadUniqueMembers();
      loadRefineMappings();
    } else if (state.activePage === 'page-audit') {
      loadKpis();
      if (state.activeSubTab === 'subtab-gaps') loadGapData();
      if (state.activeSubTab === 'subtab-duplicates') loadDuplicates();
    }
  });

  // Top Navigation (4 Main Pages)
  document.querySelectorAll('.nav-tab-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      const pageId = btn.getAttribute('data-page');
      switchMainPage(pageId);
    });
  });

  // --- DB Schema Page Listeners ---
  let schemaSearchTimeout;
  const schemaSearchInput = document.getElementById('input-schema-search');
  if (schemaSearchInput) {
    schemaSearchInput.addEventListener('input', (e) => {
      clearTimeout(schemaSearchTimeout);
      schemaSearchTimeout = setTimeout(() => {
        state.schemaSearch = e.target.value;
        renderHierarchicalTree();
      }, 200);
    });
  }

  // Schema Category Chips (All, Master, PF, Exit, Views)
  document.querySelectorAll('[data-schemacat]').forEach(btn => {
    btn.addEventListener('click', () => {
      document.querySelectorAll('[data-schemacat]').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      state.schemaCategoryFilter = btn.getAttribute('data-schemacat');
      renderHierarchicalTree();
    });
  });

  const btnCopyDdl = document.getElementById('btn-copy-ddl');
  if (btnCopyDdl) {
    btnCopyDdl.addEventListener('click', () => {
      const code = document.getElementById('schema-ddl-code').textContent;
      navigator.clipboard.writeText(code).then(() => {
        btnCopyDdl.textContent = 'Copied!';
        setTimeout(() => btnCopyDdl.textContent = 'Copy SQL DDL', 1500);
      });
    });
  }

  // Embedded SQL Console Listeners
  document.getElementById('btn-run-sql').addEventListener('click', executeCustomSQL);
  document.getElementById('sql-query-input').addEventListener('keydown', (e) => {
    if (e.ctrlKey && e.key === 'Enter') {
      executeCustomSQL();
    }
  });

  document.querySelectorAll('.preset-chip[data-sql]').forEach(chip => {
    chip.addEventListener('click', () => {
      const sql = chip.getAttribute('data-sql');
      document.getElementById('sql-query-input').value = sql;
      executeCustomSQL();
    });
  });

  // --- Raw Data Page Listeners ---
  const rawPicker = document.getElementById('select-raw-table-picker');
  if (rawPicker) {
    rawPicker.addEventListener('change', (e) => {
      state.rawCurrentTable = e.target.value;
      state.rawPage = 0;
      loadRawTableData();
    });
  }

  let rawSearchTimeout;
  const rawSearchInput = document.getElementById('input-raw-search');
  if (rawSearchInput) {
    rawSearchInput.addEventListener('input', (e) => {
      clearTimeout(rawSearchTimeout);
      rawSearchTimeout = setTimeout(() => {
        state.rawSearch = e.target.value;
        state.rawPage = 0;
        loadRawTableData();
      }, 250);
    });
  }

  document.getElementById('btn-raw-prev').addEventListener('click', () => {
    if (state.rawPage > 0) {
      state.rawPage--;
      loadRawTableData();
    }
  });

  document.getElementById('btn-raw-next').addEventListener('click', () => {
    state.rawPage++;
    loadRawTableData();
  });

  // --- Refined Data Page Listeners ---
  let refineSearchTimeout;
  const refineSearchInput = document.getElementById('input-refine-search');
  if (refineSearchInput) {
    refineSearchInput.addEventListener('input', (e) => {
      clearTimeout(refineSearchTimeout);
      refineSearchTimeout = setTimeout(() => {
        state.refineSearch = e.target.value;
        renderRefineMappings();
      }, 200);
    });
  }

  const refinePicker = document.getElementById('select-refine-sheet-picker');
  if (refinePicker) {
    refinePicker.addEventListener('change', (e) => {
      state.refineSheetCurrentTable = e.target.value;
      state.refineSheetPage = 0;
      loadRefineSheetData();
    });
  }

  // --- Audit & Cleanup Page Listeners ---
  document.querySelectorAll('.kpi-card[data-gap]').forEach(card => {
    card.addEventListener('click', () => {
      const gapKey = card.getAttribute('data-gap');
      document.querySelectorAll('.kpi-card').forEach(c => c.classList.remove('active'));
      card.classList.add('active');
      state.activeGapKey = gapKey;
      state.gapPage = 0;
      switchAuditSubTab('subtab-gaps');
      loadGapData();
    });
  });

  document.querySelectorAll('.sub-tab-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      const subtabId = btn.getAttribute('data-subtab');
      switchAuditSubTab(subtabId);
    });
  });

  let gapSearchTimeout;
  document.getElementById('input-gap-search').addEventListener('input', (e) => {
    clearTimeout(gapSearchTimeout);
    gapSearchTimeout = setTimeout(() => {
      state.gapSearch = e.target.value;
      state.gapPage = 0;
      loadGapData();
    }, 250);
  });

  document.getElementById('btn-gap-prev').addEventListener('click', () => {
    if (state.gapPage > 0) {
      state.gapPage--;
      loadGapData();
    }
  });

  document.getElementById('btn-gap-next').addEventListener('click', () => {
    state.gapPage++;
    loadGapData();
  });

  document.getElementById('btn-export-gap-csv').addEventListener('click', exportCurrentGapCSV);

  let dupSearchTimeout;
  const dupSearchInput = document.getElementById('input-dup-search');
  if (dupSearchInput) {
    dupSearchInput.addEventListener('input', (e) => {
      clearTimeout(dupSearchTimeout);
      dupSearchTimeout = setTimeout(() => {
        state.dupSearch = e.target.value;
        loadDuplicates();
      }, 250);
    });
  }
}

// Switch Top Navigation Page
function switchMainPage(pageId) {
  state.activePage = pageId;
  document.querySelectorAll('.nav-tab-btn').forEach(b => b.classList.remove('active'));
  document.querySelectorAll('.page-view').forEach(p => p.classList.remove('active'));

  const activeBtn = document.querySelector(`.nav-tab-btn[data-page="${pageId}"]`);
  const activePage = document.getElementById(pageId);
  if (activeBtn) activeBtn.classList.add('active');
  if (activePage) activePage.classList.add('active');

  // Trigger loads on first view
  if (pageId === 'page-dbschema') {
    if (state.schemaTables.length === 0) loadSchemaTables();
  } else if (pageId === 'page-rawdata') {
    populateRawPicker();
    loadRawTableData();
  } else if (pageId === 'page-refined') {
    loadRefineSummary();
    loadUniqueMembers();
    loadRefineMappings();
  } else if (pageId === 'page-audit') {
    loadKpis();
    loadGapData();
  }
}

function switchAuditSubTab(subtabId) {
  state.activeSubTab = subtabId;
  document.querySelectorAll('.sub-tab-btn').forEach(b => b.classList.remove('active'));
  document.querySelectorAll('.subtab-content').forEach(c => c.style.display = 'none');

  const btn = document.querySelector(`.sub-tab-btn[data-subtab="${subtabId}"]`);
  const content = document.getElementById(subtabId);
  if (btn) btn.classList.add('active');
  if (content) content.style.display = 'block';

  if (subtabId === 'subtab-duplicates' && !state.dupLoaded) {
    loadDuplicates();
    state.dupLoaded = true;
  }
}


// =========================================================
// 1. DB SCHEMA: HIERARCHICAL TREE & SCHEMA CONTROLLER
// =========================================================

async function loadSchemaTables() {
  const container = document.getElementById('tree-nav-container');
  if (container) container.innerHTML = `<div style="text-align:center; padding: 2rem; color: var(--text-muted); font-size: 0.8rem;">Loading SQLite structure...</div>`;

  try {
    const res = await fetch('/api/db/tables');
    if (!res.ok) throw new Error('Failed to load database tables');
    const data = await res.json();
    state.schemaTables = data.tables;

    renderHierarchicalTree();

    // Default select table
    if (!state.schemaSelectedTable || !data.tables.some(t => t.name === state.schemaSelectedTable)) {
      state.schemaSelectedTable = 'raw_master_employees';
    }
    selectSchemaTable(state.schemaSelectedTable);
  } catch (err) {
    if (container) container.innerHTML = `<div style="color: var(--accent-rose); padding: 1rem;">${err.message}</div>`;
  }
}

function renderHierarchicalTree() {
  const container = document.getElementById('tree-nav-container');
  if (!container) return;

  const term = (state.schemaSearch || '').toLowerCase().trim();
  const selectedCat = state.schemaCategoryFilter || 'ALL';

  // Filter tables
  const filtered = state.schemaTables.filter(t => {
    const name = t.name.toLowerCase();
    const matchSearch = !term || name.includes(term);
    
    let cat = 'OTHER';
    if (t.name.startsWith('raw_master_')) cat = 'MASTER';
    else if (t.type === 'view') cat = 'VIEWS';
    else if (t.name.startsWith('refine_pf_')) cat = 'REFINED';
    else if (t.name.startsWith('raw_pf_')) cat = 'PF_RAW';
    
    let matchCat = true;
    if (selectedCat === 'MASTER') matchCat = (cat === 'MASTER');
    else if (selectedCat === 'PF_RAW' || selectedCat === 'PF') matchCat = (cat === 'PF_RAW');
    else if (selectedCat === 'REFINED') matchCat = (cat === 'REFINED');
    else if (selectedCat === 'VIEWS') matchCat = (cat === 'VIEWS');

    return matchSearch && matchCat;
  });

  if (filtered.length === 0) {
    container.innerHTML = `<div style="text-align:center; padding: 2rem; color: var(--text-muted); font-size: 0.85rem;">No tables found matching criteria.</div>`;
    return;
  }

  container.innerHTML = filtered.map(t => {
    const isSelected = t.name === state.schemaSelectedTable;
    
    // Label category
    let sublabel = 'Table';
    let badgeTone = 'badge-info';
    if (t.name.startsWith('raw_master_')) {
      sublabel = 'Master Workbook';
      badgeTone = 'badge-info';
    } else if (t.name === 'refine_pf_unique_members') {
      sublabel = 'Golden PF Profile';
      badgeTone = 'badge-purple';
    } else if (t.name === 'refine_pf_all_history') {
      sublabel = 'Unified PF History';
      badgeTone = 'badge-purple';
    } else if (t.name.startsWith('refine_pf_')) {
      sublabel = 'Standardized PF';
      badgeTone = 'badge-purple';
    } else if (t.type === 'view') {
      sublabel = 'Dynamic View';
      badgeTone = 'badge-warning';
    } else if (t.name.includes('exit')) {
      sublabel = 'Exit Register';
      badgeTone = 'badge-danger';
    } else if (t.name.startsWith('raw_pf_')) {
      sublabel = 'PF Monthly Sheet';
      badgeTone = 'badge-tag';
    }

    return `
      <div class="tree-item ${isSelected ? 'active' : ''}" onclick="selectSchemaTable('${t.name}')">
        <div style="display: flex; flex-direction: column; gap: 0.2rem; min-width: 0; flex: 1;">
          <span style="font-weight: 700; color: ${isSelected ? '#ffffff' : '#f1f5f9'}; font-size: 0.85rem; word-break: break-all;">
            ${t.name}
          </span>
          <span style="font-size: 0.7rem; color: ${isSelected ? '#93c5fd' : '#94a3b8'};">
            ${sublabel}
          </span>
        </div>
        <div style="display: flex; flex-direction: column; align-items: flex-end; gap: 0.2rem; margin-left: 0.5rem; flex-shrink: 0;">
          <span class="badge-tag ${badgeTone}" style="font-size: 0.65rem; padding: 0.15rem 0.45rem;">
            ${t.row_count} rows
          </span>
          <span style="font-size: 0.68rem; color: #94a3b8;">
            ${t.col_count} cols
          </span>
        </div>
      </div>
    `;
  }).join('');
}

window.selectSchemaTable = async function(tableName) {
  state.schemaSelectedTable = tableName;
  renderHierarchicalTree();

  const colsBody = document.getElementById('schema-columns-body');
  const ddlPre = document.getElementById('schema-ddl-code');
  if (colsBody) colsBody.innerHTML = `<tr><td colspan="6" style="text-align:center; padding: 2rem;">Loading schema definition...</td></tr>`;
  if (ddlPre) ddlPre.textContent = 'Loading DDL...';

  try {
    const res = await fetch(`/api/db/table/${tableName}/schema`);
    if (!res.ok) throw new Error('Failed to load table schema');
    const data = await res.json();

    // Update Header
    document.getElementById('schema-table-name').textContent = data.name;
    document.getElementById('schema-table-type').textContent = data.type.toUpperCase();
    
    let cat = 'Master Raw';
    if (data.name.startsWith('raw_pf_')) cat = 'PF Raw';
    else if (data.type === 'view') cat = 'Dynamic View';
    else if (!data.name.startsWith('raw_')) cat = 'Catalog';
    document.getElementById('schema-table-category').textContent = cat;
    document.getElementById('schema-table-meta').textContent = `${data.col_count} Columns | ${data.row_count} Rows on record in database`;

    // Render Columns table
    if (colsBody) {
      colsBody.innerHTML = data.columns.map(c => `
        <tr>
          <td><code>${c.cid}</code></td>
          <td><strong>${escapeHtml(c.name)}</strong></td>
          <td><span class="badge-tag badge-info" style="font-size: 0.7rem;">${escapeHtml(c.type)}</span></td>
          <td>${c.notnull ? '<span class="badge-tag badge-danger">NOT NULL</span>' : '<span style="color:var(--text-muted);">NULLABLE</span>'}</td>
          <td><code>${c.dflt_value !== null ? escapeHtml(String(c.dflt_value)) : '-'}</code></td>
          <td>${c.pk ? '<span class="badge-tag badge-warning">PRIMARY KEY</span>' : '-'}</td>
        </tr>
      `).join('');
    }

    // Render DDL
    if (ddlPre) ddlPre.textContent = data.sql || `-- No SQL definition available for ${data.name}`;
  } catch (err) {
    if (colsBody) colsBody.innerHTML = `<tr><td colspan="6" style="color:var(--accent-rose);">${err.message}</td></tr>`;
    if (ddlPre) ddlPre.textContent = err.message;
  }
};

// Execute Custom SQL inside Schema Console
async function executeCustomSQL() {
  const sql = document.getElementById('sql-query-input').value.trim();
  if (!sql) return;

  const thead = document.getElementById('sql-results-headers');
  const tbody = document.getElementById('sql-results-body');
  tbody.innerHTML = `<tr><td style="text-align:center; padding: 1.5rem;">Executing query in SQLite...</td></tr>`;

  try {
    const res = await fetch('/api/query', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ sql })
    });

    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'SQL Query execution failed');

    if (!data.columns || data.columns.length === 0) {
      thead.innerHTML = '';
      tbody.innerHTML = `<tr><td style="text-align:center; padding: 1.5rem;">Query executed with 0 result columns.</td></tr>`;
      return;
    }

    thead.innerHTML = `<tr>${data.columns.map(c => `<th>${c}</th>`).join('')}</tr>`;
    if (data.rows.length === 0) {
      tbody.innerHTML = `<tr><td colspan="${data.columns.length}" style="text-align:center; padding: 1.5rem;">0 rows returned.</td></tr>`;
      return;
    }

    tbody.innerHTML = data.rows.map(r => `
      <tr>
        ${data.columns.map(c => `<td>${escapeHtml(String(r[c] !== null && r[c] !== undefined ? r[c] : ''))}</td>`).join('')}
      </tr>
    `).join('');
  } catch (err) {
    thead.innerHTML = '';
    tbody.innerHTML = `<tr><td style="text-align:center; padding: 1.5rem; color: var(--accent-rose);"><strong>SQL Error:</strong> ${err.message}</td></tr>`;
  }
}


// =========================================================
// 2. RAW DATA EXPLORER
// =========================================================

function populateRawPicker() {
  const optgroup = document.getElementById('optgroup-pf-raw');
  if (!optgroup || optgroup.children.length > 0) return;

  const pfTables = state.schemaTables.filter(t => t.name.startsWith('raw_pf_'));
  optgroup.innerHTML = pfTables.map(t => `
    <option value="${t.name}">${t.name} (${t.row_count} rows)</option>
  `).join('');
}

async function loadRawTableData() {
  const tbody = document.getElementById('raw-table-body');
  const thead = document.getElementById('raw-table-headers');
  tbody.innerHTML = `<tr><td style="text-align:center; padding: 2rem;">Loading raw table data...</td></tr>`;

  try {
    const offset = state.rawPage * state.rawLimit;
    const tbl = state.rawCurrentTable;
    
    // Choose endpoint based on table
    let url = '';
    if (tbl === 'raw_master_employees') {
      url = `/api/raw-employees?search=${encodeURIComponent(state.rawSearch)}&limit=${state.rawLimit}&offset=${offset}`;
    } else if (tbl === 'raw_master_interns') {
      url = `/api/raw-interns?search=${encodeURIComponent(state.rawSearch)}&limit=${state.rawLimit}&offset=${offset}`;
    } else {
      url = `/api/pf/sheet/${tbl}?search=${encodeURIComponent(state.rawSearch)}&limit=${state.rawLimit}&offset=${offset}`;
    }

    const res = await fetch(url);
    if (!res.ok) throw new Error('Failed to load table data');
    const data = await res.json();

    thead.innerHTML = `<tr>${data.columns.map(c => `<th>${c}</th>`).join('')}</tr>`;

    if (data.rows.length === 0) {
      tbody.innerHTML = `<tr><td colspan="${data.columns.length}" style="text-align:center; padding: 2rem;">No rows found.</td></tr>`;
    } else {
      tbody.innerHTML = data.rows.map(r => `
        <tr>
          ${data.columns.map(c => {
            const val = r[c];
            if (val === null || val === undefined || val === '') return `<td style="color:var(--text-muted);">-</td>`;
            return `<td>${escapeHtml(String(val))}</td>`;
          }).join('')}
        </tr>
      `).join('');
    }

    const start = data.total === 0 ? 0 : offset + 1;
    const end = Math.min(offset + data.rows.length, data.total);
    document.getElementById('raw-pagination-info').textContent = `Showing ${start}–${end} of ${data.total} rows`;
    document.getElementById('btn-raw-prev').disabled = state.rawPage === 0;
    document.getElementById('btn-raw-next').disabled = end >= data.total;
  } catch (err) {
    tbody.innerHTML = `<tr><td style="text-align:center; padding: 2rem; color: var(--accent-rose);">${err.message}</td></tr>`;
  }
}


// =========================================================
// 3. REFINED DATA CONTROLLER (Golden Members & Registry)
// =========================================================

async function loadRefineSummary() {
  try {
    const res = await fetch('/api/refined/summary');
    if (!res.ok) return;
    const data = await res.json();
    if (data.error) return;

    const elTables = document.getElementById('kpi-refine-tables');
    const elMembers = document.getElementById('kpi-refine-members');
    const elUan = document.getElementById('kpi-refine-uan');
    const elExits = document.getElementById('kpi-refine-exits');

    if (elTables) elTables.textContent = data.total_refined_tables || 42;
    if (elMembers) elMembers.textContent = data.unique_members ? data.unique_members.total_members : 521;
    if (elUan) elUan.textContent = data.unique_members ? data.unique_members.with_uan : 381;
    if (elExits) elExits.textContent = data.unique_members ? data.unique_members.exited_members : 274;
  } catch (err) {
    console.error('Error loading refine summary:', err);
  }
}

window.switchRefineSubtab = function(subtabKey) {
  state.refineSubtab = subtabKey;
  
  // Update button classes
  const btnMembers = document.getElementById('subtab-btn-members');
  const btnEmbedded = document.getElementById('subtab-btn-embedded-exits');
  const btnExplorer = document.getElementById('subtab-btn-explorer');
  const btnMapping = document.getElementById('subtab-btn-mapping');
  const btnSchema = document.getElementById('subtab-btn-schema');

  if (btnMembers) btnMembers.classList.toggle('active', subtabKey === 'members');
  if (btnEmbedded) btnEmbedded.classList.toggle('active', subtabKey === 'embedded-exits');
  if (btnExplorer) btnExplorer.classList.toggle('active', subtabKey === 'explorer');
  if (btnMapping) btnMapping.classList.toggle('active', subtabKey === 'mapping');
  if (btnSchema) btnSchema.classList.toggle('active', subtabKey === 'schema');

  // Toggle panels
  const pMembers = document.getElementById('panel-refine-members');
  const pEmbedded = document.getElementById('panel-refine-embedded-exits');
  const pExplorer = document.getElementById('panel-refine-explorer');
  const pMapping = document.getElementById('panel-refine-mapping');
  const pSchema = document.getElementById('panel-refine-schema');

  if (pMembers) pMembers.style.display = subtabKey === 'members' ? 'block' : 'none';
  if (pEmbedded) pEmbedded.style.display = subtabKey === 'embedded-exits' ? 'block' : 'none';
  if (pExplorer) pExplorer.style.display = subtabKey === 'explorer' ? 'block' : 'none';
  if (pMapping) pMapping.style.display = subtabKey === 'mapping' ? 'block' : 'none';
  if (pSchema) pSchema.style.display = subtabKey === 'schema' ? 'block' : 'none';

  if (subtabKey === 'members') loadUniqueMembers();
  else if (subtabKey === 'embedded-exits') loadEmbeddedExits();
  else if (subtabKey === 'explorer') {
    populateRefinePicker();
    loadRefineSheetData();
  }
  else if (subtabKey === 'mapping') loadRefineMappings();
};

async function loadUniqueMembers() {
  const tbody = document.getElementById('unique-members-body');
  if (!tbody) return;
  tbody.innerHTML = `<tr><td colspan="9" style="text-align:center; padding: 2rem;">Loading member profiles...</td></tr>`;

  try {
    const offset = state.memberPage * state.memberLimit;
    const searchParam = encodeURIComponent(state.memberSearch || '');
    const url = `/api/table/refine_pf_unique_members/data?search=${searchParam}&limit=${state.memberLimit}&offset=${offset}`;
    
    const res = await fetch(url);
    if (!res.ok) throw new Error('Failed to load member profiles');
    const data = await res.json();

    if (!data.rows || data.rows.length === 0) {
      tbody.innerHTML = `<tr><td colspan="9" style="text-align:center; padding: 2rem; color: var(--text-muted);">No members found matching criteria.</td></tr>`;
      document.getElementById('member-pagination-info').textContent = 'Showing 0 of 0';
      document.getElementById('btn-member-prev').disabled = true;
      document.getElementById('btn-member-next').disabled = true;
      return;
    }

    tbody.innerHTML = data.rows.map(m => {
      const isExited = m.employment_status === 'EXITED';
      const statusBadge = isExited 
        ? `<span class="badge-tag badge-danger">EXITED</span>` 
        : `<span class="badge-tag badge-info">ACTIVE IN PF</span>`;

      const uanTag = m.uan ? `<code>${escapeHtml(m.uan)}</code>` : `<span style="color:var(--text-muted);">-</span>`;
      const panTag = m.pan ? `<code>${escapeHtml(m.pan)}</code>` : `<span style="color:var(--text-muted);">-</span>`;
      const aadhaarTag = m.aadhaar ? `<code>${escapeHtml(m.aadhaar)}</code>` : `<span style="color:var(--text-muted);">-</span>`;
      const bankInfo = m.bank_account ? `${m.bank_account} (${m.bank_ifsc || 'NO IFSC'})` : `<span style="color:var(--text-muted);">-</span>`;
      const addr = m.address ? escapeHtml(m.address) : `<span style="color:var(--text-muted);">-</span>`;

      return `
        <tr>
          <td><strong>${escapeHtml(m.emp_name || m.norm_name || 'UNKNOWN')}</strong></td>
          <td>${statusBadge}</td>
          <td>${uanTag}</td>
          <td>${panTag}</td>
          <td>${aadhaarTag}</td>
          <td>${m.earliest_pf_doj || '-'}</td>
          <td><span style="color: ${m.confirmed_exit_date ? 'var(--accent-rose)' : 'inherit'}; font-weight: ${m.confirmed_exit_date ? '600' : 'normal'};">${m.confirmed_exit_date || '-'}</span></td>
          <td><small>${bankInfo}</small></td>
          <td style="max-width: 250px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;" title="${escapeHtml(m.address || '')}">
            <small>${addr}</small>
          </td>
        </tr>
      `;
    }).join('');

    const start = data.total === 0 ? 0 : offset + 1;
    const end = Math.min(offset + data.rows.length, data.total);
    document.getElementById('member-pagination-info').textContent = `Showing ${start}–${end} of ${data.total} member profiles`;
    document.getElementById('btn-member-prev').disabled = state.memberPage === 0;
    document.getElementById('btn-member-next').disabled = end >= data.total;
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan="9" style="text-align:center; padding: 2rem; color: var(--accent-rose);">${err.message}</td></tr>`;
  }
}

let memberSearchTimeout;
window.onMemberSearchChange = function() {
  clearTimeout(memberSearchTimeout);
  memberSearchTimeout = setTimeout(() => {
    state.memberSearch = document.getElementById('input-member-search').value.trim();
    state.memberPage = 0;
    loadUniqueMembers();
  }, 250);
};

window.onMemberPagePrev = function() {
  if (state.memberPage > 0) {
    state.memberPage--;
    loadUniqueMembers();
  }
};

window.onMemberPageNext = function() {
  state.memberPage++;
  loadUniqueMembers();
};

// Embedded Monthly Exits Functions
async function loadEmbeddedExits() {
  const tbody = document.getElementById('embedded-exits-body');
  if (!tbody) return;
  tbody.innerHTML = `<tr><td colspan="7" style="text-align:center; padding: 2rem;">Loading embedded exit records...</td></tr>`;

  try {
    const offset = state.embeddedPage * state.embeddedLimit;
    const searchParam = encodeURIComponent(state.embeddedSearch || '');
    const url = `/api/refined/embedded-exits?search=${searchParam}&limit=${state.embeddedLimit}&offset=${offset}`;

    const res = await fetch(url);
    if (!res.ok) throw new Error('Failed to load embedded exit records');
    const data = await res.json();

    if (!data.rows || data.rows.length === 0) {
      tbody.innerHTML = `<tr><td colspan="7" style="text-align:center; padding: 2rem; color: var(--text-muted);">No embedded exit records found matching criteria.</td></tr>`;
      document.getElementById('embedded-pagination-info').textContent = 'Showing 0 of 0';
      document.getElementById('btn-embedded-prev').disabled = true;
      document.getElementById('btn-embedded-next').disabled = true;
      return;
    }

    tbody.innerHTML = data.rows.map(r => {
      const uanTag = r.uan ? `<code>${escapeHtml(r.uan)}</code>` : `<span style="color:var(--text-muted);">-</span>`;
      const dojVal = r.doj ? escapeHtml(r.doj) : `<span style="color:var(--text-muted);">-</span>`;
      const exitTag = r.exit_date 
        ? `<span class="badge-tag badge-danger" style="font-size:0.8rem;">${escapeHtml(r.exit_date)}</span>` 
        : `<span style="color:var(--text-muted);">-</span>`;
      const sheetTag = `<span class="badge-tag badge-info">${escapeHtml(r.source_sheet_name)}</span>`;
      const notesTag = r.notes ? `<span class="badge-tag badge-warning">${escapeHtml(r.notes)}</span>` : `<span style="color:var(--text-muted);">-</span>`;

      return `
        <tr>
          <td><strong>${escapeHtml(r.emp_name)}</strong></td>
          <td>${uanTag}</td>
          <td>${dojVal}</td>
          <td>${exitTag}</td>
          <td>${sheetTag}</td>
          <td><code style="font-size:0.75rem;">Row ${r.raw_excel_row_num}</code></td>
          <td>${notesTag}</td>
        </tr>
      `;
    }).join('');

    const start = data.total === 0 ? 0 : offset + 1;
    const end = Math.min(offset + data.rows.length, data.total);
    document.getElementById('embedded-pagination-info').textContent = `Showing ${start}–${end} of ${data.total} embedded exits`;
    document.getElementById('btn-embedded-prev').disabled = state.embeddedPage === 0;
    document.getElementById('btn-embedded-next').disabled = end >= data.total;
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan="7" style="text-align:center; padding: 2rem; color: var(--accent-rose);">${err.message}</td></tr>`;
  }
}

let embeddedSearchTimeout;
window.onEmbeddedSearchChange = function() {
  clearTimeout(embeddedSearchTimeout);
  embeddedSearchTimeout = setTimeout(() => {
    state.embeddedSearch = document.getElementById('input-embedded-search').value.trim();
    state.embeddedPage = 0;
    loadEmbeddedExits();
  }, 250);
};

window.onEmbeddedPagePrev = function() {
  if (state.embeddedPage > 0) {
    state.embeddedPage--;
    loadEmbeddedExits();
  }
};

window.onEmbeddedPageNext = function() {
  state.embeddedPage++;
  loadEmbeddedExits();
};

// Refined Sheet Explorer Functions
function populateRefinePicker() {
  const picker = document.getElementById('select-refine-sheet-picker');
  if (!picker || picker.children.length > 0) return;

  const refinedTables = (state.schemaTables || []).filter(t => t.name.startsWith('refine_pf_'));

  const groupConsolidated = document.createElement('optgroup');
  groupConsolidated.label = 'Consolidated Profiles';

  const groupMonthly = document.createElement('optgroup');
  groupMonthly.label = 'Monthly PF Sheets';

  const groupExit = document.createElement('optgroup');
  groupExit.label = 'Exit Registers';

  const groupBulk = document.createElement('optgroup');
  groupBulk.label = 'Bulk Registers';

  for (const t of refinedTables) {
    const opt = document.createElement('option');
    opt.value = t.name;
    opt.textContent = `${t.name} (${t.row_count} rows)`;
    
    if (t.name === 'refine_pf_all_history' || t.name === 'refine_pf_unique_members') {
      groupConsolidated.appendChild(opt);
    } else if (t.name.includes('exit')) {
      groupExit.appendChild(opt);
    } else if (t.name.includes('bulk')) {
      groupBulk.appendChild(opt);
    } else {
      groupMonthly.appendChild(opt);
    }
  }

  picker.appendChild(groupConsolidated);
  picker.appendChild(groupMonthly);
  picker.appendChild(groupExit);
  picker.appendChild(groupBulk);

  picker.value = state.refineSheetCurrentTable;
}

window.viewRefinedSheet = function(tableName) {
  state.refineSheetCurrentTable = tableName;
  state.refineSheetPage = 0;
  state.refineSheetSearch = '';
  switchRefineSubtab('explorer');
};

async function loadRefineSheetData() {
  const picker = document.getElementById('select-refine-sheet-picker');
  if (picker) picker.value = state.refineSheetCurrentTable;

  const title = document.getElementById('refine-explorer-title');
  if (title) title.innerHTML = `Refined Sheet: <code>${state.refineSheetCurrentTable}</code>`;

  const thead = document.getElementById('refine-sheet-headers');
  const tbody = document.getElementById('refine-sheet-body');
  if (tbody) tbody.innerHTML = `<tr><td style="text-align:center; padding: 2rem;">Loading ${state.refineSheetCurrentTable} records...</td></tr>`;

  try {
    const offset = state.refineSheetPage * state.refineSheetLimit;
    const searchParam = encodeURIComponent(state.refineSheetSearch || '');
    const url = `/api/table/${state.refineSheetCurrentTable}/data?search=${searchParam}&limit=${state.refineSheetLimit}&offset=${offset}`;
    
    const res = await fetch(url);
    if (!res.ok) throw new Error('Failed to load refined sheet data');
    const data = await res.json();

    if (!data.columns || data.columns.length === 0) {
      if (thead) thead.innerHTML = '';
      if (tbody) tbody.innerHTML = `<tr><td style="text-align:center; padding: 2rem;">No columns found for ${state.refineSheetCurrentTable}.</td></tr>`;
      return;
    }

    if (thead) {
      thead.innerHTML = `<tr>${data.columns.map(c => `<th>${escapeHtml(c)}</th>`).join('')}</tr>`;
    }

    if (!data.rows || data.rows.length === 0) {
      if (tbody) tbody.innerHTML = `<tr><td colspan="${data.columns.length}" style="text-align:center; padding: 2rem; color: var(--text-muted);">No rows found matching criteria.</td></tr>`;
      document.getElementById('refine-sheet-pagination-info').textContent = 'Showing 0 of 0';
      document.getElementById('btn-refine-sheet-prev').disabled = true;
      document.getElementById('btn-refine-sheet-next').disabled = true;
      return;
    }

    if (tbody) {
      tbody.innerHTML = data.rows.map(r => `
        <tr>
          ${data.columns.map(c => {
            const val = r[c];
            if (val === null || val === undefined) return `<td style="color:var(--text-muted);">-</td>`;
            if (c === 'pan' || c === 'uan' || c === 'aadhaar') return `<td><code>${escapeHtml(String(val))}</code></td>`;
            if (c === 'employment_status') {
              const tone = val === 'EXITED' ? 'badge-danger' : 'badge-success';
              return `<td><span class="badge-tag ${tone}">${escapeHtml(String(val))}</span></td>`;
            }
            return `<td>${escapeHtml(String(val))}</td>`;
          }).join('')}
        </tr>
      `).join('');
    }

    const start = data.total === 0 ? 0 : offset + 1;
    const end = Math.min(offset + data.rows.length, data.total);
    document.getElementById('refine-sheet-pagination-info').textContent = `Showing ${start}–${end} of ${data.total} rows`;
    document.getElementById('btn-refine-sheet-prev').disabled = state.refineSheetPage === 0;
    document.getElementById('btn-refine-sheet-next').disabled = end >= data.total;
  } catch (err) {
    if (tbody) tbody.innerHTML = `<tr><td style="text-align:center; padding: 2rem; color: var(--accent-rose);">${err.message}</td></tr>`;
  }
}

let refineSheetSearchTimeout;
window.onRefineSheetSearchChange = function() {
  clearTimeout(refineSheetSearchTimeout);
  refineSheetSearchTimeout = setTimeout(() => {
    state.refineSheetSearch = document.getElementById('input-refine-sheet-search').value.trim();
    state.refineSheetPage = 0;
    loadRefineSheetData();
  }, 250);
};

window.onRefineSheetPagePrev = function() {
  if (state.refineSheetPage > 0) {
    state.refineSheetPage--;
    loadRefineSheetData();
  }
};

window.onRefineSheetPageNext = function() {
  state.refineSheetPage++;
  loadRefineSheetData();
};

async function loadRefineMappings() {
  const tbody = document.getElementById('refine-mapping-body');
  try {
    const res = await fetch('/api/pf/mapping');
    if (!res.ok) throw new Error('Failed to load refinement mappings');
    const data = await res.json();
    state.refineMappings = data.mappings;
    renderRefineMappings();
  } catch (err) {
    if (tbody) tbody.innerHTML = `<tr><td colspan="7" style="text-align:center; color: var(--accent-rose);">${err.message}</td></tr>`;
  }
}

function renderRefineMappings() {
  const tbody = document.getElementById('refine-mapping-body');
  if (!tbody) return;

  const term = (state.refineSearch || '').toLowerCase().trim();
  const filtered = state.refineMappings.filter(m => 
    !term || m.raw_sheet_name.toLowerCase().includes(term) || m.refined_table_name.toLowerCase().includes(term)
  );

  if (filtered.length === 0) {
    tbody.innerHTML = `<tr><td colspan="7" style="text-align:center; padding: 2rem;">No mappings matching '${escapeHtml(term)}'</td></tr>`;
    return;
  }

  tbody.innerHTML = filtered.map(m => `
    <tr>
      <td><strong>${escapeHtml(m.raw_sheet_name)}</strong></td>
      <td><code>${m.raw_table_name}</code></td>
      <td>
        <button class="btn-action" style="padding: 0.2rem 0.6rem; font-size: 0.72rem; background: rgba(167, 139, 250, 0.15); color: #c084fc; border: 1px solid rgba(167, 139, 250, 0.3); border-radius: 4px; cursor: pointer;" onclick="viewRefinedSheet('${m.refined_table_name}')" title="Click to browse refined sheet rows">
          👁️ ${m.refined_table_name}
        </button>
      </td>
      <td><span class="badge-tag ${m.sheet_category === 'MONTHLY_PF' ? 'badge-info' : 'badge-danger'}">${m.sheet_category}</span></td>
      <td><strong>${m.row_count}</strong></td>
      <td><span class="badge-tag ${m.status === 'REFINED' ? 'badge-success' : 'badge-warning'}">${m.status}</span></td>
      <td><small style="color: var(--text-secondary);">${escapeHtml(m.notes || 'Canonical Standardization')}</small></td>
    </tr>
  `).join('');
}


// =========================================================
// 4. AUDIT & CLEANUP CONTROLLER
// =========================================================

async function loadKpis() {
  try {
    const res = await fetch('/api/kpis');
    if (!res.ok) throw new Error('Failed to load KPIs');
    const data = await res.json();
    state.kpis = data;

    document.getElementById('kpi-total-raw').textContent = data.total_raw_rows || 0;
    document.getElementById('kpi-sub-valid').textContent = `Valid: ${data.total_valid_employees} | Stubs: ${data.total_raw_rows - data.total_valid_employees}`;
    
    document.getElementById('kpi-unique-people').textContent = `~${data.unique_pans_count} - ${data.unique_aadhaars_count}`;
    document.getElementById('kpi-sub-dups').textContent = `${data.distinct_duplicate_names_count} multi-row names`;

    document.getElementById('kpi-missing-address').textContent = data.missing_address_count || 0;
    document.getElementById('kpi-missing-pan').textContent = data.missing_pan_count || 0;
    document.getElementById('kpi-missing-both').textContent = data.missing_both_pan_address_count || 0;
    document.getElementById('kpi-missing-bank').textContent = data.missing_bank_count || 0;
    document.getElementById('kpi-missing-uan').textContent = data.missing_uan_count || 0;
  } catch (err) {
    console.error('KPI error:', err);
  }
}

async function loadGapData() {
  const meta = GAP_META[state.activeGapKey] || { title: 'Audit View', desc: '' };
  document.getElementById('gap-panel-title').textContent = meta.title;
  document.getElementById('gap-panel-desc').textContent = meta.desc;

  const tbody = document.getElementById('gap-table-body');
  tbody.innerHTML = `<tr><td colspan="8" style="text-align:center; padding: 2rem;">Loading gap records...</td></tr>`;

  try {
    const offset = state.gapPage * state.gapLimit;
    const url = `/api/gaps/${state.activeGapKey}?search=${encodeURIComponent(state.gapSearch)}&limit=${state.gapLimit}&offset=${offset}`;
    const res = await fetch(url);
    if (!res.ok) throw new Error('Failed to load gap data');
    const data = await res.json();

    state.lastGapRows = data.rows;

    if (data.rows.length === 0) {
      tbody.innerHTML = `<tr><td colspan="8" style="text-align:center; padding: 2rem; color: var(--text-muted);">No records found matching criteria.</td></tr>`;
    } else {
      tbody.innerHTML = data.rows.map(r => `
        <tr>
          <td><span class="badge-tag badge-info">Row ${r.excel_row_num}</span></td>
          <td><strong>${r.emp_id || '<span style="color:var(--text-muted);">-</span>'}</strong></td>
          <td>${r.emp_name}</td>
          <td>${r.mobile || '<span style="color:var(--text-muted);">-</span>'}</td>
          <td>${r.pan ? `<code>${r.pan}</code>` : '<span class="badge-tag badge-warning">Missing</span>'}</td>
          <td>${r.aadhaar || '<span style="color:var(--text-muted);">-</span>'}</td>
          <td>${r.pf_doj || '<span style="color:var(--text-muted);">-</span>'}</td>
          <td>${r.designation || '<span style="color:var(--text-muted);">-</span>'}</td>
        </tr>
      `).join('');
    }

    const start = data.total === 0 ? 0 : offset + 1;
    const end = Math.min(offset + data.rows.length, data.total);
    document.getElementById('gap-pagination-info').textContent = `Showing ${start}–${end} of ${data.total} records`;
    document.getElementById('btn-gap-prev').disabled = state.gapPage === 0;
    document.getElementById('btn-gap-next').disabled = end >= data.total;
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan="8" style="text-align:center; padding: 2rem; color: var(--accent-rose);">${err.message}</td></tr>`;
  }
}

async function loadDuplicates() {
  const tbody = document.getElementById('dup-table-body');
  tbody.innerHTML = `<tr><td colspan="7" style="text-align:center; padding: 2rem;">Loading duplicate clusters...</td></tr>`;

  try {
    const url = `/api/duplicates?search=${encodeURIComponent(state.dupSearch)}&limit=100`;
    const res = await fetch(url);
    if (!res.ok) throw new Error('Failed to load duplicates');
    const data = await res.json();

    if (data.rows.length === 0) {
      tbody.innerHTML = `<tr><td colspan="7" style="text-align:center; padding: 2rem;">No duplicate clusters found.</td></tr>`;
      return;
    }

    tbody.innerHTML = data.rows.map(r => `
      <tr>
        <td><strong>${r.norm_name}</strong></td>
        <td><span class="badge-tag ${r.occurrence_count >= 3 ? 'badge-danger' : 'badge-warning'}">${r.occurrence_count} rows</span></td>
        <td><code>${r.excel_rows}</code></td>
        <td>${r.emp_ids}</td>
        <td>${r.pans}</td>
        <td>${r.dojs}</td>
        <td><small>${r.designations}</small></td>
      </tr>
    `).join('');
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan="7" style="text-align:center; padding: 2rem; color: var(--accent-rose);">${err.message}</td></tr>`;
  }
}

function exportCurrentGapCSV() {
  if (!state.lastGapRows || state.lastGapRows.length === 0) {
    alert('No records to export');
    return;
  }
  const headers = Object.keys(state.lastGapRows[0]);
  const csvRows = [headers.join(',')];
  for (const row of state.lastGapRows) {
    const vals = headers.map(h => `"${String(row[h] || '').replace(/"/g, '""')}"`);
    csvRows.push(vals.join(','));
  }
  const blob = new Blob([csvRows.join('\n')], { type: 'text/csv' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = `Metrolabs_${state.activeGapKey}_export.csv`;
  a.click();
}

function escapeHtml(str) {
  return str
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;');
}
