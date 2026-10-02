import openpyxl

wb = openpyxl.load_workbook('data/input/Metrolabs PF 2022-2026.xlsx', data_only=True)
all_subtables = []

for sname in wb.sheetnames:
    ws = wb[sname]
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        continue
    
    # Identify non-empty row indices
    non_empty_indices = []
    for idx, row in enumerate(rows):
        cells = [c for c in row if c is not None and str(c).strip() != '']
        if cells:
            non_empty_indices.append(idx)
            
    # Group contiguous blocks of rows separated by blank rows
    blocks = []
    if non_empty_indices:
        current_block = [non_empty_indices[0]]
        for i in range(1, len(non_empty_indices)):
            if non_empty_indices[i] == non_empty_indices[i-1] + 1:
                current_block.append(non_empty_indices[i])
            else:
                blocks.append(current_block)
                current_block = [non_empty_indices[i]]
        if current_block:
            blocks.append(current_block)
        
    if len(blocks) > 1:
        block_summaries = []
        for b_idx, b in enumerate(blocks):
            first_row = [str(c).strip() for c in rows[b[0]] if c is not None and str(c).strip()][:6]
            block_summaries.append({
                'block_num': b_idx + 1,
                'start_row': b[0] + 1,
                'end_row': b[-1] + 1,
                'row_count': len(b),
                'first_row_sample': first_row
            })
        all_subtables.append({'sheet': sname, 'blocks': block_summaries})

print(f"=== TOTAL SHEETS WITH DISJOINT BLOCKS: {len(all_subtables)} ===")
for item in all_subtables:
    print(f"\nSHEET: {item['sheet']}")
    for b in item['blocks']:
        print(f"   Block {b['block_num']}: rows {b['start_row']}..{b['end_row']} ({b['row_count']} rows) -> {b['first_row_sample']}")
