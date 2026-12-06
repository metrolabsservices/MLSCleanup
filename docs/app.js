// Metrolabs Cleanup Engine - Hierarchical Controller

const DOCS_BASE_URL = 'https://s3.kodelipy.com/mlscleanup-docs/';

function docUrl(relPath) {
  const clean = String(relPath || '').replace(/\\/g, '/').replace(/^\/+/, '');
  if (!clean) return '#';
  return DOCS_BASE_URL + clean.split('/').map(seg => encodeURIComponent(seg)).join('/');
}

const state = {
  activePage: 'page-dbschema',
  
  // DB Schema State
  schemaTables: [],
  schemaSelectedTable: 'raw_master_employees',
  schemaActivePill: 'cols',
  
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
  refineTab: 'unique-pf',
  refineSubtab: 'explorer',
  memberFilter: 'all',
  refineMasterTable: 'refine_master_employees',
  refineMasterPage: 0,
  refineMasterLimit: 50,
  refineMasterSearch: '',
  uniqueMasterPage: 0,
  uniqueMasterLimit: 50,
  uniqueMasterSearch: '',
  uniqueMasterFilter: 'all',
  rawDocsTable: 'doc_file_catalog',
  rawDocsPage: 0,
  rawDocsLimit: 50,
  rawDocsSearch: '',
  rawDocsFilter: 'all',
  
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
document.addEventListener('DOMContentLoaded', async () => {
  setupEventListeners();
  if (window.__mlsAuthReady) {
    await window.__mlsAuthReady;
  }
  // Initial load DB Schema page
  loadSchemaTables();
});

function setupEventListeners() {
  // Global Refresh
  document.getElementById('btn-global-refresh').addEventListener('click', () => {
    if (state.activePage === 'page-dbschema') {
      loadSchemaTables();
    } else if (state.activePage === 'page-rawdocs') {
      loadDocsSummary();
      loadRawDocsData();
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
  const schemaPicker = document.getElementById('select-schema-table-picker');
  if (schemaPicker) {
    schemaPicker.addEventListener('change', (e) => {
      if (e.target.value) {
        selectSchemaTable(e.target.value);
      }
    });
  }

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
  const btnRunSql = document.getElementById('btn-run-sql');
  if (btnRunSql) {
    btnRunSql.addEventListener('click', executeCustomSQL);
  }
  
  const sqlInput = document.getElementById('sql-query-input');
  if (sqlInput) {
    sqlInput.addEventListener('keydown', (e) => {
      if (e.ctrlKey && e.key === 'Enter') {
        executeCustomSQL();
      }
    });
  }

  document.querySelectorAll('.preset-chip[data-sql]').forEach(chip => {
    chip.addEventListener('click', () => {
      const sql = chip.getAttribute('data-sql');
      const input = document.getElementById('sql-query-input');
      if (input) input.value = sql;
      if (state.schemaActivePill !== 'sql') {
        switchSchemaPill('sql');
      }
      executeCustomSQL();
    });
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
  } else if (pageId === 'page-rawdocs') {
    loadDocsSummary();
    loadRawDocsData();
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
  if (content) content.style.display = 'flex';

  if (subtabId === 'subtab-duplicates' && !state.dupLoaded) {
    loadDuplicates();
    state.dupLoaded = true;
  }
}


// =========================================================
// 1. DB SCHEMA: TOP TOOLBAR, PILLS & INTERACTIVE SQL CONTROLLER
// =========================================================

window.switchSchemaPill = function(pillKey) {
  state.schemaActivePill = pillKey;
  
  // Toggle active pill chips
  document.getElementById('pill-schema-cols')?.classList.toggle('active', pillKey === 'cols');
  document.getElementById('pill-schema-ddl')?.classList.toggle('active', pillKey === 'ddl');
  document.getElementById('pill-schema-sql')?.classList.toggle('active', pillKey === 'sql');
  
  // Toggle subviews
  const colsView = document.getElementById('subview-schema-cols');
  const ddlView = document.getElementById('subview-schema-ddl');
  const sqlView = document.getElementById('subview-schema-sql');
  
  if (colsView) colsView.style.display = (pillKey === 'cols') ? 'flex' : 'none';
  if (ddlView) ddlView.style.display = (pillKey === 'ddl') ? 'flex' : 'none';
  if (sqlView) sqlView.style.display = (pillKey === 'sql') ? 'flex' : 'none';
  
  // If switching to SQL, ensure query is populated and auto-execute if blank
  if (pillKey === 'sql') {
    const input = document.getElementById('sql-query-input');
    if (input && (!input.value || !input.value.trim())) {
      input.value = `SELECT * FROM [${state.schemaSelectedTable}] LIMIT 50;`;
    }
    const tbody = document.getElementById('sql-results-body');
    if (tbody && tbody.innerText.includes('Run query above or select a table')) {
      executeCustomSQL();
    }
  }
};

window.injectTableQuery = function(type) {
  const input = document.getElementById('sql-query-input');
  if (!input) return;
  
  const currentTable = state.schemaSelectedTable || 'raw_master_employees';
  if (type === 'select50') {
    input.value = `SELECT * FROM [${currentTable}] LIMIT 50;`;
  } else if (type === 'selectAll') {
    input.value = `SELECT * FROM [${currentTable}];`;
  } else if (type === 'count') {
    input.value = `SELECT COUNT(*) AS total_rows FROM [${currentTable}];`;
  }
  
  if (state.schemaActivePill !== 'sql') {
    switchSchemaPill('sql');
  }
  executeCustomSQL();
};

function populateSchemaTablePicker() {
  const picker = document.getElementById('select-schema-table-picker');
  if (!picker || !state.schemaTables || state.schemaTables.length === 0) return;

  // Categorize tables
  const masterRaw = [];
  const refinedPf = [];
  const pfRaw = [];
  const dynamicViews = [];
  const catalogsOther = [];

  state.schemaTables.forEach(t => {
    if (t.name.startsWith('raw_master_')) {
      masterRaw.push(t);
    } else if (t.name.startsWith('refine_pf_')) {
      refinedPf.push(t);
    } else if (t.name.startsWith('raw_pf_')) {
      pfRaw.push(t);
    } else if (t.type === 'view') {
      dynamicViews.push(t);
    } else {
      catalogsOther.push(t);
    }
  });

  // Sort master refined so unique_members, all_history, embedded_exits come first
  const priorityRefined = ['refine_pf_unique_members', 'refine_pf_all_history', 'refine_pf_embedded_exits'];
  refinedPf.sort((a, b) => {
    const idxA = priorityRefined.indexOf(a.name);
    const idxB = priorityRefined.indexOf(b.name);
    if (idxA !== -1 && idxB !== -1) return idxA - idxB;
    if (idxA !== -1) return -1;
    if (idxB !== -1) return 1;
    return a.name.localeCompare(b.name);
  });

  const renderGroup = (label, tables) => {
    if (tables.length === 0) return '';
    return `<optgroup label="${label} (${tables.length})">
      ${tables.map(t => `<option value="${t.name}">${t.name} (${t.row_count.toLocaleString()} rows)</option>`).join('')}
    </optgroup>`;
  };

  picker.innerHTML = [
    renderGroup('Refined PF Master & Sheets', refinedPf),
    renderGroup('Master Raw Workbooks', masterRaw),
    renderGroup('PF Raw Monthly Sheets', pfRaw),
    renderGroup('Dynamic SQL Views', dynamicViews),
    renderGroup('Catalogs & Staging Tables', catalogsOther)
  ].join('');

  picker.value = state.schemaSelectedTable || 'raw_master_employees';
}

async function loadSchemaTables() {
  try {
    const res = await fetch('/api/db/tables');
    if (!res.ok) throw new Error('Failed to load database tables');
    const data = await res.json();
    state.schemaTables = data.tables;

    // Default select table
    if (!state.schemaSelectedTable || !data.tables.some(t => t.name === state.schemaSelectedTable)) {
      state.schemaSelectedTable = 'refine_pf_all_history';
    }

    populateSchemaTablePicker();
    selectSchemaTable(state.schemaSelectedTable);
  } catch (err) {
    console.error('Error loading schema tables:', err);
  }
}

window.selectSchemaTable = async function(tableName) {
  state.schemaSelectedTable = tableName;
  
  const picker = document.getElementById('select-schema-table-picker');
  if (picker && picker.value !== tableName) {
    picker.value = tableName;
  }

  const colsBody = document.getElementById('schema-columns-body');
  const ddlPre = document.getElementById('schema-ddl-code');
  if (colsBody) colsBody.innerHTML = `<tr><td colspan="6" style="text-align:center; padding: 2rem;">Loading schema definition for <strong>${escapeHtml(tableName)}</strong>...</td></tr>`;
  if (ddlPre) ddlPre.textContent = `Loading DDL for ${tableName}...`;

  // Pre-inject select query into SQL Console
  const sqlInput = document.getElementById('sql-query-input');
  if (sqlInput) {
    sqlInput.value = `SELECT * FROM [${tableName}] LIMIT 50;`;
  }

  try {
    const res = await fetch(`/api/db/table/${tableName}/schema`);
    if (!res.ok) throw new Error('Failed to load table schema');
    const data = await res.json();

    // Update Badges
    const typeBadge = document.getElementById('schema-table-type');
    if (typeBadge) typeBadge.textContent = data.type.toUpperCase();
    
    let cat = 'Master Raw';
    if (data.name.startsWith('raw_pf_')) cat = 'PF Raw';
    else if (data.name.startsWith('refine_pf_')) cat = 'Refined PF';
    else if (data.type === 'view') cat = 'Dynamic View';
    else if (!data.name.startsWith('raw_')) cat = 'Catalog';
    
    const catBadge = document.getElementById('schema-table-category');
    if (catBadge) catBadge.textContent = cat;

    const metaBadge = document.getElementById('schema-table-meta');
    if (metaBadge) metaBadge.textContent = `${data.col_count} Columns | ${data.row_count.toLocaleString()} Rows`;

    // Render Columns table
    if (colsBody) {
      colsBody.innerHTML = data.columns.map(c => `
        <tr>
          <td><code style="color: #94a3b8;">${c.cid}</code></td>
          <td><strong style="color: #f8fafc;">${escapeHtml(c.name)}</strong></td>
          <td><span class="badge-tag badge-info" style="font-size: 0.72rem;">${escapeHtml(c.type)}</span></td>
          <td>${c.notnull ? '<span class="badge-tag badge-danger">NOT NULL</span>' : '<span style="color:var(--text-muted); font-size: 0.75rem;">NULLABLE</span>'}</td>
          <td><code>${c.dflt_value !== null ? escapeHtml(String(c.dflt_value)) : '-'}</code></td>
          <td>${c.pk ? '<span class="badge-tag badge-warning">PRIMARY KEY</span>' : '-'}</td>
        </tr>
      `).join('');
    }

    // Render DDL
    if (ddlPre) ddlPre.textContent = data.sql || `-- No SQL definition available for ${data.name}`;

    // If currently on SQL runner subview, execute immediately to display records
    if (state.schemaActivePill === 'sql') {
      executeCustomSQL();
    }
  } catch (err) {
    if (colsBody) colsBody.innerHTML = `<tr><td colspan="6" style="color:var(--accent-rose); padding: 1.5rem;">${err.message}</td></tr>`;
    if (ddlPre) ddlPre.textContent = err.message;
  }
};

// Execute Custom SQL inside Schema Console
async function executeCustomSQL() {
  const sql = document.getElementById('sql-query-input').value.trim();
  if (!sql) return;

  const thead = document.getElementById('sql-results-headers');
  const tbody = document.getElementById('sql-results-body');
  const statSpan = document.getElementById('sql-results-stat');
  tbody.innerHTML = `<tr><td style="text-align:center; padding: 2rem;">Executing query in SQLite...</td></tr>`;
  if (statSpan) statSpan.textContent = 'Executing...';

  const tStart = performance.now();

  try {
    const res = await fetch('/api/query', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ sql })
    });

    const data = await res.json();
    const tDuration = Math.round(performance.now() - tStart);

    if (!res.ok) throw new Error(data.detail || 'SQL Query execution failed');

    if (!data.columns || data.columns.length === 0) {
      thead.innerHTML = '';
      tbody.innerHTML = `<tr><td style="text-align:center; padding: 1.5rem;">Query executed with 0 result columns.</td></tr>`;
      if (statSpan) statSpan.textContent = `Executed in ${tDuration}ms (0 columns)`;
      return;
    }

    thead.innerHTML = `<tr>${data.columns.map(c => `<th>${escapeHtml(c)}</th>`).join('')}</tr>`;
    if (data.rows.length === 0) {
      tbody.innerHTML = `<tr><td colspan="${data.columns.length}" style="text-align:center; padding: 2rem; color: var(--text-muted);">0 rows returned.</td></tr>`;
      if (statSpan) statSpan.textContent = `Returned 0 rows in ${tDuration}ms`;
      return;
    }

    tbody.innerHTML = data.rows.map(r => `
      <tr>
        ${data.columns.map(c => `<td>${escapeHtml(String(r[c] !== null && r[c] !== undefined ? r[c] : ''))}</td>`).join('')}
      </tr>
    `).join('');

    if (statSpan) {
      statSpan.textContent = `Returned ${data.count.toLocaleString()} rows (${data.columns.length} cols) in ${tDuration}ms`;
    }
  } catch (err) {
    thead.innerHTML = '';
    tbody.innerHTML = `<tr><td style="text-align:center; padding: 2rem; color: var(--accent-rose);"><strong>SQL Error:</strong> ${escapeHtml(err.message)}</td></tr>`;
    if (statSpan) statSpan.textContent = 'Query failed';
  }
}


// =========================================================
// 2. REFINED DATA CONTROLLER (Golden Members & Registry)
// =========================================================

async function loadRefineSummary() {
  try {
    const res = await fetch('/api/refined/summary');
    if (!res.ok) return;
    const data = await res.json();
    if (data.error) return;

    const u = data.unique_members || {};
    const setTxt = (id, val) => {
      const el = document.getElementById(id);
      if (el && val !== undefined && val !== null) el.textContent = val;
    };

    setTxt('kpi-refine-tables', data.total_refined_tables ?? 0);
    setTxt('kpi-refine-members', u.total_members ?? 0);
    setTxt('badge-unique-pf-meta', `${u.with_uan ?? 0} UANs · ${u.exited_members ?? 0} Exits`);
    setTxt('count-sub-embedded', data.embedded_exits_count ?? 0);

    const um = data.unique_master || {};
    setTxt('kpi-refine-master-tables', data.master_tables_count ?? 0);
    setTxt('kpi-unique-master', um.total_members ?? 0);
    setTxt('badge-unique-master-meta', `${um.with_uan ?? 0} UANs · ${um.with_pan ?? 0} PANs`);

    setTxt('cnt-mfilter-all', um.total_members ?? 0);
    setTxt('cnt-mfilter-active', um.active_members ?? 0);
    setTxt('cnt-mfilter-exited', um.exited_members ?? 0);
    setTxt('cnt-mfilter-missing_uan', um.missing_uan ?? 0);
    setTxt('cnt-mfilter-missing_pan', um.missing_pan ?? 0);
    setTxt('cnt-mfilter-missing_aadhaar', um.missing_aadhaar ?? 0);
    setTxt('cnt-mfilter-missing_all3', um.missing_all3 ?? 0);

    setTxt('cnt-filter-all', u.total_members ?? 0);
    setTxt('cnt-filter-active', u.active_members ?? 0);
    setTxt('cnt-filter-exited', u.exited_members ?? 0);
    setTxt('cnt-filter-missing_uan', u.missing_uan ?? 0);
    setTxt('cnt-filter-missing_pan', u.missing_pan ?? 0);
    setTxt('cnt-filter-missing_aadhaar', u.missing_aadhaar ?? 0);
    setTxt('cnt-filter-missing_all3', u.missing_all3 ?? 0);

    const sub = document.getElementById('refine-members-subtitle');
    if (sub && data.total_history_rows !== undefined) {
      sub.textContent = `Deduplicated golden employee profiles compiled from ${Number(data.total_history_rows).toLocaleString()} longitudinal PF rows.`;
    }
  } catch (err) {
    console.error('Error loading refine summary:', err);
  }
}

window.switchRefineTab = function(tabKey, filterKey) {
  state.refineTab = tabKey;
  ['refined-pf', 'refined-master', 'unique-pf', 'unique-master'].forEach(k => {
    document.getElementById(`tab-btn-${k}`)?.classList.toggle('active', k === tabKey);
    const panel = document.getElementById(`tab-panel-${k}`);
    if (panel) panel.style.display = (k === tabKey) ? 'flex' : 'none';
  });

  if (tabKey === 'refined-pf') {
    switchRefineSubtab(state.refineSubtab || 'explorer');
  } else if (tabKey === 'refined-master') {
    loadRefineMasterData();
  } else if (tabKey === 'unique-pf') {
    if (filterKey) {
      setMemberFilter(filterKey);
    } else {
      loadUniqueMembers();
    }
  } else if (tabKey === 'unique-master') {
    loadUniqueMaster();
  }
};

window.switchRefineSubtab = function(subtabKey) {
  state.refineSubtab = subtabKey;
  ['explorer', 'embedded-exits', 'mapping', 'schema'].forEach(k => {
    document.getElementById(`subtab-btn-${k}`)?.classList.toggle('active', k === subtabKey);
    const panel = document.getElementById(`panel-refine-${k}`);
    if (panel) panel.style.display = (k === subtabKey) ? 'flex' : 'none';
  });

  if (subtabKey === 'explorer') {
    populateRefinePicker();
    loadRefineSheetData();
  } else if (subtabKey === 'embedded-exits') {
    loadEmbeddedExits();
  } else if (subtabKey === 'mapping') {
    loadRefineMappings();
  }
};

window.setMemberFilter = function(filterKey) {
  state.memberFilter = filterKey || 'all';
  state.memberPage = 0;
  ['all', 'active', 'exited', 'missing_uan', 'missing_pan', 'missing_aadhaar', 'missing_all3'].forEach(k => {
    document.getElementById(`filter-pill-${k}`)?.classList.toggle('active', k === state.memberFilter);
  });
  loadUniqueMembers();
};

window.exportUniqueMembersCsv = async function() {
  const searchParam = encodeURIComponent(state.memberSearch || '');
  const filterParam = (state.memberFilter && state.memberFilter !== 'all') ? `&filter=${encodeURIComponent(state.memberFilter)}` : '';
  const url = `/api/table/refine_pf_unique_members/data?search=${searchParam}${filterParam}&limit=2000&offset=0`;
  const res = await fetch(url);
  if (!res.ok) return;
  const data = await res.json();
  if (!data.rows || !data.rows.length) return;
  const cols = data.columns;
  const csv = [
    cols.join(','),
    ...data.rows.map(r => cols.map(c => `"${String(r[c] ?? '').replace(/"/g, '""')}"`).join(','))
  ].join('\n');
  const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = `unique_members_${state.memberFilter || 'all'}.csv`;
  a.click();
};

// =========================================================
// REFINED MASTER & UNIQUE MASTER CONTROLLERS
// =========================================================

async function loadRefineMasterData() {
  const tbody = document.getElementById('refine-master-body');
  const thead = document.getElementById('refine-master-headers');
  if (!tbody || !thead) return;
  tbody.innerHTML = `<tr><td style="text-align:center; padding: 2rem;">Loading refined master records...</td></tr>`;

  try {
    const offset = state.refineMasterPage * state.refineMasterLimit;
    const searchParam = encodeURIComponent(state.refineMasterSearch || '');
    const url = `/api/table/${state.refineMasterTable}/data?search=${searchParam}&limit=${state.refineMasterLimit}&offset=${offset}`;
    const res = await fetch(url);
    if (!res.ok) throw new Error('Failed to load refined master table');
    const data = await res.json();

    thead.innerHTML = `<tr>${data.columns.map(c => `<th>${escapeHtml(c)}</th>`).join('')}</tr>`;
    if (!data.rows || data.rows.length === 0) {
      tbody.innerHTML = `<tr><td colspan="${data.columns.length}" style="text-align:center; padding: 2rem;">No records found.</td></tr>`;
    } else {
      tbody.innerHTML = data.rows.map(r => `
        <tr>${data.columns.map(c => {
          const val = r[c];
          if (val === null || val === undefined || val === '') return `<td style="color:var(--text-muted);">-</td>`;
          return `<td>${escapeHtml(String(val))}</td>`;
        }).join('')}</tr>
      `).join('');
    }
    const start = data.total === 0 ? 0 : offset + 1;
    const end = Math.min(offset + (data.rows ? data.rows.length : 0), data.total);
    document.getElementById('refine-master-pagination-info').textContent = `Showing ${start}–${end} of ${data.total} rows`;
    document.getElementById('btn-refine-master-prev').disabled = state.refineMasterPage === 0;
    document.getElementById('btn-refine-master-next').disabled = end >= data.total;
  } catch (err) {
    tbody.innerHTML = `<tr><td style="text-align:center; padding: 2rem; color: var(--accent-rose);">${escapeHtml(err.message)}</td></tr>`;
  }
}

window.onRefineMasterTableChange = function() {
  state.refineMasterTable = document.getElementById('select-refine-master-picker').value;
  state.refineMasterPage = 0;
  loadRefineMasterData();
};

let refineMasterSearchTimeout;
window.onRefineMasterSearchChange = function() {
  clearTimeout(refineMasterSearchTimeout);
  refineMasterSearchTimeout = setTimeout(() => {
    state.refineMasterSearch = document.getElementById('input-refine-master-search').value.trim();
    state.refineMasterPage = 0;
    loadRefineMasterData();
  }, 250);
};

window.onRefineMasterPagePrev = function() {
  if (state.refineMasterPage > 0) {
    state.refineMasterPage--;
    loadRefineMasterData();
  }
};

window.onRefineMasterPageNext = function() {
  state.refineMasterPage++;
  loadRefineMasterData();
};

async function loadUniqueMaster() {
  const tbody = document.getElementById('unique-master-body');
  const thead = document.getElementById('unique-master-headers');
  if (!tbody || !thead) return;
  tbody.innerHTML = `<tr><td style="text-align:center; padding: 2rem;">Loading unique master profiles...</td></tr>`;

  try {
    const offset = state.uniqueMasterPage * state.uniqueMasterLimit;
    const searchParam = encodeURIComponent(state.uniqueMasterSearch || '');
    const filterParam = (state.uniqueMasterFilter && state.uniqueMasterFilter !== 'all') ? `&filter=${encodeURIComponent(state.uniqueMasterFilter)}` : '';
    const url = `/api/table/refine_master_unique_employees/data?search=${searchParam}${filterParam}&limit=${state.uniqueMasterLimit}&offset=${offset}`;
    const res = await fetch(url);
    if (!res.ok) throw new Error('Failed to load unique master profiles');
    const data = await res.json();

    const rawCols = (data.columns || []).filter(c => c !== 'output_folder' && c !== 'output_files_json');
    const deferred = ['contract_emp_id', 'employee_type'];
    const cols = [];
    rawCols.forEach(c => {
      if (deferred.includes(c)) return;
      cols.push(c);
      if (c === 'esi_number') {
        deferred.forEach(dc => { if (rawCols.includes(dc)) cols.push(dc); });
      }
    });

    const headerCells = [];
    cols.forEach(c => {
      headerCells.push(`<th>${escapeHtml(c)}</th>`);
      if (c === 'norm_name') {
        headerCells.push('<th>Documents</th>');
      }
    });
    thead.innerHTML = `<tr>${headerCells.join('')}</tr>`;

    state._uniqueMasterRows = data.rows || [];

    if (!data.rows || data.rows.length === 0) {
      tbody.innerHTML = `<tr><td colspan="${headerCells.length || 1}" style="text-align:center; padding: 2rem; color: var(--text-muted);">No profiles found matching criteria.</td></tr>`;
      document.getElementById('unique-master-pagination-info').textContent = 'Showing 0 of 0';
      document.getElementById('btn-unique-master-prev').disabled = true;
      document.getElementById('btn-unique-master-next').disabled = true;
      return;
    }

    tbody.innerHTML = data.rows.map((m, rowIdx) => {
      const cells = [];
      cols.forEach(c => {
        const val = m[c];
        if (val === null || val === undefined || val === '') {
          cells.push(`<td style="color:var(--text-muted);">-</td>`);
        } else if (c === 'emp_name') {
          cells.push(`<td><strong>${escapeHtml(String(val))}</strong></td>`);
        } else if (c === 'uan' || c === 'pan' || c === 'aadhaar' || c === 'emp_id') {
          cells.push(`<td><code>${escapeHtml(String(val))}</code></td>`);
        } else if (c === 'confirmed_exit_date') {
          cells.push(`<td><span class="badge-tag badge-danger">${escapeHtml(String(val))}</span></td>`);
        } else {
          cells.push(`<td>${escapeHtml(String(val))}</td>`);
        }

        if (c === 'norm_name') {
          let files = [];
          try { files = m.output_files_json ? JSON.parse(m.output_files_json) : []; } catch (_) {}
          if (files.length > 0) {
            cells.push(`<td><button class="btn-action" onclick="openMasterDocsModal(${rowIdx})" style="padding:0.25rem 0.65rem; font-size:0.75rem;">📄 Docs (${files.length})</button></td>`);
          } else {
            cells.push(`<td style="color:var(--text-muted);">-</td>`);
          }
        }
      });
      return `<tr>${cells.join('')}</tr>`;
    }).join('');

    const start = data.total === 0 ? 0 : offset + 1;
    const end = Math.min(offset + data.rows.length, data.total);
    document.getElementById('unique-master-pagination-info').textContent = `Showing ${start}–${end} of ${data.total} master profiles`;
    document.getElementById('btn-unique-master-prev').disabled = state.uniqueMasterPage === 0;
    document.getElementById('btn-unique-master-next').disabled = end >= data.total;
  } catch (err) {
    tbody.innerHTML = `<tr><td style="text-align:center; padding: 2rem; color: var(--accent-rose);">${escapeHtml(err.message)}</td></tr>`;
  }
}

window.setUniqueMasterFilter = function(filterKey) {
  state.uniqueMasterFilter = filterKey || 'all';
  state.uniqueMasterPage = 0;
  ['all', 'active', 'exited', 'missing_uan', 'missing_pan', 'missing_aadhaar', 'missing_all3'].forEach(k => {
    document.getElementById(`mfilter-pill-${k}`)?.classList.toggle('active', k === state.uniqueMasterFilter);
  });
  loadUniqueMaster();
};

let uniqueMasterSearchTimeout;
window.onUniqueMasterSearchChange = function() {
  clearTimeout(uniqueMasterSearchTimeout);
  uniqueMasterSearchTimeout = setTimeout(() => {
    state.uniqueMasterSearch = document.getElementById('input-unique-master-search').value.trim();
    state.uniqueMasterPage = 0;
    loadUniqueMaster();
  }, 250);
};

window.onUniqueMasterPagePrev = function() {
  if (state.uniqueMasterPage > 0) {
    state.uniqueMasterPage--;
    loadUniqueMaster();
  }
};

window.onUniqueMasterPageNext = function() {
  state.uniqueMasterPage++;
  loadUniqueMaster();
};

window.exportUniqueMasterCsv = async function() {
  const searchParam = encodeURIComponent(state.uniqueMasterSearch || '');
  const filterParam = (state.uniqueMasterFilter && state.uniqueMasterFilter !== 'all') ? `&filter=${encodeURIComponent(state.uniqueMasterFilter)}` : '';
  const url = `/api/table/refine_master_unique_employees/data?search=${searchParam}${filterParam}&limit=2000&offset=0`;
  const res = await fetch(url);
  if (!res.ok) return;
  const data = await res.json();
  if (!data.rows || !data.rows.length) return;
  const cols = data.columns;
  const csv = [
    cols.join(','),
    ...data.rows.map(r => cols.map(c => `"${String(r[c] ?? '').replace(/"/g, '""')}"`).join(','))
  ].join('\n');
  const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = `unique_master_${state.uniqueMasterFilter || 'all'}.csv`;
  a.click();
};

// =========================================================
// RAW DOCS CONTROLLER (doc_file_catalog & extracted docs)
// =========================================================

async function loadDocsSummary() {
  try {
    const res = await fetch('/api/docs/summary');
    if (!res.ok) return;
    const data = await res.json();
    const setTxt = (id, v) => { const el = document.getElementById(id); if (el) el.textContent = v ?? 0; };
    setTxt('kpi-docs-total', data.total_files);
    setTxt('kpi-docs-parsed', data.parsed_files);
    setTxt('kpi-docs-profiles', data.unique_profiles);

    const cc = data.cat_counts || {};
    setTxt('cnt-cat-all', cc.all_cnt);
    setTxt('cnt-cat-copied', cc.copied);
    setTxt('cnt-cat-unmapped', cc.unmapped);
    setTxt('cnt-cat-unmapped_payslip', cc.unmapped_payslip);
    setTxt('cnt-cat-unmapped_letters', cc.unmapped_letters);
    setTxt('cnt-cat-id_image', cc.id_image);
    setTxt('cnt-cat-excel', cc.excel);
    setTxt('cnt-cat-no_identity', cc.no_identity);
    setTxt('cnt-cat-error_empty', cc.error_empty);
    setTxt('cnt-cat-junk', cc.junk);

    const pc = data.prof_counts || {};
    setTxt('cnt-prof-all', pc.all_cnt);
    setTxt('cnt-prof-mapped', pc.mapped);
    setTxt('cnt-prof-raw_only', pc.raw_only);
    setTxt('cnt-prof-missing_uan', pc.missing_uan);
    setTxt('cnt-prof-missing_pan', pc.missing_pan);
    setTxt('cnt-prof-missing_doj', pc.missing_doj);
    setTxt('cnt-prof-exited', pc.exited);
    setTxt('cnt-prof-missing_bank', pc.missing_bank);
  } catch (err) {
    console.error('Docs summary error:', err);
  }
}

window.switchDocsTable = function(tbl) {
  state.rawDocsTable = tbl;
  state.rawDocsPage = 0;
  state.rawDocsFilter = 'all';
  ['doc_file_catalog', 'refine_docs_extracted', 'refine_docs_unique_profiles'].forEach(k => {
    document.getElementById(`docs-tab-${k}`)?.classList.toggle('active', k === tbl);
  });

  const catBar = document.getElementById('rawdocs-cat-filters');
  const profBar = document.getElementById('rawdocs-prof-filters');
  if (catBar) catBar.style.display = (tbl === 'doc_file_catalog') ? 'flex' : 'none';
  if (profBar) profBar.style.display = (tbl === 'refine_docs_unique_profiles') ? 'flex' : 'none';

  document.querySelectorAll('[id^="catfilter-pill-"], [id^="proffilter-pill-"]').forEach(el => {
    el.classList.toggle('active', el.id.endsWith('-all'));
  });

  const titles = {
    doc_file_catalog: ['Employee Document Catalog (<code>doc_file_catalog</code>)', 'Complete manifest of all files across New Employee docs & Old Employees docs with ingestion status.'],
    refine_docs_extracted: ['Parsed Employee Documents (<code>refine_docs_extracted</code>)', 'Extracted fields and raw_kv_json from all parsed DOCX, PDF, and XLSX files.'],
    refine_docs_unique_profiles: ['Unique Document Profiles (<code>refine_docs_unique_profiles</code>)', 'Per-person aggregated document profiles (Emp ID -> UAN -> PAN -> Name).']
  };
  const [t, s] = titles[tbl] || [tbl, ''];
  const titleEl = document.getElementById('rawdocs-panel-title');
  const subEl = document.getElementById('rawdocs-panel-subtitle');
  if (titleEl) titleEl.innerHTML = t;
  if (subEl) subEl.textContent = s;
  loadRawDocsData();
};

window.setRawDocsFilter = function(filterKey) {
  state.rawDocsFilter = filterKey || 'all';
  state.rawDocsPage = 0;
  const prefix = state.rawDocsTable === 'doc_file_catalog' ? 'catfilter-pill-' : 'proffilter-pill-';
  document.querySelectorAll(`[id^="${prefix}"]`).forEach(el => {
    el.classList.toggle('active', el.id === `${prefix}${state.rawDocsFilter}`);
  });
  loadRawDocsData();
};

async function loadRawDocsData() {
  const tbody = document.getElementById('rawdocs-body');
  const thead = document.getElementById('rawdocs-headers');
  if (!tbody || !thead) return;
  tbody.innerHTML = `<tr><td style="text-align:center; padding: 2rem;">Loading document records...</td></tr>`;

  try {
    const offset = state.rawDocsPage * state.rawDocsLimit;
    const searchParam = encodeURIComponent(state.rawDocsSearch || '');
    const filterParam = (state.rawDocsFilter && state.rawDocsFilter !== 'all') ? `&filter=${encodeURIComponent(state.rawDocsFilter)}` : '';
    const url = `/api/table/${state.rawDocsTable}/data?search=${searchParam}${filterParam}&limit=${state.rawDocsLimit}&offset=${offset}`;
    const res = await fetch(url);
    if (!res.ok) throw new Error('Failed to load docs table');
    const data = await res.json();

    const cols = (data.columns || []).filter(c => c !== 'output_files_json');
    const isCatalog = state.rawDocsTable === 'doc_file_catalog';
    const isExtracted = state.rawDocsTable === 'refine_docs_extracted';
    const isProfiles = state.rawDocsTable === 'refine_docs_unique_profiles';

    const headerCells = [];
    cols.forEach(c => {
      headerCells.push(`<th>${escapeHtml(c)}</th>`);
      if ((isCatalog || isExtracted) && c === 'file_name') {
        headerCells.push('<th>Action</th>');
      }
      if (isProfiles && c === 'norm_name') {
        headerCells.push('<th>Documents</th>');
      }
    });
    thead.innerHTML = `<tr>${headerCells.join('')}</tr>`;

    state._rawDocsRows = data.rows || [];

    if (!data.rows || data.rows.length === 0) {
      tbody.innerHTML = `<tr><td colspan="${headerCells.length || 1}" style="text-align:center; padding: 2rem;">No records found.</td></tr>`;
    } else {
      tbody.innerHTML = data.rows.map((r, rowIdx) => {
        const cells = [];
        cols.forEach(c => {
          const val = r[c];
          if (val === null || val === undefined || val === '') {
            cells.push(`<td style="color:var(--text-muted);">-</td>`);
          } else if (c === 'ingest_status') {
            const cls = val === 'PARSED' ? 'badge-success' : (val === 'ERROR' ? 'badge-danger' : 'badge-warning');
            cells.push(`<td><span class="badge-tag ${cls}">${escapeHtml(String(val))}</span></td>`);
          } else if (c === 'copy_status') {
            const cls = val === 'COPIED' ? 'badge-success' : (val === 'ERROR' ? 'badge-danger' : 'badge-warning');
            cells.push(`<td><span class="badge-tag ${cls}">${escapeHtml(String(val))}</span></td>`);
          } else if (c === 'output_path') {
            const href = docUrl(val);
            cells.push(`<td><a href="${href}" target="_blank" rel="noopener" style="color:#38bdf8; text-decoration:underline;">${escapeHtml(String(val))}</a></td>`);
          } else if (c === 'raw_kv_json' || c === 'raw_text_preview') {
            const s = String(val);
            cells.push(`<td style="max-width: 260px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;" title="${escapeHtml(s)}"><small>${escapeHtml(s)}</small></td>`);
          } else {
            cells.push(`<td>${escapeHtml(String(val))}</td>`);
          }

          if ((isCatalog || isExtracted) && c === 'file_name') {
            const outPath = isCatalog ? r.output_path : r._doc_output_path;
            const relPath = isCatalog ? r.relative_path : r._doc_relative_path;
            const copySt = isCatalog ? r.copy_status : r._doc_copy_status;
            if (outPath) {
              cells.push(`<td><a href="${docUrl(outPath)}" target="_blank" rel="noopener" class="btn-action" style="padding:0.25rem 0.65rem; font-size:0.75rem; text-decoration:none;">View</a></td>`);
            } else if (copySt !== 'SKIPPED_JUNK' && r.source_root && relPath) {
              const rawRel = `raw_docs/${r.source_root}/${String(relPath).replace(/\\/g, '/')}`;
              cells.push(`<td><a href="${docUrl(rawRel)}" target="_blank" rel="noopener" class="btn-action" style="padding:0.25rem 0.65rem; font-size:0.75rem; text-decoration:none; background:rgba(148,163,184,0.18); color:#cbd5e1;">View Raw</a></td>`);
            } else {
              cells.push(`<td style="color:var(--text-muted);">-</td>`);
            }
          }

          if (isProfiles && c === 'norm_name') {
            let files = [];
            try { files = r.output_files_json ? JSON.parse(r.output_files_json) : []; } catch (_) {}
            if (files.length > 0) {
              cells.push(`<td><button class="btn-action" onclick="openProfileDocsModal(${rowIdx})" style="padding:0.25rem 0.65rem; font-size:0.75rem;">📄 Docs (${files.length})</button></td>`);
            } else if (r.file_ids) {
              const rawCnt = String(r.file_ids).split(',').filter(s => s.trim()).length;
              cells.push(`<td><button class="btn-action" onclick="openProfileRawDocsModal(${rowIdx})" style="padding:0.25rem 0.65rem; font-size:0.75rem; background:rgba(148,163,184,0.18); color:#cbd5e1;">📂 Raw Docs (${rawCnt})</button></td>`);
            } else {
              cells.push(`<td style="color:var(--text-muted);">-</td>`);
            }
          }
        });

        return `<tr>${cells.join('')}</tr>`;
      }).join('');
    }
    const start = data.total === 0 ? 0 : offset + 1;
    const end = Math.min(offset + (data.rows ? data.rows.length : 0), data.total);
    document.getElementById('rawdocs-pagination-info').textContent = `Showing ${start}–${end} of ${data.total} rows`;
    document.getElementById('btn-rawdocs-prev').disabled = state.rawDocsPage === 0;
    document.getElementById('btn-rawdocs-next').disabled = end >= data.total;
  } catch (err) {
    tbody.innerHTML = `<tr><td style="text-align:center; padding: 2rem; color: var(--accent-rose);">${escapeHtml(err.message)}</td></tr>`;
  }
}

let rawDocsSearchTimeout;
window.onRawDocsSearchChange = function() {
  clearTimeout(rawDocsSearchTimeout);
  rawDocsSearchTimeout = setTimeout(() => {
    state.rawDocsSearch = document.getElementById('input-rawdocs-search').value.trim();
    state.rawDocsPage = 0;
    loadRawDocsData();
  }, 250);
};

window.onRawDocsPagePrev = function() {
  if (state.rawDocsPage > 0) {
    state.rawDocsPage--;
    loadRawDocsData();
  }
};

window.onRawDocsPageNext = function() {
  state.rawDocsPage++;
  loadRawDocsData();
};

window.exportRawDocsCsv = async function() {
  const searchParam = encodeURIComponent(state.rawDocsSearch || '');
  const filterParam = (state.rawDocsFilter && state.rawDocsFilter !== 'all') ? `&filter=${encodeURIComponent(state.rawDocsFilter)}` : '';
  const url = `/api/table/${state.rawDocsTable}/data?search=${searchParam}${filterParam}&limit=5000&offset=0`;
  const res = await fetch(url);
  if (!res.ok) return;
  const data = await res.json();
  if (!data.rows || !data.rows.length) return;
  const cols = data.columns;
  const csv = [
    cols.join(','),
    ...data.rows.map(r => cols.map(c => `"${String(r[c] ?? '').replace(/"/g, '""')}"`).join(','))
  ].join('\n');
  const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = `${state.rawDocsTable}_${state.rawDocsFilter || 'all'}.csv`;
  a.click();
};

function renderOrganizedDocsModal(row) {
  if (!row) return;
  let files = [];
  try { files = row.output_files_json ? JSON.parse(row.output_files_json) : []; } catch (_) {}

  document.getElementById('docsModalTitle').textContent = `${row.emp_name || 'Employee'} (${row.emp_id || ''})`;
  document.getElementById('docsModalSubtitle').textContent = `${files.length} organized document(s) in ${row.output_folder || ''}`;

  const body = document.getElementById('docsModalBody');
  if (!files.length) {
    body.innerHTML = `<p style="color:#94a3b8;">No organized files found.</p>`;
  } else {
    body.innerHTML = `
      <table class="data-table">
        <thead>
          <tr><th>Category</th><th>File Name</th><th>Action</th></tr>
        </thead>
        <tbody>
          ${files.map(f => `
            <tr>
              <td><span class="badge-tag badge-info">${escapeHtml(f.doc_category || 'OTHER')}</span></td>
              <td>${escapeHtml(f.file_name || '')}</td>
              <td><a href="${docUrl(f.output_path || '')}" target="_blank" rel="noopener" class="btn-action" style="padding:0.25rem 0.65rem; font-size:0.75rem; text-decoration:none;">View</a></td>
            </tr>
          `).join('')}
        </tbody>
      </table>
    `;
  }
  document.getElementById('docsModal').style.display = 'flex';
}

window.openProfileDocsModal = function(rowIdx) {
  renderOrganizedDocsModal((state._rawDocsRows || [])[rowIdx]);
};

window.openMasterDocsModal = function(rowIdx) {
  renderOrganizedDocsModal((state._uniqueMasterRows || [])[rowIdx]);
};

window.openProfileRawDocsModal = async function(rowIdx) {
  const row = (state._rawDocsRows || [])[rowIdx];
  if (!row || !row.file_ids) return;
  const ids = String(row.file_ids).split(',').map(s => parseInt(s.trim(), 10)).filter(n => !isNaN(n));
  if (!ids.length) return;

  document.getElementById('docsModalTitle').textContent = `${row.emp_name || row.norm_name || 'Employee'} (Unmapped)`;
  document.getElementById('docsModalSubtitle').textContent = `${ids.length} raw document(s) in docs/raw_docs/`;
  const body = document.getElementById('docsModalBody');
  body.innerHTML = `<p style="color:#94a3b8;">Loading raw document links...</p>`;
  document.getElementById('docsModal').style.display = 'flex';

  try {
    const res = await fetch('/api/query', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        sql: `SELECT id AS file_id, file_name, doc_category, source_root, relative_path FROM doc_file_catalog WHERE id IN (${ids.join(',')}) ORDER BY id;`
      })
    });
    const data = await res.json();
    const files = data.rows || [];
    if (!files.length) {
      body.innerHTML = `<p style="color:#94a3b8;">No raw files found in catalog.</p>`;
      return;
    }
    body.innerHTML = `
      <table class="data-table">
        <thead>
          <tr><th>Category</th><th>File Name</th><th>Source</th><th>Action</th></tr>
        </thead>
        <tbody>
          ${files.map(f => {
            const rawRel = `raw_docs/${f.source_root}/${String(f.relative_path || '').replace(/\\/g, '/')}`;
            return `
              <tr>
                <td><span class="badge-tag badge-warning">${escapeHtml(f.doc_category || 'OTHER')}</span></td>
                <td>${escapeHtml(f.file_name || '')}</td>
                <td><small style="color:#94a3b8;">${escapeHtml(f.source_root || '')}</small></td>
                <td><a href="${docUrl(rawRel)}" target="_blank" rel="noopener" class="btn-action" style="padding:0.25rem 0.65rem; font-size:0.75rem; text-decoration:none; background:rgba(148,163,184,0.18); color:#cbd5e1;">View Raw</a></td>
              </tr>
            `;
          }).join('')}
        </tbody>
      </table>
    `;
  } catch (err) {
    body.innerHTML = `<p style="color:var(--accent-rose);">Error loading raw documents: ${escapeHtml(err.message)}</p>`;
  }
};

