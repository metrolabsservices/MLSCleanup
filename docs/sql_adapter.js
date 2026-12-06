/* ==========================================================================
   docs/sql_adapter.js
   Client-side SQLite (sql.js) API router + Temporary Auth Gate
   Implements all /api/* routes locally in the browser against mls_employees.db
   ========================================================================== */
(function () {
  const AUTH_USER = 'MetroAdmin';
  const AUTH_PASS = 'MLSCleanup#9441';
  const AUTH_KEY = 'mls_cleanup_auth_v1';

  const GAP_VIEWS = {
    missing_address: 'view_missing_address',
    missing_pan: 'view_missing_pan',
    missing_both: 'view_missing_pan_and_address',
    missing_bank: 'view_missing_bank',
    missing_uan: 'view_missing_uan'
  };

  let dbInstance = null;
  let dbLoadPromise = null;

  const nativeFetch = window.fetch.bind(window);

  function jsonResponse(data, status = 200) {
    return new Response(JSON.stringify(data), {
      status,
      headers: { 'Content-Type': 'application/json' }
    });
  }

  function queryAll(sql, params = []) {
    const stmt = dbInstance.prepare(sql);
    try {
      if (params && params.length) stmt.bind(params);
      const rows = [];
      while (stmt.step()) {
        rows.push(stmt.getAsObject());
      }
      return rows;
    } finally {
      stmt.free();
    }
  }

  function queryOne(sql, params = []) {
    const rows = queryAll(sql, params);
    return rows.length ? rows[0] : null;
  }

  function queryScalar(sql, params = []) {
    const row = queryOne(sql, params);
    if (!row) return 0;
    const keys = Object.keys(row);
    return keys.length ? row[keys[0]] : 0;
  }

  async function ensureDbLoaded() {
    if (dbInstance) return dbInstance;
    if (dbLoadPromise) return dbLoadPromise;

    dbLoadPromise = (async () => {
      const overlay = document.getElementById('dbLoadingOverlay');
      if (overlay) overlay.style.display = 'flex';
      try {
        const SQL = await window.initSqlJs({
          locateFile: (file) => `vendor/${file}`
        });
        const resp = await nativeFetch('mls_employees.db');
        if (!resp.ok) {
          throw new Error(`Failed to load mls_employees.db (HTTP ${resp.status})`);
        }
        const buf = await resp.arrayBuffer();
        dbInstance = new SQL.Database(new Uint8Array(buf));
        return dbInstance;
      } finally {
        if (overlay) overlay.style.display = 'none';
      }
    })();

    return dbLoadPromise;
  }

  async function handleApiRequest(urlStr, options = {}) {
    await ensureDbLoaded();

    const url = new URL(urlStr, window.location.origin);
    const path = url.pathname.replace(/^.*(?=\/api\/)/, '');
    const search = (url.searchParams.get('search') || '').trim();
    const limit = parseInt(url.searchParams.get('limit') || '50', 10);
    const offset = parseInt(url.searchParams.get('offset') || '0', 10);

    try {
      // 1. /api/kpis
      if (path === '/api/kpis') {
        const row = queryOne('SELECT * FROM view_kpi_metrics;');
        return jsonResponse(row || {});
      }

      // 2. /api/gaps/{gap_key}
      const gapMatch = path.match(/^\/api\/gaps\/([^/]+)$/);
      if (gapMatch) {
        const gapKey = decodeURIComponent(gapMatch[1]);
        const viewName = GAP_VIEWS[gapKey];
        if (!viewName) return jsonResponse({ detail: 'Invalid gap_key' }, 400);

        let whereSql = '';
        let params = [];
        if (search) {
          const term = `%${search}%`;
          whereSql = ' WHERE (emp_name LIKE ? OR emp_id LIKE ? OR mobile LIKE ?)';
          params = [term, term, term];
        }
        const total = queryScalar(`SELECT COUNT(*) FROM ${viewName}${whereSql};`, params);
        const rows = queryAll(`SELECT * FROM ${viewName}${whereSql} LIMIT ? OFFSET ?;`, [...params, limit, offset]);
        return jsonResponse({ view: viewName, total, limit, offset, rows });
      }

      // 3. /api/duplicates
      if (path === '/api/duplicates') {
        let whereSql = '';
        let params = [];
        if (search) {
          whereSql = ' WHERE norm_name LIKE ? ';
          params = [`%${search.toUpperCase()}%`];
        }
        const total = queryScalar(`SELECT COUNT(*) FROM view_duplicate_names${whereSql};`, params);
        const rows = queryAll(`SELECT * FROM view_duplicate_names${whereSql} LIMIT ? OFFSET ?;`, [...params, limit, offset]);
        return jsonResponse({ total, rows });
      }

      // 4. /api/raw-employees
      if (path === '/api/raw-employees') {
        let whereSql = '';
        let params = [];
        if (search) {
          const term = `%${search}%`;
          whereSql = ' WHERE "Name" LIKE ? OR "Employee. ID" LIKE ? OR "Pan Card" LIKE ? OR "Contact Number" LIKE ? ';
          params = [term, term, term, term];
        }
        const total = queryScalar(`SELECT COUNT(*) FROM raw_master_employees${whereSql};`, params);
        const columns = queryAll('PRAGMA table_info(raw_master_employees);').map((r) => r.name);
        const rows = queryAll(`SELECT * FROM raw_master_employees${whereSql} LIMIT ? OFFSET ?;`, [...params, limit, offset]);
        return jsonResponse({ columns, total, limit, offset, rows });
      }

      // 5. /api/raw-interns
      if (path === '/api/raw-interns') {
        let whereSql = '';
        let params = [];
        if (search) {
          const term = `%${search}%`;
          whereSql = ' WHERE "Name of the employee" LIKE ? OR "Emp Id" LIKE ? OR "Contact num1" LIKE ? ';
          params = [term, term, term];
        }
        const total = queryScalar(`SELECT COUNT(*) FROM raw_master_interns${whereSql};`, params);
        const columns = queryAll('PRAGMA table_info(raw_master_interns);').map((r) => r.name);
        const rows = queryAll(`SELECT * FROM raw_master_interns${whereSql} LIMIT ? OFFSET ?;`, [...params, limit, offset]);
        return jsonResponse({ columns, total, limit, offset, rows });
      }

      // 6. /api/db/tables
      if (path === '/api/db/tables') {
        const entries = queryAll("SELECT name, type, sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY type DESC, name ASC;");
        const tables = entries.map((row) => {
          const name = row.name;
          let category = 'Other';
          if (name.startsWith('raw_master_')) category = 'Master Raw';
          else if (name.startsWith('raw_pf_')) category = 'PF Raw';
          else if (name.startsWith('refine_pf_')) category = 'Refined PF';
          else if (name.startsWith('refine_master_')) category = 'Refined Master';
          else if (['pf_sheet_catalog', 'pf_sheet_mapping', 'ingestion_sources', 'staging_records', 'employees_master'].includes(name)) category = 'Catalogs & Schemas';
          else if (name.startsWith('view_')) category = 'Dynamic SQL Views';

          const colCount = queryAll(`PRAGMA table_info([${name}]);`).length;
          let rowCount = 0;
          try {
            rowCount = queryScalar(`SELECT COUNT(*) FROM [${name}];`);
          } catch (_) {
            rowCount = 0;
          }
          return { name, type: row.type, category, row_count: rowCount, col_count: colCount };
        });
        return jsonResponse({ total: tables.length, tables });
      }

      // 7. /api/db/table/{table_name}/schema
      const schemaMatch = path.match(/^\/api\/db\/table\/([^/]+)\/schema$/);
      if (schemaMatch) {
        const tableName = decodeURIComponent(schemaMatch[1]);
        const meta = queryOne('SELECT name, type, sql FROM sqlite_master WHERE name = ?;', [tableName]);
        if (!meta) return jsonResponse({ detail: `Table or view '${tableName}' not found.` }, 404);

        const columns = queryAll(`PRAGMA table_info([${tableName}]);`).map((r) => ({
          cid: r.cid,
          name: r.name,
          type: r.type || 'TEXT',
          notnull: Boolean(r.notnull),
          dflt_value: r.dflt_value,
          pk: Boolean(r.pk)
        }));
        const previewRows = queryAll(`SELECT * FROM [${tableName}] LIMIT 10;`);
        const rowCount = queryScalar(`SELECT COUNT(*) FROM [${tableName}];`);
        return jsonResponse({
          name: meta.name,
          type: meta.type,
          sql: meta.sql,
          row_count: rowCount,
          col_count: columns.length,
          columns,
          preview_rows: previewRows
        });
      }

      // 8. /api/pf/catalog
      if (path === '/api/pf/catalog') {
        const rows = queryAll('SELECT * FROM pf_sheet_catalog ORDER BY id ASC;');
        return jsonResponse({ total: rows.length, sheets: rows });
      }

      // 9. /api/pf/mapping
      if (path === '/api/pf/mapping') {
        const rows = queryAll(`
          SELECT m.id, m.raw_table_name, m.refined_table_name, m.status,
                 c.raw_sheet_name, c.sheet_category, c.row_count, c.col_count, c.notes
          FROM pf_sheet_mapping m
          JOIN pf_sheet_catalog c ON m.raw_table_name = c.raw_table_name
          ORDER BY m.id ASC;
        `);
        return jsonResponse({ total: rows.length, mappings: rows });
      }

      // 10. /api/pf/sheet/{table_name}
      const pfSheetMatch = path.match(/^\/api\/pf\/sheet\/([^/]+)$/);
      if (pfSheetMatch) {
        const tableName = decodeURIComponent(pfSheetMatch[1]);
        if (!tableName.startsWith('raw_pf_')) {
          return jsonResponse({ detail: 'Invalid table name. Must be a raw_pf_ table.' }, 400);
        }
        const exists = queryOne("SELECT name FROM sqlite_master WHERE type='table' AND name=?;", [tableName]);
        if (!exists) return jsonResponse({ detail: `Table ${tableName} not found.` }, 404);

        const columns = queryAll(`PRAGMA table_info([${tableName}]);`).map((r) => r.name);
        let whereSql = '';
        let params = [];
        if (search) {
          const textCols = columns.slice(0, 6);
          whereSql = ' WHERE ' + textCols.map((c) => `[${c}] LIKE ?`).join(' OR ') + ' ';
          params = textCols.map(() => `%${search}%`);
        }
        const total = queryScalar(`SELECT COUNT(*) FROM [${tableName}]${whereSql};`, params);
        const rows = queryAll(`SELECT * FROM [${tableName}]${whereSql} LIMIT ? OFFSET ?;`, [...params, limit, offset]);
        return jsonResponse({ table: tableName, columns, total, limit, offset, rows });
      }

      // 11. /api/table/{table_name}/data
      const tableDataMatch = path.match(/^\/api\/table\/([^/]+)\/data$/);
      if (tableDataMatch) {
        const tableName = decodeURIComponent(tableDataMatch[1]);
        const meta = queryOne("SELECT name, type FROM sqlite_master WHERE (type='table' OR type='view') AND name=?;", [tableName]);
        if (!meta) return jsonResponse({ detail: `Table or view '${tableName}' not found.` }, 404);

        const columns = queryAll(`PRAGMA table_info([${tableName}]);`).map((r) => r.name);
        const filterKey = (url.searchParams.get('filter') || '').trim();
        const conditions = [];
        let params = [];

        if ((tableName === 'refine_pf_unique_members' || tableName === 'refine_master_unique_employees') && filterKey) {
          const filterMap = {
            active: 'confirmed_exit_date IS NULL',
            exited: 'confirmed_exit_date IS NOT NULL',
            has_uan: "(uan IS NOT NULL AND TRIM(uan) != '')",
            missing_uan: "(uan IS NULL OR TRIM(uan) = '')",
            missing_pan: "(pan IS NULL OR TRIM(pan) = '')",
            missing_aadhaar: "(aadhaar IS NULL OR TRIM(aadhaar) = '')",
            missing_all3: "(uan IS NULL OR TRIM(uan) = '') AND (pan IS NULL OR TRIM(pan) = '') AND (aadhaar IS NULL OR TRIM(aadhaar) = '')"
          };
          if (filterMap[filterKey]) {
            conditions.push(`(${filterMap[filterKey]})`);
          }
        }

        if (search) {
          const searchCols = columns.slice(0, 8);
          conditions.push('(' + searchCols.map((c) => `CAST([${c}] AS TEXT) LIKE ?`).join(' OR ') + ')');
          params = searchCols.map(() => `%${search}%`);
        }
        const whereSql = conditions.length ? ' WHERE ' + conditions.join(' AND ') + ' ' : '';
        const total = queryScalar(`SELECT COUNT(*) FROM [${tableName}]${whereSql};`, params);
        const rows = queryAll(`SELECT * FROM [${tableName}]${whereSql} LIMIT ? OFFSET ?;`, [...params, limit, offset]);
        return jsonResponse({ table: tableName, type: meta.type, columns, total, limit, offset, rows });
      }

      // 12. /api/refined/summary
      if (path === '/api/refined/summary') {
        const total_refined_tables = queryScalar("SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name LIKE 'refine_pf_%';");
        const total_history_rows = queryScalar('SELECT COUNT(*) FROM refine_pf_all_history;');
        const embedded_exits_count = queryScalar('SELECT COUNT(*) FROM refine_pf_embedded_exits;');
        const unique_members = queryOne(`
          SELECT
            COUNT(*) as total_members,
            COUNT(uan) as with_uan,
            COUNT(pan) as with_pan,
            COUNT(aadhaar) as with_aadhaar,
            SUM(CASE WHEN confirmed_exit_date IS NOT NULL THEN 1 ELSE 0 END) as exited_members,
            SUM(CASE WHEN confirmed_exit_date IS NULL THEN 1 ELSE 0 END) as active_members,
            SUM(CASE WHEN uan IS NULL OR TRIM(uan) = '' THEN 1 ELSE 0 END) as missing_uan,
            SUM(CASE WHEN pan IS NULL OR TRIM(pan) = '' THEN 1 ELSE 0 END) as missing_pan,
            SUM(CASE WHEN aadhaar IS NULL OR TRIM(aadhaar) = '' THEN 1 ELSE 0 END) as missing_aadhaar,
            SUM(CASE WHEN (uan IS NULL OR TRIM(uan) = '') AND (pan IS NULL OR TRIM(pan) = '') AND (aadhaar IS NULL OR TRIM(aadhaar) = '') THEN 1 ELSE 0 END) as missing_all3
          FROM refine_pf_unique_members;
        `);
        const master_tables_count = queryScalar("SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name LIKE 'refine_master_%';");
        let unique_master = {};
        if (master_tables_count > 0) {
          unique_master = queryOne(`
            SELECT
              COUNT(*) as total_members,
              COUNT(uan) as with_uan,
              COUNT(pan) as with_pan,
              COUNT(aadhaar) as with_aadhaar,
              COUNT(emp_id) as with_emp_id,
              SUM(CASE WHEN confirmed_exit_date IS NOT NULL THEN 1 ELSE 0 END) as exited_members,
              SUM(CASE WHEN confirmed_exit_date IS NULL THEN 1 ELSE 0 END) as active_members,
              SUM(CASE WHEN uan IS NULL OR TRIM(uan) = '' THEN 1 ELSE 0 END) as missing_uan,
              SUM(CASE WHEN pan IS NULL OR TRIM(pan) = '' THEN 1 ELSE 0 END) as missing_pan,
              SUM(CASE WHEN aadhaar IS NULL OR TRIM(aadhaar) = '' THEN 1 ELSE 0 END) as missing_aadhaar,
              SUM(CASE WHEN (uan IS NULL OR TRIM(uan) = '') AND (pan IS NULL OR TRIM(pan) = '') AND (aadhaar IS NULL OR TRIM(aadhaar) = '') THEN 1 ELSE 0 END) as missing_all3
            FROM refine_master_unique_employees;
          `) || {};
        }
        return jsonResponse({
          total_refined_tables,
          total_history_rows,
          embedded_exits_count,
          unique_members,
          master_tables_count,
          unique_master
        });
      }

      // 13. /api/refined/embedded-exits
      if (path === '/api/refined/embedded-exits') {
        let whereSql = '';
        let params = [];
        if (search) {
          whereSql = ' WHERE emp_name LIKE ? OR uan LIKE ? OR source_sheet_name LIKE ?';
          const term = `%${search}%`;
          params = [term, term, term];
        }
        const total = queryScalar(`SELECT COUNT(*) FROM refine_pf_embedded_exits${whereSql};`, params);
        const rows = queryAll(`
          SELECT id, emp_name, uan, doj, exit_date, source_sheet_name, raw_excel_row_num, notes
          FROM refine_pf_embedded_exits${whereSql}
          ORDER BY source_sheet_name, raw_excel_row_num
          LIMIT ? OFFSET ?;
        `, [...params, limit, offset]);
        return jsonResponse({ total, limit, offset, rows });
      }

      // 14. /api/query
      if (path === '/api/query') {
        const body = options.body ? JSON.parse(options.body) : {};
        const sqlTrimmed = (body.sql || '').trim();
        const firstWord = sqlTrimmed ? sqlTrimmed.split(/\s+/)[0].toUpperCase() : '';
        if (!['SELECT', 'PRAGMA', 'EXPLAIN', 'WITH'].includes(firstWord)) {
          return jsonResponse({ detail: 'Only read-only queries (SELECT / PRAGMA) are allowed.' }, 400);
        }
        const stmt = dbInstance.prepare(sqlTrimmed);
        try {
          const columns = stmt.getColumnNames();
          const rows = [];
          while (stmt.step()) {
            rows.push(stmt.getAsObject());
          }
          return jsonResponse({ columns, count: rows.length, rows });
        } finally {
          stmt.free();
        }
      }

      return jsonResponse({ detail: `Unknown API route: ${path}` }, 404);
    } catch (err) {
      return jsonResponse({ detail: err.message || String(err) }, 400);
    }
  }

  // Intercept /api/* fetch calls seamlessly
  window.fetch = function (input, init) {
    const urlStr = typeof input === 'string' ? input : (input && input.url) || '';
    if (urlStr.includes('/api/')) {
      return handleApiRequest(urlStr, init);
    }
    return nativeFetch(input, init);
  };

  // Auth gate & boot coordination
  let resolveReady;
  window.__mlsAuthReady = new Promise((res) => {
    resolveReady = res;
  });

  function unlockApp() {
    const gate = document.getElementById('authGate');
    if (gate) gate.style.display = 'none';
    const logoutBtn = document.getElementById('logoutBtn');
    if (logoutBtn) logoutBtn.style.display = 'inline-flex';
    ensureDbLoaded()
      .then(() => resolveReady())
      .catch((err) => {
        console.error(err);
        alert('Could not load mls_employees.db: ' + err.message);
      });
  }

  document.addEventListener('DOMContentLoaded', () => {
    const gate = document.getElementById('authGate');
    const form = document.getElementById('authForm');
    const errEl = document.getElementById('authError');
    const logoutBtn = document.getElementById('logoutBtn');

    if (logoutBtn) {
      logoutBtn.addEventListener('click', () => {
        sessionStorage.removeItem(AUTH_KEY);
        window.location.reload();
      });
    }

    if (sessionStorage.getItem(AUTH_KEY) === '1') {
      unlockApp();
      return;
    }

    if (gate) gate.style.display = 'flex';
    if (form) {
      form.addEventListener('submit', (e) => {
        e.preventDefault();
        const u = (document.getElementById('authUser').value || '').trim();
        const p = document.getElementById('authPass').value || '';
        if (u === AUTH_USER && p === AUTH_PASS) {
          sessionStorage.setItem(AUTH_KEY, '1');
          if (errEl) errEl.textContent = '';
          unlockApp();
        } else {
          if (errEl) errEl.textContent = 'Invalid username or password.';
        }
      });
    }
  });
})();