window.closeDocsModal = function() {
  const m = document.getElementById('docsModal');
  if (m) m.style.display = 'none';
};

async function loadUniqueMembers() {
  const tbody = document.getElementById('unique-members-body');
  if (!tbody) return;
  tbody.innerHTML = `<tr><td colspan="9" style="text-align:center; padding: 2rem;">Loading member profiles...</td></tr>`;

  try {
    const offset = state.memberPage * state.memberLimit;
    const searchParam = encodeURIComponent(state.memberSearch || '');
    const filterParam = (state.memberFilter && state.memberFilter !== 'all') ? `&filter=${encodeURIComponent(state.memberFilter)}` : '';
    const url = `/api/table/refine_pf_unique_members/data?search=${searchParam}${filterParam}&limit=${state.memberLimit}&offset=${offset}`;
    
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
      const isExited = Boolean(m.confirmed_exit_date);
      const statusBadge = isExited 
        ? `<span class="badge-tag badge-danger" title="Confirmed Relieving Date: ${escapeHtml(m.confirmed_exit_date)}">${escapeHtml(m.confirmed_exit_date)} (EXITED)</span>` 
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
            if (c === 'confirmed_exit_date') {
              if (val) return `<td><span class="badge-tag badge-danger">${escapeHtml(String(val))} (EXITED)</span></td>`;
              return `<td><span class="badge-tag badge-info">ACTIVE IN PF</span></td>`;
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
